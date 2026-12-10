"""Constants for the Nexus Mods integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "nexus_mods"

API_V1_URL: Final = "https://api.nexusmods.com/v1"
API_V3_URL: Final = "https://api.nexusmods.com/v3"
SITE_URL: Final = "https://www.nexusmods.com"

CONF_GAMES: Final = "games"
CONF_AUTHOR_INTERVAL: Final = "author_scan_interval"
CONF_GAMES_INTERVAL: Final = "games_scan_interval"
CONF_INCLUDE_ADULT: Final = "include_adult"

DEFAULT_AUTHOR_INTERVAL: Final = 15  # minutes
DEFAULT_GAMES_INTERVAL: Final = 30  # minutes
MIN_INTERVAL: Final = 5  # minutes

AUTHOR_SCAN_INTERVAL: Final = timedelta(minutes=DEFAULT_AUTHOR_INTERVAL)
GAMES_SCAN_INTERVAL: Final = timedelta(minutes=DEFAULT_GAMES_INTERVAL)

# How many of the newest mods to fetch per followed game on each poll.
NEW_MODS_PAGE_SIZE: Final = 20

# Download and endorsement counts that fire a milestone event when crossed.
MILESTONES: Final[tuple[int, ...]] = (
    100,
    250,
    500,
    1_000,
    2_500,
    5_000,
    10_000,
    25_000,
    50_000,
    100_000,
    250_000,
    500_000,
    1_000_000,
    2_500_000,
    5_000_000,
    10_000_000,
    25_000_000,
    50_000_000,
    100_000_000,
)

BUG_STATUSES: Final = (
    "new",
    "known_issue",
    "investigating",
    "needs_more_info",
    "fixed",
    "duplicate",
    "not_a_bug",
    "wont_fix",
)
BUG_PRIORITIES: Final = ("not_set", "low", "medium", "high")

# Services
SERVICE_UPDATE_BUG: Final = "update_bug"
SERVICE_REPLY_TO_BUG: Final = "reply_to_bug"
ATTR_CONFIG_ENTRY: Final = "config_entry_id"
ATTR_BUG_ID: Final = "bug_id"
ATTR_STATUS: Final = "status"
ATTR_PRIORITY: Final = "priority"
ATTR_FIXED_VERSION: Final = "fixed_version"
ATTR_MESSAGE: Final = "message"

# Event types (event entities)
EVENT_NEW_BUG: Final = "new_bug"
EVENT_BUG_ACTIVITY: Final = "bug_activity"
EVENT_DOWNLOADS_MILESTONE: Final = "downloads_milestone"
EVENT_UNIQUE_DOWNLOADS_MILESTONE: Final = "unique_downloads_milestone"
EVENT_ENDORSEMENTS_MILESTONE: Final = "endorsements_milestone"
EVENT_NEW_MOD: Final = "new_mod"

STORAGE_VERSION: Final = 1
