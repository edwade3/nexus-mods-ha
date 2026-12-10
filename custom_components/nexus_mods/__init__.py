"""The Nexus Mods integration."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_API_KEY, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import NexusModsAuthError, NexusModsClient, NexusModsError, NexusUser
from .const import (
    CONF_AUTHOR_INTERVAL,
    CONF_GAMES,
    CONF_GAMES_INTERVAL,
    CONF_INCLUDE_ADULT,
    DEFAULT_AUTHOR_INTERVAL,
    DEFAULT_GAMES_INTERVAL,
    DOMAIN,
)
from .coordinator import AuthorCoordinator, GamesCoordinator
from .services import async_setup_services

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.EVENT,
    Platform.IMAGE,
    Platform.SENSOR,
]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


@dataclass(slots=True)
class NexusModsRuntimeData:
    """Objects shared by the platforms of one config entry."""

    client: NexusModsClient
    user: NexusUser
    author: AuthorCoordinator
    games: GamesCoordinator | None


type NexusModsConfigEntry = ConfigEntry[NexusModsRuntimeData]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the integration's actions."""
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: NexusModsConfigEntry) -> bool:
    """Set up Nexus Mods from a config entry."""
    client = NexusModsClient(async_get_clientsession(hass), entry.data[CONF_API_KEY])
    try:
        user = await client.validate()
    except NexusModsAuthError as err:
        raise ConfigEntryAuthFailed("The Nexus Mods API key was rejected") from err
    except NexusModsError as err:
        raise ConfigEntryNotReady(f"Could not reach Nexus Mods: {err}") from err

    options = entry.options
    author = AuthorCoordinator(
        hass,
        entry,
        client,
        user,
        timedelta(minutes=options.get(CONF_AUTHOR_INTERVAL, DEFAULT_AUTHOR_INTERVAL)),
    )
    await author.async_config_entry_first_refresh()

    games: GamesCoordinator | None = None
    if followed := list(options.get(CONF_GAMES, [])):
        games = GamesCoordinator(
            hass,
            entry,
            client,
            followed,
            bool(options.get(CONF_INCLUDE_ADULT, False)),
            timedelta(
                minutes=options.get(CONF_GAMES_INTERVAL, DEFAULT_GAMES_INTERVAL)
            ),
        )
        await games.async_config_entry_first_refresh()

    entry.runtime_data = NexusModsRuntimeData(
        client=client, user=user, author=author, games=games
    )
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_options_updated(
    hass: HomeAssistant, entry: NexusModsConfigEntry
) -> None:
    """Reload when the followed games or intervals change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: NexusModsConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
