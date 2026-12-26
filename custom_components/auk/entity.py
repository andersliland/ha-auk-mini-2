"""Base entity for the Auk Mini 2."""

from __future__ import annotations

from homeassistant.core import callback
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import AukCoordinator
from .protocol import LOCAL_NAME


class AukEntity(CoordinatorEntity[AukCoordinator]):
    """An entity belonging to one Auk Mini 2."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: AukCoordinator, key: str) -> None:
        """Initialise."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.address}_{key}"
        self._attr_device_info = DeviceInfo(
            connections={(CONNECTION_BLUETOOTH, coordinator.address)},
            identifiers={(DOMAIN, coordinator.address)},
            name=LOCAL_NAME,
            manufacturer="Auk",
            model="Mini 2",
            sw_version=coordinator.state.firmware,
        )

    @callback
    def _handle_coordinator_update(self) -> None:
        if self.coordinator.state.firmware:
            self._attr_device_info["sw_version"] = self.coordinator.state.firmware
        super()._handle_coordinator_update()

    @property
    def available(self) -> bool:
        """Available while connected or within the reconnect grace period."""
        return super().available and self.coordinator.device_available
