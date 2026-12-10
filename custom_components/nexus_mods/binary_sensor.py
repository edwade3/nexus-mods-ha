"""Binary sensors for Nexus Mods."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import NexusModsConfigEntry
from .coordinator import AuthorCoordinator, AuthorData
from .entity import AccountEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class AccountBinaryDescription(BinarySensorEntityDescription):
    value_fn: Callable[[AuthorData], bool]


ACCOUNT_BINARY_SENSORS: tuple[AccountBinaryDescription, ...] = (
    AccountBinaryDescription(
        key="undeclared_ai_mods",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda d: d.has_undeclared_ai_mods,
    ),
    AccountBinaryDescription(
        key="files_quarantined",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda d: d.quarantined_files > 0,
    ),
    AccountBinaryDescription(
        key="media_awaiting_approval",
        icon="mdi:image-search",
        value_fn=lambda d: d.pending_media > 0,
    ),
    AccountBinaryDescription(
        key="new_bug_reports",
        icon="mdi:bug-check",
        value_fn=lambda d: any(b.status == "new" for b in d.open_bugs),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NexusModsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Nexus Mods binary sensors."""
    author = entry.runtime_data.author
    async_add_entities(
        AccountBinarySensor(author, d) for d in ACCOUNT_BINARY_SENSORS
    )


class AccountBinarySensor(AccountEntity, BinarySensorEntity):
    """Account-wide flag."""

    entity_description: AccountBinaryDescription

    def __init__(
        self, coordinator: AuthorCoordinator, description: AccountBinaryDescription
    ) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool:
        return self.entity_description.value_fn(self.coordinator.data)
