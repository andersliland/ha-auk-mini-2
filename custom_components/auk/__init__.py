"""The Auk Mini 2 integration."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .const import DOMAIN
from .coordinator import AukConfigEntry, AukCoordinator

PLATFORMS: list[Platform] = [
    Platform.LIGHT,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.TIME,
]


async def async_setup_entry(hass: HomeAssistant, entry: AukConfigEntry) -> bool:
    """Set up an Auk Mini 2 from a config entry."""
    address: str = entry.unique_id or entry.data["address"]
    coordinator = AukCoordinator(hass, entry, address)
    try:
        await coordinator.async_start()
    except Exception as err:
        await coordinator.async_stop()
        raise ConfigEntryNotReady(str(err)) from err
    entry.runtime_data = coordinator
    entry.async_on_unload(coordinator.async_stop)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: AukConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
