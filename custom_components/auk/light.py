"""Light entity for the Auk Mini 2.

On/off follows the Homey app's onoff capability: turning on restores the last
intensity (full or dimmed, default full), turning off writes the off mode.
The device has no continuous brightness, only full and dimmed.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.light import ColorMode, LightEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .ble import AukError
from .coordinator import AukConfigEntry, AukCoordinator
from .entity import AukEntity
from .protocol import LightMode

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AukConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the light."""
    async_add_entities([AukLight(entry.runtime_data)])


class AukLight(AukEntity, LightEntity):
    """The grow light."""

    _attr_translation_key = "light"
    _attr_name = None
    _attr_color_mode = ColorMode.ONOFF
    _attr_supported_color_modes = {ColorMode.ONOFF}

    def __init__(self, coordinator: AukCoordinator) -> None:
        """Initialise."""
        super().__init__(coordinator, "light")

    @property
    def is_on(self) -> bool | None:
        """Whether the light is physically on (manual mode or daily cycle)."""
        return self.coordinator.state.lit(self.coordinator.now_wall())

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the light on at the last used intensity."""
        await self._set(self.coordinator.last_intensity)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the light off."""
        await self._set(LightMode.OFF)

    async def _set(self, mode: LightMode) -> None:
        try:
            await self.coordinator.async_set_light_mode(mode)
        except AukError as err:
            raise HomeAssistantError(f"Could not set the Auk Mini 2 light: {err}") from err
