"""BLE client for the Auk Mini 2: Bleak + bleak-retry-connector, request/response session.

Mirrors lib/AukSession.ts and lib/HomeyBleTransport.ts of the Homey app.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import logging
from typing import Any, Protocol

from .protocol import (
    NOTIFY_CHARACTERISTIC,
    WRITE_CHARACTERISTIC,
    GrowthMode,
    LightMode,
    LineFramer,
    Observation,
    Verb,
    encode_command,
    encode_wall_seconds,
    growth_mode_code,
    is_error_line,
    light_mode_code,
    next_occurrence,
    observe,
    read_command,
    read_matches,
    write_command,
    write_matches,
)

_LOGGER = logging.getLogger(__name__)

DEFAULT_TIMEOUT = 5.0
DEFAULT_ATTEMPTS = 2


class AukError(Exception):
    """Base error."""


class AukProtocolError(AukError):
    """The device answered ERR, or never answered."""


class AukConnectionError(AukError):
    """The link is gone."""


class AukLink(Protocol):
    """One open BLE link."""

    async def write(self, data: bytes) -> None:
        """Write bytes to the write characteristic."""

    async def close(self) -> None:
        """Close the link."""


class AukSession:
    """Request/response over one connection.

    Commands are serialised; every line the device sends, asked for or not, is
    reported through on_observation.
    """

    def __init__(
        self,
        link: AukLink,
        on_observation: Callable[[Observation], None],
        *,
        response_timeout: float = DEFAULT_TIMEOUT,
        attempts: int = DEFAULT_ATTEMPTS,
    ) -> None:
        """Create a session on an open link."""
        self._link = link
        self._on_observation = on_observation
        self._timeout = response_timeout
        self._attempts = attempts
        self._framer = LineFramer()
        self._waiter: tuple[Callable[[str], bool], asyncio.Future[str]] | None = None
        self._lock = asyncio.Lock()
        self._closed = False

    @property
    def is_closed(self) -> bool:
        """Return True once the session is closed."""
        return self._closed

    def handle_data(self, data: bytes) -> None:
        """Feed notification bytes."""
        lines, overflowed = self._framer.push(bytes(data))
        if overflowed:
            _LOGGER.debug("Notification buffer overflow, dropped partial data")
        for line in lines:
            self._handle_line(line)

    def _handle_line(self, line: str) -> None:
        _LOGGER.debug("Auk <- %s", line)
        observation = observe(line)
        if observation is not None:
            self._on_observation(observation)
        if self._waiter is None:
            return
        matches, future = self._waiter
        if future.done():
            self._waiter = None
            return
        if is_error_line(line):
            self._waiter = None
            future.set_exception(AukProtocolError(f"Device rejected the command: {line}"))
        elif matches(line):
            self._waiter = None
            future.set_result(line)

    def mark_closed(self) -> None:
        """Fail any command in flight. Further commands fail immediately."""
        self._closed = True
        waiter, self._waiter = self._waiter, None
        if waiter is not None and not waiter[1].done():
            waiter[1].set_exception(AukConnectionError("Disconnected"))

    async def close(self) -> None:
        """Close the session and the link."""
        self.mark_closed()
        await self._link.close()

    async def _request(self, command: str, matches: Callable[[str], bool]) -> str:
        async with self._lock:
            for attempt in range(1, self._attempts + 1):
                try:
                    return await self._send_once(command, matches)
                except AukProtocolError as err:
                    if not str(err).startswith("No answer") or attempt >= self._attempts:
                        raise
                    _LOGGER.debug(
                        "No answer to %s (attempt %s/%s), retrying", command, attempt, self._attempts
                    )
            raise AukProtocolError(f"No answer to {command}")  # pragma: no cover

    async def _send_once(self, command: str, matches: Callable[[str], bool]) -> str:
        if self._closed:
            raise AukConnectionError("Not connected")
        future: asyncio.Future[str] = asyncio.get_running_loop().create_future()
        # Register before writing: the answer can arrive before the write call resolves.
        self._waiter = (matches, future)
        _LOGGER.debug("Auk -> %s", command)
        try:
            await self._link.write(encode_command(command))
        except Exception as err:
            if self._waiter is not None and self._waiter[1] is future:
                self._waiter = None
            if not future.done():
                future.cancel()
            raise AukConnectionError(f"Write failed: {err}") from err
        try:
            return await asyncio.wait_for(future, self._timeout)
        except TimeoutError as err:
            if self._waiter is not None and self._waiter[1] is future:
                self._waiter = None
            raise AukProtocolError(f"No answer to {command}") from err
        finally:
            # Retrieve the exception if the waiter was failed after we stopped waiting.
            if future.done() and not future.cancelled():
                future.exception()

    async def _read(self, verb: str) -> str:
        return await self._request(read_command(verb), lambda line: read_matches(verb, line))

    async def _write(self, verb: str, operand: str) -> None:
        await self._request(
            write_command(verb, operand), lambda line: write_matches(verb, operand, line)
        )

    async def read_light_mode(self) -> str:
        """Read LC_STATE."""
        return await self._read(Verb.LIGHT_STATE)

    async def set_light_mode(self, mode: LightMode) -> None:
        """Write LC_STATE."""
        await self._write(Verb.LIGHT_STATE, light_mode_code(mode))

    async def read_growth_mode(self) -> str:
        """Read MODE."""
        return await self._read(Verb.GROWTH_MODE)

    async def set_growth_mode(self, mode: GrowthMode) -> None:
        """Write MODE."""
        await self._write(Verb.GROWTH_MODE, growth_mode_code(mode))

    async def read_cycle_start(self) -> str:
        """Read LIGHT_CYCLE_ON_TIME."""
        return await self._read(Verb.CYCLE_START)

    async def read_clock(self) -> str:
        """Read TIME."""
        return await self._read(Verb.CLOCK)

    async def read_firmware(self) -> str:
        """Read FW_VERSION."""
        return await self._read(Verb.FIRMWARE)

    async def sync_clock(self, now_wall: int) -> None:
        """Write TIME with the local wall clock."""
        await self._write(Verb.CLOCK, encode_wall_seconds(now_wall))

    async def set_cycle_start(self, start_of_day: int, now_wall: int) -> None:
        """Set the daily light-on time.

        The device anchors the cycle at an absolute timestamp, so the clock is
        synced first and the anchor is the next occurrence of the requested time.
        """
        await self.sync_clock(now_wall)
        await self._write(
            Verb.CYCLE_START, encode_wall_seconds(next_occurrence(start_of_day, now_wall))
        )


class _BleakLink:
    """AukLink over a connected Bleak client."""

    def __init__(self, client: Any, writer: Any) -> None:
        self._client = client
        self._writer = writer
        props = set(getattr(writer, "properties", ()) or ())
        # aukctl writes with response; fall back to write-without-response if that is all the
        # characteristic offers.
        self._response = "write" in props or "write-without-response" not in props

    async def write(self, data: bytes) -> None:
        """Write to the Auk write characteristic."""
        await self._client.write_gatt_char(self._writer, data, response=self._response)

    async def close(self) -> None:
        """Disconnect."""
        try:
            await self._client.disconnect()
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Disconnect failed: %s", err)


def _find_characteristic(client: Any, uuid: str) -> Any:
    for service in client.services:
        for characteristic in service.characteristics:
            if characteristic.uuid.replace("-", "").lower() == uuid.replace("-", "").lower():
                return characteristic
    raise AukConnectionError(f"Characteristic {uuid} not found")


async def async_open_link(
    ble_device: Any,
    name: str,
    on_data: Callable[[bytes], None],
    on_close: Callable[[], None],
) -> AukLink:
    """Connect, subscribe to notifications and return the link."""
    from bleak_retry_connector import BleakClientWithServiceCache, establish_connection

    closed = False

    def _disconnected(_client: Any) -> None:
        nonlocal closed
        if closed:
            return
        closed = True
        on_close()

    client = await establish_connection(
        BleakClientWithServiceCache,
        ble_device,
        name,
        disconnected_callback=_disconnected,
    )
    try:
        writer = _find_characteristic(client, WRITE_CHARACTERISTIC)
        notifier = _find_characteristic(client, NOTIFY_CHARACTERISTIC)

        def _notify(_sender: Any, data: bytearray) -> None:
            on_data(bytes(data))

        await client.start_notify(notifier, _notify)
    except Exception:
        closed = True
        try:
            await client.disconnect()
        except Exception:  # noqa: BLE001
            pass
        raise
    return _BleakLink(client, writer)
