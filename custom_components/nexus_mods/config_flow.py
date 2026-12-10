"""Config flow for Nexus Mods."""

from __future__ import annotations

from collections.abc import Mapping
import logging
import re
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_API_KEY
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import (
    NexusModsAuthError,
    NexusModsClient,
    NexusModsError,
    NexusUser,
)
from .const import (
    CONF_AUTHOR_INTERVAL,
    CONF_GAMES,
    CONF_GAMES_INTERVAL,
    CONF_INCLUDE_ADULT,
    DEFAULT_AUTHOR_INTERVAL,
    DEFAULT_GAMES_INTERVAL,
    DOMAIN,
    MIN_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)

API_KEY_SCHEMA = vol.Schema(
    {vol.Required(CONF_API_KEY): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))}
)

API_KEYS_URL = "https://www.nexusmods.com/settings/api-keys"
_DOMAIN_RE = re.compile(r"^[a-z0-9]+$")
_GAME_URL_RE = re.compile(r"nexusmods\.com/(?:games/)?([a-z0-9]+)", re.IGNORECASE)


def normalise_game(value: str) -> str:
    """Accept a game domain or a nexusmods.com game URL."""
    value = value.strip()
    if match := _GAME_URL_RE.search(value):
        return match.group(1).lower()
    return value.lower()


class NexusModsConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Nexus Mods."""

    VERSION = 1

    async def _validate(self, api_key: str) -> tuple[NexusUser | None, dict[str, str]]:
        client = NexusModsClient(async_get_clientsession(self.hass), api_key)
        try:
            return await client.validate(), {}
        except NexusModsAuthError:
            return None, {"base": "invalid_auth"}
        except NexusModsError:
            return None, {"base": "cannot_connect"}
        except Exception:
            _LOGGER.exception("Unexpected error validating Nexus Mods API key")
            return None, {"base": "unknown"}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the API key."""
        errors: dict[str, str] = {}
        if user_input is not None:
            user, errors = await self._validate(user_input[CONF_API_KEY])
            if user:
                await self.async_set_unique_id(user.user_id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=user.name,
                    data={CONF_API_KEY: user_input[CONF_API_KEY]},
                    options={
                        CONF_GAMES: [],
                        CONF_INCLUDE_ADULT: False,
                        CONF_AUTHOR_INTERVAL: DEFAULT_AUTHOR_INTERVAL,
                        CONF_GAMES_INTERVAL: DEFAULT_GAMES_INTERVAL,
                    },
                )
        return self.async_show_form(
            step_id="user",
            data_schema=API_KEY_SCHEMA,
            errors=errors,
            description_placeholders={"api_keys_url": API_KEYS_URL},
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start reauthentication."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a new API key."""
        errors: dict[str, str] = {}
        if user_input is not None:
            user, errors = await self._validate(user_input[CONF_API_KEY])
            if user:
                await self.async_set_unique_id(user.user_id)
                self._abort_if_unique_id_mismatch(reason="wrong_account")
                return self.async_update_reload_and_abort(
                    self._get_reauth_entry(),
                    data_updates={CONF_API_KEY: user_input[CONF_API_KEY]},
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=API_KEY_SCHEMA,
            errors=errors,
            description_placeholders={"api_keys_url": API_KEYS_URL},
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow."""
        return NexusModsOptionsFlow()


class NexusModsOptionsFlow(OptionsFlow):
    """Choose games to follow and polling intervals."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        placeholders: dict[str, str] = {"bad_games": ""}
        options = self.config_entry.options

        if user_input is not None:
            games = []
            for raw in user_input.get(CONF_GAMES, []):
                if raw and raw.strip():
                    game = normalise_game(raw)
                    if game not in games:
                        games.append(game)
            bad = [g for g in games if not _DOMAIN_RE.match(g)]
            if not bad:
                bad = await self._unknown_games(games)
            if bad:
                errors[CONF_GAMES] = "unknown_game"
                placeholders["bad_games"] = ", ".join(bad)
            else:
                return self.async_create_entry(
                    data={
                        CONF_GAMES: games,
                        CONF_INCLUDE_ADULT: user_input.get(CONF_INCLUDE_ADULT, False),
                        CONF_AUTHOR_INTERVAL: int(user_input[CONF_AUTHOR_INTERVAL]),
                        CONF_GAMES_INTERVAL: int(user_input[CONF_GAMES_INTERVAL]),
                    }
                )
            options = {**options, **user_input}

        interval = NumberSelector(
            NumberSelectorConfig(
                min=MIN_INTERVAL,
                max=1440,
                step=1,
                unit_of_measurement="min",
                mode=NumberSelectorMode.BOX,
            )
        )
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_GAMES, default=list(options.get(CONF_GAMES, []))
                ): TextSelector(TextSelectorConfig(multiple=True)),
                vol.Optional(
                    CONF_INCLUDE_ADULT,
                    default=bool(options.get(CONF_INCLUDE_ADULT, False)),
                ): BooleanSelector(),
                vol.Required(
                    CONF_AUTHOR_INTERVAL,
                    default=options.get(CONF_AUTHOR_INTERVAL, DEFAULT_AUTHOR_INTERVAL),
                ): interval,
                vol.Required(
                    CONF_GAMES_INTERVAL,
                    default=options.get(CONF_GAMES_INTERVAL, DEFAULT_GAMES_INTERVAL),
                ): interval,
            }
        )
        return self.async_show_form(
            step_id="init",
            data_schema=schema,
            errors=errors,
            description_placeholders=placeholders,
        )

    async def _unknown_games(self, games: list[str]) -> list[str]:
        """Return the game domains Nexus Mods doesn't recognise."""
        client = NexusModsClient(async_get_clientsession(self.hass), "")
        bad = []
        for game in games:
            try:
                await client.get_trending(game)
            except NexusModsError:
                bad.append(game)
        return bad
