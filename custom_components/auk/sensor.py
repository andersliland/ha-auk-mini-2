"""Sensors for the Auk Mini 2."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import AukConfigEntry, AukCoordinator
from .entity import AukEntity
from .protocol import DAY_SECONDS, format_time_of_day


@dataclass(frozen=True, kw_only=True)
class AukSensorDescription(SensorEntityDescription):
    """Sensor description."""

    value_fn: Callable[[AukCoordinator], str | int | datetime | None]


def _next_light_off(coordinator: AukCoordinator) -> datetime | None:
    """Next time the daily cycle turns the light off, as a real instant."""
    now_wall = coordinator.now_wall()
    window = coordinator.state.window(now_wall)
    if window is None:
        return None
    # Wall seconds are local time relabelled as UTC; the offset to the real instant is
    # the difference between now and now_wall.
    real_now = dt_util.utcnow()
    offset = real_now.timestamp() - now_wall
    return datetime.fromtimestamp(window.next_off + offset, tz=dt_util.UTC).replace(microsecond=0)


def _lights_off_at(coordinator: AukCoordinator) -> str | None:
    """Time of day the daily cycle ends (Homey's "Lights off at")."""
    start = coordinator.state.cycle_start
    if start is None:
        return None
    return format_time_of_day((start + coordinator.state.on_seconds) % DAY_SECONDS)


SENSORS: tuple[AukSensorDescription, ...] = (
    AukSensorDescription(
        key="lights_off_at",
        translation_key="lights_off_at",
        value_fn=_lights_off_at,
    ),
    AukSensorDescription(
        key="next_light_off",
        translation_key="next_light_off",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=_next_light_off,
    ),
    AukSensorDescription(
        key="firmware",
        translation_key="firmware",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda c: c.state.firmware,
    ),
    AukSensorDescription(
        key="clock_drift",
        translation_key="clock_drift",
        entity_category=EntityCategory.DIAGNOSTIC,
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        value_fn=lambda c: c.state.clock_drift,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AukConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up sensors."""
    coordinator = entry.runtime_data
    async_add_entities(AukSensor(coordinator, description) for description in SENSORS)


class AukSensor(AukEntity, SensorEntity):
    """A read-only Auk value."""

    entity_description: AukSensorDescription

    def __init__(self, coordinator: AukCoordinator, description: AukSensorDescription) -> None:
        """Initialise."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> str | int | datetime | None:
        """Sensor value."""
        return self.entity_description.value_fn(self.coordinator)

