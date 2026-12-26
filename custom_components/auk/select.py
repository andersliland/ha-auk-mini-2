"""Select entities for the Auk Mini 2 light mode and growth mode."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .ble import AukError
from .coordinator import AukConfigEntry, AukCoordinator
from .entity import AukEntity
from .protocol import GrowthMode, LightMode

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AukConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the selects."""
    coordinator = entry.runtime_data
    async_add_entities([AukLightModeSelect(coordinator), AukGrowthModeSelect(coordinator)])


class AukLightModeSelect(AukEntity, SelectEntity):
    """Schedule / On / Dimmed / Off."""

    _attr_translation_key = "light_mode"
    _attr_options = [mode.value for mode in LightMode]

    def __init__(self, coordinator: AukCoordinator) -> None:
        """Initialise."""
        super().__init__(coordinator, "light_mode")

    @property
    def current_option(self) -> str | None:
        """Current light mode."""
        mode = self.coordinator.state.light_mode
        return mode.value if mode is not None else None

    async def async_select_option(self, option: str) -> None:
        """Set the light mode."""
        try:
            await self.coordinator.async_set_light_mode(LightMode(option))
        except AukError as err:
            raise HomeAssistantError(f"Could not set the Auk Mini 2 light mode: {err}") from err


class AukGrowthModeSelect(AukEntity, SelectEntity):
    """Herbs & salads / Fruits & veggies / Slow."""

    _attr_translation_key = "growth_mode"
    _attr_options = [mode.value for mode in GrowthMode]

    def __init__(self, coordinator: AukCoordinator) -> None:
        """Initialise."""
        super().__init__(coordinator, "growth_mode")

    @property
    def available(self) -> bool:
        """Unavailable on older firmware that has no growth mode."""
        return super().available and self.coordinator.state.growth_mode is not None

    @property
    def current_option(self) -> str | None:
        """Current growth mode."""
        mode = self.coordinator.state.growth_mode
        return mode.value if mode is not None else None

    async def async_select_option(self, option: str) -> None:
        """Set the growth mode."""
        try:
            await self.coordinator.async_set_growth_mode(GrowthMode(option))
        except AukError as err:
            raise HomeAssistantError(f"Could not set the Auk Mini 2 growth mode: {err}") from err
