"""Diagnostics for Nexus Mods."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant

from . import NexusModsConfigEntry

TO_REDACT = {CONF_API_KEY}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: NexusModsConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    runtime = entry.runtime_data
    author = runtime.author.data
    games = runtime.games.data if runtime.games else {}
    return {
        "entry": {
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": dict(entry.options),
        },
        "user": {
            "is_premium": runtime.user.is_premium,
            "is_supporter": runtime.user.is_supporter,
        },
        "author": {
            "mod_count": len(author.mods),
            "open_bug_count": len(author.open_bugs),
            "has_undeclared_ai_mods": author.has_undeclared_ai_mods,
            "last_update_success": runtime.author.last_update_success,
        },
        "games": {
            domain: {
                "trending": len(game.trending),
                "newest": len(game.newest),
            }
            for domain, game in games.items()
        },
        "rate_limit_headers": runtime.client.rate_limit.headers,
    }
