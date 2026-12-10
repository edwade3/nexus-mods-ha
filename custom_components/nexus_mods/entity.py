"""Base entities and device helpers for Nexus Mods."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import NexusUser, TeamMod
from .const import DOMAIN, SITE_URL
from .coordinator import AuthorCoordinator, GameData, GamesCoordinator

if TYPE_CHECKING:
    from . import NexusModsConfigEntry


def account_device(user: NexusUser) -> DeviceInfo:
    """Device representing the Nexus Mods account."""
    return DeviceInfo(
        identifiers={(DOMAIN, f"user_{user.user_id}")},
        name=f"Nexus Mods ({user.name})",
        manufacturer="Nexus Mods",
        model="Premium account" if user.is_premium else "Account",
        entry_type=DeviceEntryType.SERVICE,
        configuration_url=user.profile_url or SITE_URL,
    )


def mod_device(user: NexusUser, mod: TeamMod) -> DeviceInfo:
    """Device representing one of the user's mods."""
    return DeviceInfo(
        identifiers={(DOMAIN, f"mod_{mod.id}")},
        name=mod.name,
        manufacturer="Nexus Mods",
        model=mod.game.name,
        entry_type=DeviceEntryType.SERVICE,
        configuration_url=mod.url,
        via_device=(DOMAIN, f"user_{user.user_id}"),
    )


def game_device(entry: NexusModsConfigEntry, game: GameData) -> DeviceInfo:
    """Device representing a followed game."""
    return DeviceInfo(
        identifiers={(DOMAIN, f"{entry.entry_id}_game_{game.domain}")},
        name=f"{game.name} mods",
        manufacturer="Nexus Mods",
        model=game.domain,
        entry_type=DeviceEntryType.SERVICE,
        configuration_url=f"{SITE_URL}/games/{game.domain}",
    )


class AccountEntity(CoordinatorEntity[AuthorCoordinator]):
    """Entity on the account device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: AuthorCoordinator, key: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.user.user_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = account_device(coordinator.user)


class ModEntity(CoordinatorEntity[AuthorCoordinator]):
    """Entity on a mod device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: AuthorCoordinator, mod: TeamMod, key: str) -> None:
        super().__init__(coordinator)
        self.mod_id = mod.id
        self._attr_unique_id = f"{coordinator.user.user_id}_mod_{mod.id}_{key}"
        self._attr_translation_key = f"mod_{key}"
        self._attr_device_info = mod_device(coordinator.user, mod)

    @property
    def mod(self) -> TeamMod | None:
        return self.coordinator.data.mods.get(self.mod_id)

    @property
    def available(self) -> bool:
        return super().available and self.mod is not None


class GameEntity(CoordinatorEntity[GamesCoordinator]):
    """Entity on a followed-game device."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: GamesCoordinator,
        entry: NexusModsConfigEntry,
        game: GameData,
        key: str,
    ) -> None:
        super().__init__(coordinator)
        self.domain = game.domain
        self._attr_unique_id = f"{entry.entry_id}_game_{game.domain}_{key}"
        self._attr_translation_key = f"game_{key}"
        self._attr_device_info = game_device(entry, game)

    @property
    def game(self) -> GameData | None:
        return (self.coordinator.data or {}).get(self.domain)

    @property
    def available(self) -> bool:
        return super().available and self.game is not None
