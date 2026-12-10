"""Small async client for the Nexus Mods API (v3, plus v1 for key validation)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import logging
from typing import Any

import aiohttp

from .const import API_V1_URL, API_V3_URL

_LOGGER = logging.getLogger(__name__)

APPLICATION_NAME = "Home Assistant Nexus Mods (Community)"
APPLICATION_VERSION = "0.1.0"
USER_AGENT = f"HomeAssistant-NexusMods-Community/{APPLICATION_VERSION}"
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=30)
MAX_PAGES = 50  # safety stop for pagination loops


class NexusModsError(Exception):
    """Base error for the Nexus Mods API."""


class NexusModsAuthError(NexusModsError):
    """The API key is missing, invalid or expired."""


class NexusModsRateLimitError(NexusModsError):
    """The API rate limit was hit."""


class NexusModsConnectionError(NexusModsError):
    """The API could not be reached."""


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------


@dataclass(slots=True)
class NexusUser:
    """The user an API key belongs to (from v1 users/validate)."""

    user_id: str
    name: str
    is_premium: bool
    is_supporter: bool
    profile_url: str | None

    @classmethod
    def from_v1(cls, data: dict[str, Any]) -> NexusUser:
        return cls(
            user_id=str(data["user_id"]),
            name=data.get("name") or str(data["user_id"]),
            is_premium=bool(data.get("is_premium", data.get("is_premium?", False))),
            is_supporter=bool(
                data.get("is_supporter", data.get("is_supporter?", False))
            ),
            profile_url=data.get("profile_url"),
        )


@dataclass(slots=True)
class Game:
    """A game, as embedded in other objects."""

    id: str
    name: str
    domain_name: str

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> Game:
        return cls(
            id=str(data["id"]), name=data["name"], domain_name=data["domain_name"]
        )


@dataclass(slots=True)
class TeamMod:
    """A mod the user owns or contributes to (GET /team-mods)."""

    id: str
    game_scoped_id: str
    name: str
    game: Game
    thumbnail_url: str | None
    status: str | None
    affiliation: str
    bug_tracker: str
    category: str | None
    downloads: int
    unique_downloads: int
    views: int
    endorsements: int
    open_bug_count: int
    comment_count: int
    file_count: int
    quarantined_file_count: int
    media_count: int
    pending_media_count: int
    article_count: int
    discussion_count: int
    updated_at: datetime | None

    @property
    def url(self) -> str:
        return f"https://www.nexusmods.com/{self.game.domain_name}/mods/{self.game_scoped_id}"

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> TeamMod:
        mod = data["mod"]
        stats = data.get("stats") or {}
        category = data.get("category") or None
        return cls(
            id=str(mod["id"]),
            game_scoped_id=str(mod["game_scoped_id"]),
            name=mod["name"],
            game=Game.from_api(mod["game"]),
            thumbnail_url=mod.get("thumbnail_url"),
            status=mod.get("status"),
            affiliation=data.get("affiliation", "owner"),
            bug_tracker=data.get("bug_tracker", "disabled"),
            category=category.get("name") if category else None,
            downloads=int(stats.get("downloads", 0)),
            unique_downloads=int(stats.get("unique_downloads", 0)),
            views=int(stats.get("views", 0)),
            endorsements=int(stats.get("endorsements", 0)),
            open_bug_count=int(data.get("open_bug_count", 0)),
            comment_count=int(data.get("comment_count", 0)),
            file_count=int(data.get("file_count", 0)),
            quarantined_file_count=int(data.get("quarantined_file_count", 0)),
            media_count=int(data.get("media_count", 0)),
            pending_media_count=int(data.get("pending_media_count", 0)),
            article_count=int(data.get("article_count", 0)),
            discussion_count=int(data.get("discussion_count", 0)),
            updated_at=_parse_dt(data.get("updated_at")),
        )


@dataclass(slots=True)
class TeamModsResult:
    """All of the user's team mods."""

    mods: list[TeamMod]
    has_undeclared_ai_mods: bool


@dataclass(slots=True)
class ModBug:
    """A bug report on one of the user's team mods (GET /mod-bugs)."""

    id: str
    mod_id: str
    mod_name: str
    game_domain: str
    title: str
    description: str
    status: str
    priority: str
    is_private: bool
    is_locked: bool
    reporter: str | None
    downloaded_version: str | None
    fixed_version: str | None
    reply_count: int
    created_at: datetime | None
    last_activity_at: datetime | None
    url: str

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> ModBug:
        mod = data.get("mod") or {}
        game = mod.get("game") or {}
        reporter = data.get("reporter") or {}
        downloaded = data.get("downloaded_version") or None
        downloaded_str = None
        if downloaded:
            downloaded_str = downloaded.get("file_name")
            if downloaded.get("version"):
                downloaded_str = f"{downloaded_str} ({downloaded['version']})"
        return cls(
            id=str(data["id"]),
            mod_id=str(mod.get("id", "")),
            mod_name=mod.get("name", ""),
            game_domain=game.get("domain_name", ""),
            title=data.get("title", ""),
            description=data.get("description", ""),
            status=data.get("status", "new"),
            priority=data.get("priority", "not_set"),
            is_private=bool(data.get("is_private", False)),
            is_locked=bool(data.get("is_locked", False)),
            reporter=reporter.get("name"),
            downloaded_version=downloaded_str,
            fixed_version=data.get("fixed_version"),
            reply_count=int(data.get("reply_count", 0)),
            created_at=_parse_dt(data.get("created_at")),
            last_activity_at=_parse_dt(data.get("last_activity_at")),
            url=data.get("url", ""),
        )

    def as_event_data(self) -> dict[str, Any]:
        """Flat, JSON-friendly attributes for events."""
        return {
            "bug_id": self.id,
            "title": self.title,
            "description": self.description[:1000],
            "status": self.status,
            "priority": self.priority,
            "reporter": self.reporter,
            "mod_id": self.mod_id,
            "mod_name": self.mod_name,
            "game": self.game_domain,
            "downloaded_version": self.downloaded_version,
            "reply_count": self.reply_count,
            "is_private": self.is_private,
            "url": self.url,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


@dataclass(slots=True)
class TrendingMod:
    """An entry in a game's public trending feed."""

    name: str
    author: str | None
    summary: str | None
    picture_url: str | None
    url: str

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> TrendingMod:
        return cls(
            name=data["name"],
            author=data.get("author"),
            summary=data.get("summary"),
            picture_url=data.get("picture_url"),
            url=data["mod_page_url"],
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "author": self.author,
            "summary": self.summary,
            "picture_url": self.picture_url,
            "url": self.url,
        }


@dataclass(slots=True)
class ModSummary:
    """A mod in search results (POST /mods/search)."""

    id: str
    game_scoped_id: str
    game: Game
    name: str
    summary: str | None
    version: str | None
    author: str | None
    category: str | None
    thumbnail_url: str | None
    endorsements: int
    downloads: int
    unique_downloads: int
    created_at: datetime | None
    updated_at: datetime | None
    adult: bool

    @property
    def url(self) -> str:
        return f"https://www.nexusmods.com/{self.game.domain_name}/mods/{self.game_scoped_id}"

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> ModSummary:
        author = data.get("author") or {}
        category = data.get("category") or {}
        return cls(
            id=str(data["id"]),
            game_scoped_id=str(data["game_scoped_id"]),
            game=Game.from_api(data["game"]),
            name=data["name"],
            summary=data.get("summary"),
            version=data.get("version"),
            author=author.get("name"),
            category=category.get("name"),
            thumbnail_url=data.get("thumbnail_url"),
            endorsements=int(data.get("endorsements", 0)),
            downloads=int(data.get("downloads", 0)),
            unique_downloads=int(data.get("unique_downloads", 0)),
            created_at=_parse_dt(data.get("created_at")),
            updated_at=_parse_dt(data.get("updated_at")),
            adult=bool(data.get("adult", False)),
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "author": self.author,
            "summary": self.summary,
            "version": self.version,
            "category": self.category,
            "thumbnail_url": self.thumbnail_url,
            "url": self.url,
            "game": self.game.domain_name,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


@dataclass(slots=True)
class RateLimit:
    """Most recent rate limit headers seen, if the API sends any."""

    headers: dict[str, str] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------


class NexusModsClient:
    """Async Nexus Mods API client."""

    def __init__(self, session: aiohttp.ClientSession, api_key: str) -> None:
        self._session = session
        self._api_key = api_key
        self.rate_limit = RateLimit()

    async def _request(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
        auth: bool = True,
    ) -> Any:
        # Application-Name/Version are asked for by the API Acceptable Use Policy.
        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
            "Application-Name": APPLICATION_NAME,
            "Application-Version": APPLICATION_VERSION,
        }
        if auth:
            headers["apikey"] = self._api_key
        try:
            async with self._session.request(
                method,
                url,
                params=params,
                json=json,
                headers=headers,
                timeout=REQUEST_TIMEOUT,
            ) as resp:
                rl = {
                    k.lower(): v
                    for k, v in resp.headers.items()
                    if k.lower().startswith(("x-rl-", "ratelimit", "x-ratelimit"))
                }
                if rl:
                    self.rate_limit.headers = rl
                if resp.status == 401:
                    raise NexusModsAuthError(f"401 from {url}")
                if resp.status == 429:
                    raise NexusModsRateLimitError(f"Rate limited on {url}")
                if resp.status == 204:
                    return None
                if resp.status >= 400:
                    detail = await resp.text()
                    raise NexusModsError(
                        f"{method} {url} failed with {resp.status}: {detail[:300]}"
                    )
                return await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError) as err:
            raise NexusModsConnectionError(f"Error talking to {url}: {err}") from err

    # -- account ------------------------------------------------------------

    async def validate(self) -> NexusUser:
        """Validate the API key and return its user."""
        data = await self._request("GET", f"{API_V1_URL}/users/validate.json")
        if not isinstance(data, dict) or "user_id" not in data:
            raise NexusModsAuthError("Unexpected response from users/validate")
        return NexusUser.from_v1(data)

    # -- author -------------------------------------------------------------

    async def get_team_mods(self) -> TeamModsResult:
        """Return every mod the user owns or contributes to."""
        mods: list[TeamMod] = []
        has_ai = False
        page = 1
        while page <= MAX_PAGES:
            body = await self._request(
                "GET",
                f"{API_V3_URL}/team-mods",
                params={"page": page, "page_size": 100, "sort": "name"},
            )
            data = body.get("data") or {}
            has_ai = has_ai or bool(data.get("has_undeclared_ai_mods"))
            mods.extend(TeamMod.from_api(m) for m in data.get("mods") or [])
            meta = body.get("meta") or {}
            total = int(meta.get("total_count", len(mods)))
            if len(mods) >= total or not data.get("mods"):
                break
            page += 1
        return TeamModsResult(mods=mods, has_undeclared_ai_mods=has_ai)

    async def get_open_bugs(self) -> list[ModBug]:
        """Return every open bug report across the user's team mods."""
        bugs: list[ModBug] = []
        page = 1
        while page <= MAX_PAGES:
            body = await self._request(
                "GET",
                f"{API_V3_URL}/mod-bugs",
                params={
                    "state": "open",
                    "sort": "newest",
                    "page": page,
                    "page_size": 100,
                },
            )
            items = (body.get("data") or {}).get("bugs") or []
            bugs.extend(ModBug.from_api(b) for b in items)
            total = int((body.get("meta") or {}).get("total_count", len(bugs)))
            if len(bugs) >= total or not items:
                break
            page += 1
        return bugs

    async def update_bug(
        self,
        bug_id: str,
        *,
        status: str | None = None,
        priority: str | None = None,
        fixed_version: str | None = None,
        clear_fixed_version: bool = False,
    ) -> None:
        """Change a bug report's status, priority or fixed version."""
        payload: dict[str, Any] = {}
        if status:
            payload["status"] = status
        if priority:
            payload["priority"] = priority
        if fixed_version:
            payload["fixed_version"] = fixed_version
        elif clear_fixed_version:
            payload["fixed_version"] = None
        if not payload:
            raise ValueError("Nothing to update")
        await self._request("PATCH", f"{API_V3_URL}/mod-bugs/{bug_id}", json=payload)

    async def reply_to_bug(self, bug_id: str, content: str) -> None:
        """Post a reply on a bug report."""
        await self._request(
            "POST",
            f"{API_V3_URL}/mod-bugs/{bug_id}/replies",
            json={"content": content},
        )

    # -- games --------------------------------------------------------------

    async def get_trending(self, game_domain: str) -> list[TrendingMod]:
        """Public top-5 trending feed for a game."""
        body = await self._request(
            "GET",
            f"{API_V3_URL}/games/{game_domain}/trending-mods",
            auth=False,
        )
        return [TrendingMod.from_api(m) for m in (body.get("data") or {}).get("mods") or []]

    async def get_newest_mods(
        self, game_domain: str, *, include_adult: bool, page_size: int
    ) -> list[ModSummary]:
        """Most recently created mods for a game."""
        body = await self._request(
            "POST",
            f"{API_V3_URL}/mods/search",
            json={
                "filters": {
                    "games": [game_domain],
                    "adult": "include" if include_adult else "exclude",
                },
                "sort": {"field": "new", "direction": "desc"},
                "pagination": {"type": "page", "page": 1, "page_size": page_size},
            },
        )
        return [ModSummary.from_api(m) for m in (body.get("data") or {}).get("mods") or []]
