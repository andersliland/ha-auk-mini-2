"""Time entity for the Auk Mini 2 daily lights-on time."""

from __future__ import annotations

from datetime import time

from homeassistant.components.time import TimeEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .ble import AukError
from .coordinator import AukConfigEntry, AukCoordinator
from .entity import AukEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AukConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the time entity."""
    async_add_entities([AukLightOnTime(entry.runtime_data)])


class AukLightOnTime(AukEntity, TimeEntity):
    """Daily lights-on time (local time)."""

    _attr_translation_key = "light_on_time"

    def __init__(self, coordinator: AukCoordinator) -> None:
        """Initialise."""
        super().__init__(coordinator, "light_on_time")

    @property
    def native_value(self) -> time | None:
        """Lights-on time."""
        start = self.coordinator.state.cycle_start
        if start is None:
            return None
        return time(start // 3600, (start % 3600) // 60)

    async def async_set_value(self, value: time) -> None:
        """Set the lights-on time. Seconds are dropped; the device schedule is minute based in the app."""
        try:
            await self.coordinator.async_set_cycle_start(value.hour * 3600 + value.minute * 60)
        except AukError as err:
            raise HomeAssistantError(f"Could not set the Auk Mini 2 lights-on time: {err}") from err
