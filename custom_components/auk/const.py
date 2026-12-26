"""Constants for the Auk Mini 2 integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "auk"

CONF_LAST_INTENSITY: Final = "last_intensity"

# Polling and connection timing, matching the Homey app's AukController defaults.
MODE_POLL_INTERVAL: Final = 30  # seconds; light + growth mode
FULL_POLL_INTERVAL: Final = 5 * 60  # seconds; schedule, clock, modes
CLOCK_SYNC_INTERVAL: Final = 60 * 60  # seconds; hourly keeps daylight-saving shifts short
RECONNECT_MIN: Final = 5  # seconds
RECONNECT_MAX: Final = 5 * 60  # seconds
UNAVAILABLE_GRACE: Final = 2 * 60  # seconds
BOUNDARY_REFRESH_DELAY: Final = 30  # seconds after a cycle boundary
