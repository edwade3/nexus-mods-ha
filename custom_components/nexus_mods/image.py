"""Image of the top trending mod for each followed game."""

from __future__ import annotations

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import NexusModsConfigEntry
from .coordinator import GameData, GamesCoordinator
from .entity import GameEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NexusModsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up trending mod images."""
    games = entry.runtime_data.games
    if games is None:
        return
    async_add_entities(
        TrendingModImage(hass, games, entry, game) for game in games.data.values()
    )


class TrendingModImage(GameEntity, ImageEntity):
    """Main picture of the #1 trending mod."""

    def __init__(
        self,
        hass: HomeAssistant,
        coordinator: GamesCoordinator,
        entry: NexusModsConfigEntry,
        game: GameData,
    ) -> None:
        GameEntity.__init__(self, coordinator, entry, game, "trending_image")
        ImageEntity.__init__(self, hass)
        self._attr_image_url = self._current_url()
        self._attr_image_last_updated = dt_util.utcnow()

    def _current_url(self) -> str | None:
        game = self.game
        if game and game.trending:
            return game.trending[0].picture_url
        return None

    @callback
    def _handle_coordinator_update(self) -> None:
        url = self._current_url()
        if url != self._attr_image_url:
            self._attr_image_url = url
            self._attr_image_last_updated = dt_util.utcnow()
            self._cached_image = None
        super()._handle_coordinator_update()

    @property
    def extra_state_attributes(self) -> dict[str, str | None] | None:
        game = self.game
        if not game or not game.trending:
            return None
        top = game.trending[0]
        return {"mod_name": top.name, "author": top.author, "url": top.url}
