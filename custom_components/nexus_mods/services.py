"""Actions for triaging bug reports."""

from __future__ import annotations

from typing import TYPE_CHECKING

import voluptuous as vol

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv

from .api import NexusModsError
from .const import (
    ATTR_BUG_ID,
    ATTR_CONFIG_ENTRY,
    ATTR_FIXED_VERSION,
    ATTR_MESSAGE,
    ATTR_PRIORITY,
    ATTR_STATUS,
    BUG_PRIORITIES,
    BUG_STATUSES,
    DOMAIN,
    SERVICE_REPLY_TO_BUG,
    SERVICE_UPDATE_BUG,
)

if TYPE_CHECKING:
    from . import NexusModsConfigEntry

_BASE = {
    vol.Optional(ATTR_CONFIG_ENTRY): cv.string,
    vol.Required(ATTR_BUG_ID): cv.string,
}

UPDATE_BUG_SCHEMA = vol.All(
    vol.Schema(
        {
            **_BASE,
            vol.Optional(ATTR_STATUS): vol.In(BUG_STATUSES),
            vol.Optional(ATTR_PRIORITY): vol.In(BUG_PRIORITIES),
            vol.Optional(ATTR_FIXED_VERSION): vol.All(cv.string, vol.Length(max=255)),
        }
    ),
    cv.has_at_least_one_key(ATTR_STATUS, ATTR_PRIORITY, ATTR_FIXED_VERSION),
)

REPLY_SCHEMA = vol.Schema(
    {**_BASE, vol.Required(ATTR_MESSAGE): vol.All(cv.string, vol.Length(min=1, max=5000))}
)


def _get_entry(hass: HomeAssistant, call: ServiceCall) -> NexusModsConfigEntry:
    entries = [
        e
        for e in hass.config_entries.async_entries(DOMAIN)
        if e.state is ConfigEntryState.LOADED
    ]
    if entry_id := call.data.get(ATTR_CONFIG_ENTRY):
        entries = [e for e in entries if e.entry_id == entry_id]
        if not entries:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="entry_not_found"
            )
    if not entries:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="no_loaded_entries"
        )
    if len(entries) > 1:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="entry_required"
        )
    return entries[0]


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the integration's actions."""

    async def update_bug(call: ServiceCall) -> None:
        entry = _get_entry(hass, call)
        try:
            await entry.runtime_data.client.update_bug(
                call.data[ATTR_BUG_ID],
                status=call.data.get(ATTR_STATUS),
                priority=call.data.get(ATTR_PRIORITY),
                fixed_version=call.data.get(ATTR_FIXED_VERSION),
            )
        except NexusModsError as err:
            raise HomeAssistantError(f"Could not update bug report: {err}") from err
        await entry.runtime_data.author.async_request_refresh()

    async def reply_to_bug(call: ServiceCall) -> None:
        entry = _get_entry(hass, call)
        bug_id = call.data[ATTR_BUG_ID]
        try:
            await entry.runtime_data.client.reply_to_bug(bug_id, call.data[ATTR_MESSAGE])
        except NexusModsError as err:
            raise HomeAssistantError(f"Could not reply to bug report: {err}") from err
        entry.runtime_data.author.note_own_reply(bug_id)
        await entry.runtime_data.author.async_request_refresh()

    hass.services.async_register(
        DOMAIN, SERVICE_UPDATE_BUG, update_bug, schema=UPDATE_BUG_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_REPLY_TO_BUG, reply_to_bug, schema=REPLY_SCHEMA
    )
