"""Data update coordinators for Nexus Mods."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    ModBug,
    ModSummary,
    NexusModsAuthError,
    NexusModsClient,
    NexusModsError,
    NexusUser,
    TeamMod,
    TrendingMod,
)
from .const import (
    DOMAIN,
    EVENT_BUG_ACTIVITY,
    EVENT_DOWNLOADS_MILESTONE,
    EVENT_ENDORSEMENTS_MILESTONE,
    EVENT_NEW_BUG,
    EVENT_NEW_MOD,
    EVENT_UNIQUE_DOWNLOADS_MILESTONE,
    MILESTONES,
    NEW_MODS_PAGE_SIZE,
    STORAGE_VERSION,
)

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

_LOGGER = logging.getLogger(__name__)

# Events for these scopes go to the account-level event entities.
SCOPE_ACCOUNT = "account"

MILESTONE_METRICS: dict[str, str] = {
    "downloads": EVENT_DOWNLOADS_MILESTONE,
    "unique_downloads": EVENT_UNIQUE_DOWNLOADS_MILESTONE,
    "endorsements": EVENT_ENDORSEMENTS_MILESTONE,
}

# Cap on events fired per poll, so a long outage doesn't flood automations.
MAX_EVENTS_PER_POLL = 10


def event_signal(entry_id: str) -> str:
    """Dispatcher signal that carries (scope, event_type, data)."""
    return f"{DOMAIN}_{entry_id}_event"


def crossed_milestone(previous: int, current: int) -> int | None:
    """Return the highest milestone crossed going from previous to current."""
    crossed = [m for m in MILESTONES if previous < m <= current]
    return crossed[-1] if crossed else None


@dataclass(slots=True)
class AuthorData:
    """Everything the author coordinator knows."""

    mods: dict[str, TeamMod]
    has_undeclared_ai_mods: bool
    open_bugs: list[ModBug]

    @property
    def total_downloads(self) -> int:
        return sum(m.downloads for m in self.mods.values())

    @property
    def total_unique_downloads(self) -> int:
        return sum(m.unique_downloads for m in self.mods.values())

    @property
    def total_endorsements(self) -> int:
        return sum(m.endorsements for m in self.mods.values())

    @property
    def total_views(self) -> int:
        return sum(m.views for m in self.mods.values())

    @property
    def quarantined_files(self) -> int:
        return sum(m.quarantined_file_count for m in self.mods.values())

    @property
    def pending_media(self) -> int:
        return sum(m.pending_media_count for m in self.mods.values())


class AuthorCoordinator(DataUpdateCoordinator[AuthorData]):
    """Polls the user's team mods and open bug reports."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: NexusModsClient,
        user: NexusUser,
        interval: timedelta,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} author",
            update_interval=interval,
        )
        self.client = client
        self.user = user
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}.author"
        )
        self._state: dict[str, Any] | None = None
        # Bugs we just replied to ourselves; skip their next activity event.
        self._own_replies: set[str] = set()

    def note_own_reply(self, bug_id: str) -> None:
        """Remember that the integration posted a reply on this bug."""
        self._own_replies.add(bug_id)

    async def _load_state(self) -> dict[str, Any]:
        if self._state is None:
            self._state = await self._store.async_load() or {}
        return self._state

    def _fire(self, event_type: str, data: dict[str, Any]) -> None:
        async_dispatcher_send(
            self.hass,
            event_signal(self.config_entry.entry_id),
            SCOPE_ACCOUNT,
            event_type,
            data,
        )

    async def _async_update_data(self) -> AuthorData:
        try:
            team = await self.client.get_team_mods()
            bugs = await self.client.get_open_bugs()
        except NexusModsAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except NexusModsError as err:
            raise UpdateFailed(str(err)) from err

        data = AuthorData(
            mods={m.id: m for m in team.mods},
            has_undeclared_ai_mods=team.has_undeclared_ai_mods,
            open_bugs=bugs,
        )

        state = await self._load_state()
        if state.get("initialized"):
            self._detect_bug_events(state, bugs)
            self._detect_milestones(state, data.mods)
        else:
            _LOGGER.debug("First run: recording baseline without firing events")

        # Save the new baseline.
        newest_created = max(
            (b.created_at for b in bugs if b.created_at),
            default=_parse_iso(state.get("newest_bug_created_at")),
        )
        self._state = {
            "initialized": True,
            "newest_bug_created_at": newest_created.isoformat()
            if newest_created
            else None,
            "bug_activity": {
                b.id: b.last_activity_at.isoformat() if b.last_activity_at else None
                for b in bugs
            },
            "bug_replies": {b.id: b.reply_count for b in bugs},
            "stats": {
                m.id: {metric: getattr(m, metric) for metric in MILESTONE_METRICS}
                for m in data.mods.values()
            },
        }
        self._store.async_delay_save(lambda: self._state or {}, 5)
        return data

    def _detect_bug_events(self, state: dict[str, Any], bugs: list[ModBug]) -> None:
        newest_seen = _parse_iso(state.get("newest_bug_created_at"))
        known_activity: dict[str, str | None] = state.get("bug_activity", {})
        known_replies: dict[str, int] = state.get("bug_replies", {})

        new_bugs = [
            b
            for b in bugs
            if b.id not in known_activity
            and b.created_at
            and (newest_seen is None or b.created_at > newest_seen)
        ]
        # Oldest first so automations see them in order.
        new_bugs.sort(key=lambda b: b.created_at or datetime.min)
        for bug in new_bugs[-MAX_EVENTS_PER_POLL:]:
            self._fire(EVENT_NEW_BUG, bug.as_event_data())

        new_ids = {b.id for b in new_bugs}
        fired = 0
        for bug in bugs:
            if bug.id in new_ids or bug.id not in known_activity:
                continue
            if bug.id in self._own_replies:
                self._own_replies.discard(bug.id)
                continue
            previous = _parse_iso(known_activity.get(bug.id))
            if (
                bug.last_activity_at
                and previous
                and bug.last_activity_at > previous
                and bug.reply_count > known_replies.get(bug.id, 0)
                and fired < MAX_EVENTS_PER_POLL
            ):
                self._fire(EVENT_BUG_ACTIVITY, bug.as_event_data())
                fired += 1

    def _detect_milestones(
        self, state: dict[str, Any], mods: dict[str, TeamMod]
    ) -> None:
        previous_stats: dict[str, dict[str, int]] = state.get("stats", {})
        for mod in mods.values():
            previous = previous_stats.get(mod.id)
            if previous is None:
                continue  # newly seen mod: baseline only
            for metric, event_type in MILESTONE_METRICS.items():
                current = getattr(mod, metric)
                milestone = crossed_milestone(int(previous.get(metric, 0)), current)
                if milestone is not None:
                    self._fire(
                        event_type,
                        {
                            "mod_id": mod.id,
                            "mod_name": mod.name,
                            "game": mod.game.domain_name,
                            "metric": metric,
                            "milestone": milestone,
                            "value": current,
                            "url": mod.url,
                        },
                    )


@dataclass(slots=True)
class GameData:
    """Trending and newest mods for one game."""

    domain: str
    name: str
    trending: list[TrendingMod] = field(default_factory=list)
    newest: list[ModSummary] = field(default_factory=list)


class GamesCoordinator(DataUpdateCoordinator[dict[str, GameData]]):
    """Polls trending and newest mods for each followed game."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: NexusModsClient,
        games: list[str],
        include_adult: bool,
        interval: timedelta,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} games",
            update_interval=interval,
        )
        self.client = client
        self.games = games
        self.include_adult = include_adult
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}.games"
        )
        self._state: dict[str, Any] | None = None

    async def _async_update_data(self) -> dict[str, GameData]:
        if self._state is None:
            self._state = await self._store.async_load() or {}
        newest_seen: dict[str, str] = dict(self._state.get("newest_created_at", {}))

        result: dict[str, GameData] = {}
        errors: list[str] = []
        for domain in self.games:
            previous = (self.data or {}).get(domain)
            game = GameData(
                domain=domain, name=previous.name if previous else domain
            )
            try:
                game.trending = await self.client.get_trending(domain)
            except NexusModsAuthError as err:
                raise ConfigEntryAuthFailed(str(err)) from err
            except NexusModsError as err:
                errors.append(f"{domain} trending: {err}")
                game.trending = previous.trending if previous else []
            try:
                game.newest = await self.client.get_newest_mods(
                    domain,
                    include_adult=self.include_adult,
                    page_size=NEW_MODS_PAGE_SIZE,
                )
            except NexusModsAuthError as err:
                raise ConfigEntryAuthFailed(str(err)) from err
            except NexusModsError as err:
                errors.append(f"{domain} newest: {err}")
                game.newest = previous.newest if previous else []
            if game.newest:
                game.name = game.newest[0].game.name
            result[domain] = game

            newest_seen[domain] = self._detect_new_mods(
                domain, game.newest, newest_seen.get(domain)
            )

        if errors and len(errors) == 2 * len(self.games):
            raise UpdateFailed("; ".join(errors))
        for error in errors:
            _LOGGER.warning("Nexus Mods: %s", error)

        self._state = {"newest_created_at": newest_seen}
        self._store.async_delay_save(lambda: self._state or {}, 5)
        return result

    def _detect_new_mods(
        self, domain: str, newest: list[ModSummary], seen_iso: str | None
    ) -> str | None:
        """Fire new_mod events and return the new high-water mark."""
        created = [m.created_at for m in newest if m.created_at]
        high_water = max(created, default=None)
        seen = _parse_iso(seen_iso)
        if seen is None:
            # First poll for this game: baseline only.
            return high_water.isoformat() if high_water else seen_iso
        fresh = sorted(
            (m for m in newest if m.created_at and m.created_at > seen),
            key=lambda m: m.created_at or datetime.min,
        )
        for mod in fresh[-MAX_EVENTS_PER_POLL:]:
            async_dispatcher_send(
                self.hass,
                event_signal(self.config_entry.entry_id),
                domain,
                EVENT_NEW_MOD,
                mod.as_dict(),
            )
        if high_water and high_water > seen:
            return high_water.isoformat()
        return seen_iso


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None
