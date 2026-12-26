"""Simulated Auk Mini 2 speaking the line protocol (ported from the Homey app's test/fakeAuk.ts)."""

from __future__ import annotations

import asyncio

from custom_components.auk.protocol import decode_wall_seconds, encode_wall_seconds


class FakeLink:
    """A link to a simulated device. Answers are split in two notifications to exercise reassembly."""

    def __init__(self, device: "FakeAuk") -> None:
        self.device = device
        self.closed = False

    async def write(self, data: bytes) -> None:
        if self.closed or self.device.link is not self:
            raise RuntimeError("Not connected")
        self.device.handle(data.decode("latin-1").strip())

    async def close(self) -> None:
        self.closed = True
        if self.device.link is self:
            self.device.link = None


class FakeAuk:
    light_code = "00"
    firmware = "01 00 00"

    def __init__(self) -> None:
        self.mode_code: str | None = "00"
        self.cycle_start_wall = 1794639600  # 2026-11-14T07:00:00 wall
        self.clock_wall = 1794657600  # 2026-11-14T12:00:00 wall
        self.fragment = True
        self.silent = False
        self.ignore_cycle_writes = False
        self.received: list[str] = []
        self.link: FakeLink | None = None
        self.on_data = None

    def connect(self, on_data) -> FakeLink:
        if self.link is not None:
            raise RuntimeError("Device already has a client")
        self.link = FakeLink(self)
        self.on_data = on_data
        return self.link

    def drop(self) -> None:
        if self.link is not None:
            self.link.closed = True
            self.link = None

    def announce(self, line: str) -> None:
        self.send(line)

    def send(self, line: str) -> None:
        if self.link is None or self.on_data is None:
            return
        data = f"{line}\n".encode("latin-1")
        loop = asyncio.get_running_loop()
        if not self.fragment:
            loop.call_soon(self.on_data, data)
            return
        cut = -(-len(data) // 2)
        loop.call_soon(self.on_data, data[:cut])
        loop.call_soon(self.on_data, data[cut:])

    def handle(self, command: str) -> None:
        self.received.append(command)
        if self.silent:
            return
        parts = command.split(" ")
        verb, action, operand = parts[0], parts[1], " ".join(parts[2:])
        reply = self._write(verb, operand) if action == "WRITE" else self._read(verb)
        self.send(reply)

    def _read(self, verb: str) -> str:
        if verb == "LC_STATE":
            return f"LC_STATE {self.light_code}"
        if verb == "MODE":
            return "ERR 04" if self.mode_code is None else f"MODE {self.mode_code}"
        if verb == "LIGHT_CYCLE_ON_TIME":
            return f"LIGHT_CYCLE_ON_TIME {encode_wall_seconds(self.cycle_start_wall)}"
        if verb == "TIME":
            return f"TIME {encode_wall_seconds(self.clock_wall)} 00 00 00 00 00 00 00 00"
        if verb == "FW_VERSION":
            return f"FW_VERSION {self.firmware}"
        return "ERR 04"

    def _write(self, verb: str, operand: str) -> str:
        if verb == "LC_STATE":
            self.light_code = operand
        elif verb == "MODE":
            if self.mode_code is None:
                return "ERR 04"
            self.mode_code = operand
        elif verb == "LIGHT_CYCLE_ON_TIME":
            if not self.ignore_cycle_writes:
                self.cycle_start_wall = decode_wall_seconds(operand) or 0
        elif verb == "TIME":
            self.clock_wall = decode_wall_seconds(operand) or 0
        else:
            return "ERR 04"
        return f"{verb} {operand}"
