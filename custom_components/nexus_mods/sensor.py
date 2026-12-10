"""Sensors for Nexus Mods."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.const import EntityCategory
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import NexusModsConfigEntry
from .api import TeamMod
from .coordinator import AuthorCoordinator, AuthorData, GameData, GamesCoordinator
from .entity import AccountEntity, GameEntity, ModEntity

PARALLEL_UPDATES = 0

# Attributes are capped so the recorder doesn't store huge blobs.
MAX_LIST_ATTR = 10


@dataclass(frozen=True, kw_only=True)
class AccountSensorDescription(SensorEntityDescription):
    value_fn: Callable[[AuthorData], int]


@dataclass(frozen=True, kw_only=True)
class ModSensorDescription(SensorEntityDescription):
    value_fn: Callable[[TeamMod], int | datetime | None]


def _count(**kwargs: Any) -> dict[str, Any]:
    return {"state_class": SensorStateClass.MEASUREMENT, **kwargs}


ACCOUNT_SENSORS: tuple[AccountSensorDescription, ...] = (
    AccountSensorDescription(
        key="total_downloads",
        icon="mdi:download",
        native_unit_of_measurement="downloads",
        value_fn=lambda d: d.total_downloads,
        **_count(),
    ),
    AccountSensorDescription(
        key="total_unique_downloads",
        icon="mdi:account-arrow-down",
        native_unit_of_measurement="downloads",
        value_fn=lambda d: d.total_unique_downloads,
        **_count(),
    ),
    AccountSensorDescription(
        key="total_endorsements",
        icon="mdi:thumb-up",
        native_unit_of_measurement="endorsements",
        value_fn=lambda d: d.total_endorsements,
        **_count(),
    ),
    AccountSensorDescription(
        key="total_views",
        icon="mdi:eye",
        native_unit_of_measurement="views",
        value_fn=lambda d: d.total_views,
        entity_registry_enabled_default=False,
        **_count(),
    ),
    AccountSensorDescription(
        key="open_bugs",
        icon="mdi:bug",
        native_unit_of_measurement="reports",
        value_fn=lambda d: len(d.open_bugs),
        **_count(),
    ),
    AccountSensorDescription(
        key="mod_count",
        icon="mdi:puzzle",
        native_unit_of_measurement="mods",
        value_fn=lambda d: len(d.mods),
        **_count(),
    ),
    AccountSensorDescription(
        key="quarantined_files",
        icon="mdi:shield-alert",
        native_unit_of_measurement="files",
        value_fn=lambda d: d.quarantined_files,
        **_count(),
    ),
    AccountSensorDescription(
        key="pending_media",
        icon="mdi:image-multiple",
        native_unit_of_measurement="items",
        value_fn=lambda d: d.pending_media,
        **_count(),
    ),
)

MOD_SENSORS: tuple[ModSensorDescription, ...] = (
    ModSensorDescription(
        key="downloads",
        icon="mdi:download",
        native_unit_of_measurement="downloads",
        value_fn=lambda m: m.downloads,
        **_count(),
    ),
    ModSensorDescription(
        key="unique_downloads",
        icon="mdi:account-arrow-down",
        native_unit_of_measurement="downloads",
        value_fn=lambda m: m.unique_downloads,
        **_count(),
    ),
    ModSensorDescription(
        key="endorsements",
        icon="mdi:thumb-up",
        native_unit_of_measurement="endorsements",
        value_fn=lambda m: m.endorsements,
        **_count(),
    ),
    ModSensorDescription(
        key="views",
        icon="mdi:eye",
        native_unit_of_measurement="views",
        value_fn=lambda m: m.views,
        **_count(),
    ),
    ModSensorDescription(
        key="open_bugs",
        icon="mdi:bug",
        native_unit_of_measurement="reports",
        value_fn=lambda m: m.open_bug_count,
        **_count(),
    ),
    ModSensorDescription(
        key="comments",
        icon="mdi:comment-multiple",
        native_unit_of_measurement="comments",
        value_fn=lambda m: m.comment_count,
        **_count(),
    ),
    ModSensorDescription(
        key="files",
        icon="mdi:file-multiple",
        native_unit_of_measurement="files",
        value_fn=lambda m: m.file_count,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        **_count(),
    ),
    ModSensorDescription(
        key="quarantined_files",
        icon="mdi:shield-alert",
        native_unit_of_measurement="files",
        value_fn=lambda m: m.quarantined_file_count,
        entity_category=EntityCategory.DIAGNOSTIC,
        **_count(),
    ),
    ModSensorDescription(
        key="pending_media",
        icon="mdi:image-multiple",
        native_unit_of_measurement="items",
        value_fn=lambda m: m.pending_media_count,
        entity_registry_enabled_default=False,
        **_count(),
    ),
    ModSensorDescription(
        key="articles",
        icon="mdi:newspaper",
        native_unit_of_measurement="articles",
        value_fn=lambda m: m.article_count,
        entity_registry_enabled_default=False,
        **_count(),
    ),
    ModSensorDescription(
        key="discussions",
        icon="mdi:forum",
        native_unit_of_measurement="topics",
        value_fn=lambda m: m.discussion_count,
        entity_registry_enabled_default=False,
        **_count(),
    ),
    ModSensorDescription(
        key="last_updated",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda m: m.updated_at,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NexusModsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Nexus Mods sensors."""
    runtime = entry.runtime_data
    author = runtime.author

    async_add_entities(AccountSensor(author, d) for d in ACCOUNT_SENSORS)

    # Mods can be published (or shared with the user) after setup, so add
    # their entities whenever a new mod id shows up.
    known_mods: set[str] = set()

    @callback
    def _add_new_mods() -> None:
        new = [m for m in author.data.mods.values() if m.id not in known_mods]
        if not new:
            return
        known_mods.update(m.id for m in new)
        async_add_entities(
            ModSensor(author, mod, d) for mod in new for d in MOD_SENSORS
        )

    _add_new_mods()
    entry.async_on_unload(author.async_add_listener(_add_new_mods))

    if (games := runtime.games) is not None:
        entities: list[SensorEntity] = []
        for game in games.data.values():
            entities.append(TrendingSensor(games, entry, game))
            entities.append(NewestModSensor(games, entry, game))
        async_add_entities(entities)


class AccountSensor(AccountEntity, SensorEntity):
    """Account-wide total."""

    entity_description: AccountSensorDescription

    def __init__(
        self, coordinator: AuthorCoordinator, description: AccountSensorDescription
    ) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> int:
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.key != "open_bugs":
            return None
        bugs = self.coordinator.data.open_bugs
        return {
            "new": sum(1 for b in bugs if b.status == "new"),
            "high_priority": sum(1 for b in bugs if b.priority == "high"),
            "latest": [
                {
                    "bug_id": b.id,
                    "title": b.title,
                    "mod": b.mod_name,
                    "status": b.status,
                    "priority": b.priority,
                    "url": b.url,
                }
                for b in bugs[:MAX_LIST_ATTR]
            ],
        }


class ModSensor(ModEntity, SensorEntity):
    """A stat for one mod."""

    entity_description: ModSensorDescription

    def __init__(
        self,
        coordinator: AuthorCoordinator,
        mod: TeamMod,
        description: ModSensorDescription,
    ) -> None:
        super().__init__(coordinator, mod, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> int | datetime | None:
        mod = self.mod
        return self.entity_description.value_fn(mod) if mod else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        mod = self.mod
        if mod is None or self.entity_description.key != "downloads":
            return None
        return {
            "game": mod.game.name,
            "category": mod.category,
            "affiliation": mod.affiliation,
            "bug_tracker": mod.bug_tracker,
            "url": mod.url,
        }

    @property
    def entity_picture(self) -> str | None:
        if self.entity_description.key == "downloads" and (mod := self.mod):
            return mod.thumbnail_url
        return None


class TrendingSensor(GameEntity, SensorEntity):
    """Name of the #1 trending mod, with the top 5 as attributes."""

    _attr_icon = "mdi:fire"

    def __init__(
        self, coordinator: GamesCoordinator, entry: NexusModsConfigEntry, game: GameData
    ) -> None:
        super().__init__(coordinator, entry, game, "trending")

    @property
    def native_value(self) -> str | None:
        game = self.game
        if not game or not game.trending:
            return None
        return game.trending[0].name[:255]

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        game = self.game
        if not game:
            return None
        top = game.trending[0] if game.trending else None
        return {
            "author": top.author if top else None,
            "summary": top.summary if top else None,
            "url": top.url if top else None,
            "mods": [m.as_dict() for m in game.trending],
        }

    @property
    def entity_picture(self) -> str | None:
        game = self.game
        return game.trending[0].picture_url if game and game.trending else None


class NewestModSensor(GameEntity, SensorEntity):
    """Name of the newest mod, with recent uploads as attributes."""

    _attr_icon = "mdi:new-box"

    def __init__(
        self, coordinator: GamesCoordinator, entry: NexusModsConfigEntry, game: GameData
    ) -> None:
        super().__init__(coordinator, entry, game, "newest_mod")

    @property
    def native_value(self) -> str | None:
        game = self.game
        if not game or not game.newest:
            return None
        return game.newest[0].name[:255]

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        game = self.game
        if not game:
            return None
        top = game.newest[0] if game.newest else None
        return {
            "author": top.author if top else None,
            "summary": top.summary if top else None,
            "category": top.category if top else None,
            "url": top.url if top else None,
            "created_at": top.created_at.isoformat()
            if top and top.created_at
            else None,
            "mods": [m.as_dict() for m in game.newest[:MAX_LIST_ATTR]],
        }

    @property
    def entity_picture(self) -> str | None:
        game = self.game
        return game.newest[0].thumbnail_url if game and game.newest else None
