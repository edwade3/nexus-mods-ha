"""Event entities for bug reports, milestones and new mods."""

from __future__ import annotations

from typing import Any

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import NexusModsConfigEntry
from .const import (
    EVENT_BUG_ACTIVITY,
    EVENT_DOWNLOADS_MILESTONE,
    EVENT_ENDORSEMENTS_MILESTONE,
    EVENT_NEW_BUG,
    EVENT_NEW_MOD,
    EVENT_UNIQUE_DOWNLOADS_MILESTONE,
)
from .coordinator import (
    SCOPE_ACCOUNT,
    AuthorCoordinator,
    GameData,
    GamesCoordinator,
    event_signal,
)
from .entity import AccountEntity, GameEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NexusModsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up event entities."""
    runtime = entry.runtime_data
    entities: list[EventEntity] = [
        AccountEvent(
            runtime.author, entry, "bug_reports", [EVENT_NEW_BUG, EVENT_BUG_ACTIVITY]
        ),
        AccountEvent(
            runtime.author,
            entry,
            "milestones",
            [
                EVENT_DOWNLOADS_MILESTONE,
                EVENT_UNIQUE_DOWNLOADS_MILESTONE,
                EVENT_ENDORSEMENTS_MILESTONE,
            ],
        ),
    ]
    if runtime.games is not None:
        entities.extend(
            NewModEvent(runtime.games, entry, game)
            for game in runtime.games.data.values()
        )
    async_add_entities(entities)


class _DispatchedEvent(EventEntity):
    """Event entity fed by the coordinators' dispatcher signal."""

    _scope: str
    _entry_id: str

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, event_signal(self._entry_id), self._handle_event
            )
        )

    @callback
    def _handle_event(self, scope: str, event_type: str, data: dict[str, Any]) -> None:
        if scope != self._scope or event_type not in self.event_types:
            return
        self._trigger_event(event_type, data)
        self.async_write_ha_state()


class AccountEvent(AccountEntity, _DispatchedEvent):
    """Bug report or milestone events for the account."""

    def __init__(
        self,
        coordinator: AuthorCoordinator,
        entry: NexusModsConfigEntry,
        key: str,
        event_types: list[str],
    ) -> None:
        super().__init__(coordinator, key)
        self._attr_event_types = event_types
        self._scope = SCOPE_ACCOUNT
        self._entry_id = entry.entry_id


class NewModEvent(GameEntity, _DispatchedEvent):
    """Fires when a new mod is published for a followed game."""

    _attr_event_types = [EVENT_NEW_MOD]

    def __init__(
        self,
        coordinator: GamesCoordinator,
        entry: NexusModsConfigEntry,
        game: GameData,
    ) -> None:
        super().__init__(coordinator, entry, game, "new_mods")
        self._scope = game.domain
        self._entry_id = entry.entry_id
