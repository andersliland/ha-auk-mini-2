"""Auk Mini 2 BLE protocol: pure Python, no Home Assistant dependencies.

Ported from the open-source Homey app by Ole Markus With
(https://github.com/olemarkus/auk.barelysufficient.org, lib/protocol.ts and
lib/AukSession.ts), which credits xraysight/aukctl (MIT) for the original
reverse engineering.

The device exposes one write and one notify characteristic. Traffic is
newline-terminated ASCII: "<VERB> READ", "<VERB> WRITE <operand>", and the
device answers with "<VERB> <operand>" (writes are echoed back). Operands are
space-separated uppercase hex bytes. Rejected commands answer "ERR xx".

Timestamps are 4-byte big-endian epoch seconds of the local wall clock
relabelled as UTC: the device has no notion of time zones. Such a value is
called a "wall second" here.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, tzinfo
from enum import StrEnum

LOCAL_NAME = "Auk Mini 2"
WRITE_CHARACTERISTIC = "3a916589-a0b1-4d38-4d38-8f8ecc94ff01"
NOTIFY_CHARACTERISTIC = "3a916589-a0b1-4d38-4d38-8f8ecc94ff02"

# The daily cycle is 16 hours on, 8 off; Fruit & veggies runs 20 on, 4 off
# (observed on a device, per the Homey app).
CYCLE_ON_SECONDS = 16 * 3600
FRUIT_CYCLE_ON_SECONDS = 20 * 3600
DAY_SECONDS = 24 * 3600

FRAME_CAP_BYTES = 4096


class LightMode(StrEnum):
    """Light mode. AUTO means no manual override: the light follows its daily cycle."""

    AUTO = "auto"
    FULL = "full"
    DIM = "dim"
    OFF = "off"


class GrowthMode(StrEnum):
    """Growth mode."""

    HERBS = "herbs"
    FRUIT = "fruit"
    SLOW = "slow"


LIGHT_MODE_CODES: dict[LightMode, str] = {
    LightMode.AUTO: "00",
    LightMode.FULL: "01",
    LightMode.DIM: "02",
    LightMode.OFF: "03",
}

GROWTH_MODE_CODES: dict[GrowthMode, str] = {
    GrowthMode.HERBS: "00",
    GrowthMode.FRUIT: "01",
    GrowthMode.SLOW: "02",
}


class Verb:
    """Command verbs."""

    LIGHT_STATE = "LC_STATE"
    CYCLE_START = "LIGHT_CYCLE_ON_TIME"
    GROWTH_MODE = "MODE"
    CLOCK = "TIME"
    FIRMWARE = "FW_VERSION"


def cycle_on_seconds(growth_mode: GrowthMode | None) -> int:
    """Light-on seconds per day for a growth mode. Unknown (older firmware) runs the standard cycle."""
    return FRUIT_CYCLE_ON_SECONDS if growth_mode is GrowthMode.FRUIT else CYCLE_ON_SECONDS


def light_mode_code(mode: LightMode) -> str:
    """Return the hex operand for a light mode."""
    return LIGHT_MODE_CODES[LightMode(mode)]


def growth_mode_code(mode: GrowthMode) -> str:
    """Return the hex operand for a growth mode."""
    return GROWTH_MODE_CODES[GrowthMode(mode)]


def _decode_from[T: StrEnum](codes: dict[T, str], operand: str) -> T | None:
    for key, code in codes.items():
        if code == operand:
            return key
    return None


def decode_light_mode(operand: str) -> LightMode | None:
    """Decode a light mode operand; unknown codes give None."""
    return _decode_from(LIGHT_MODE_CODES, operand)


def decode_growth_mode(operand: str) -> GrowthMode | None:
    """Decode a growth mode operand; unknown codes give None."""
    return _decode_from(GROWTH_MODE_CODES, operand)


@dataclass(frozen=True)
class ParsedLine:
    """A device line split into verb and operand."""

    verb: str
    operand: str


def parse_line(line: str) -> ParsedLine | None:
    """Split a line into verb and operand. Empty lines give None."""
    trimmed = line.strip()
    if not trimmed:
        return None
    verb, _, operand = trimmed.partition(" ")
    return ParsedLine(verb, operand.strip())


def is_error_line(line: str) -> bool:
    """Return True for "ERR xx" rejections."""
    return line.startswith("ERR")


_HEX = frozenset("0123456789abcdefABCDEF")


def _is_hex_byte(part: str) -> bool:
    return len(part) == 2 and all(c in _HEX for c in part)


class LineFramer:
    """Reassembles notification fragments into lines."""

    def __init__(self) -> None:
        """Create an empty framer."""
        self._buffer = ""

    def push(self, data: bytes) -> tuple[list[str], bool]:
        """Add bytes; return complete non-empty lines and whether the buffer overflowed.

        The buffer is dropped if it grows past the cap without a newline.
        """
        self._buffer += data.decode("latin-1")
        if len(self._buffer) > FRAME_CAP_BYTES:
            self._buffer = ""
            return [], True
        parts = self._buffer.split("\n")
        self._buffer = parts.pop()
        return [line for line in (part.strip() for part in parts) if line], False

    def reset(self) -> None:
        """Drop any partial line."""
        self._buffer = ""


def encode_wall_seconds(wall_seconds: float) -> str:
    """Encode wall seconds as four space-separated uppercase hex bytes."""
    value = int(wall_seconds // 1)
    if not 0 <= value <= 0xFFFFFFFF:
        raise ValueError(f"Wall seconds out of range: {wall_seconds}")
    return " ".join(f"{byte:02X}" for byte in value.to_bytes(4, "big"))


def decode_wall_seconds(operand: str) -> int | None:
    """Decode the first four bytes. Clock reads answer twelve bytes; only the first four carry time."""
    parts = operand.split()[:4]
    if len(parts) != 4 or not all(_is_hex_byte(part) for part in parts):
        return None
    return int.from_bytes(bytes(int(part, 16) for part in parts), "big")


def decode_firmware(operand: str) -> str | None:
    """Format firmware bytes as a dotted version ("01 00 0A" -> "1.0.10")."""
    parts = operand.split()
    if not parts or not all(_is_hex_byte(part) for part in parts):
        return None
    return ".".join(str(int(part, 16)) for part in parts)


def wall_seconds_at(instant: datetime, tz: tzinfo) -> int:
    """Local wall-clock time in tz, as epoch seconds relabelled as UTC."""
    if instant.tzinfo is None:
        raise ValueError("instant must be timezone-aware")
    local = instant.astimezone(tz).replace(tzinfo=None)
    return int((local - datetime(1970, 1, 1)).total_seconds())


def second_of_day(wall_seconds: float) -> int:
    """Seconds after local midnight."""
    return int(wall_seconds // 1) % DAY_SECONDS


def format_time_of_day(seconds: float) -> str:
    """Format seconds after midnight as HH:mm."""
    sod = second_of_day(seconds)
    return f"{sod // 3600:02d}:{(sod % 3600) // 60:02d}"


def parse_time_of_day(value: str) -> int | None:
    """Parse HH:mm into seconds after midnight."""
    hours, sep, minutes = value.strip().partition(":")
    if (
        not sep
        or not hours.isascii()
        or not hours.isdigit()
        or len(hours) > 2
        or len(minutes) != 2
        or not minutes.isascii()
        or not minutes.isdigit()
    ):
        return None
    h, m = int(hours), int(minutes)
    if h > 23 or m > 59:
        return None
    return h * 3600 + m * 60


def next_occurrence(start_of_day: int, now_wall: int) -> int:
    """The next wall second at start_of_day, strictly after now_wall."""
    midnight = now_wall - second_of_day(now_wall)
    today = midnight + start_of_day
    return today if today > now_wall else today + DAY_SECONDS


@dataclass(frozen=True)
class CycleWindow:
    """Where "now" sits in the daily cycle."""

    lit: bool
    next_on: int
    next_off: int


def cycle_window(
    start_of_day: int, now_wall: int, on_seconds: int = CYCLE_ON_SECONDS
) -> CycleWindow:
    """Compute whether the daily cycle has the light on, and the next transitions."""
    next_on = next_occurrence(start_of_day, now_wall)
    last_on = next_on - DAY_SECONDS
    last_off = last_on + on_seconds
    lit = last_on <= now_wall < last_off
    return CycleWindow(lit, next_on, last_off if lit else next_on + on_seconds)


def is_lit(
    mode: LightMode,
    start_of_day: int | None,
    now_wall: int,
    on_seconds: int = CYCLE_ON_SECONDS,
) -> bool | None:
    """Whether the light is physically on, given its mode and the daily cycle."""
    if mode in (LightMode.FULL, LightMode.DIM):
        return True
    if mode is LightMode.OFF:
        return False
    if start_of_day is None:
        return None
    return cycle_window(start_of_day, now_wall, on_seconds).lit


# --- Commands -----------------------------------------------------------------


def read_command(verb: str) -> str:
    """Build "<VERB> READ"."""
    return f"{verb} READ"


def write_command(verb: str, operand: str) -> str:
    """Build "<VERB> WRITE <operand>"."""
    return f"{verb} WRITE {operand}"


def encode_command(command: str) -> bytes:
    """Encode a command line for the write characteristic (newline-terminated latin-1)."""
    return f"{command}\n".encode("latin-1")


def read_matches(verb: str, line: str) -> bool:
    """A read is answered by a line starting with "<VERB> "."""
    return line.startswith(f"{verb} ")


def write_matches(verb: str, operand: str, line: str) -> bool:
    """A write is confirmed by its echo "<VERB> <operand>"."""
    return line == f"{verb} {operand}"


# --- Observations and state ---------------------------------------------------


@dataclass(frozen=True)
class Observation:
    """Something the device reported."""

    kind: str  # light | growth | cycle_start | clock | firmware
    value: LightMode | GrowthMode | int | str


def observe(line: str) -> Observation | None:
    """Interpret a device line, asked for or not."""
    parsed = parse_line(line)
    if parsed is None or not parsed.operand:
        return None
    verb, operand = parsed.verb, parsed.operand
    if verb == Verb.LIGHT_STATE:
        mode = decode_light_mode(operand)
        return Observation("light", mode) if mode else None
    if verb == Verb.GROWTH_MODE:
        growth = decode_growth_mode(operand)
        return Observation("growth", growth) if growth else None
    if verb == Verb.CYCLE_START:
        seconds = decode_wall_seconds(operand)
        return None if seconds is None else Observation("cycle_start", second_of_day(seconds))
    if verb == Verb.CLOCK:
        seconds = decode_wall_seconds(operand)
        return None if seconds is None else Observation("clock", seconds)
    if verb == Verb.FIRMWARE:
        version = decode_firmware(operand)
        return Observation("firmware", version) if version else None
    return None


@dataclass(frozen=True)
class AukState:
    """Last known device state."""

    light_mode: LightMode | None = None
    growth_mode: GrowthMode | None = None
    # Daily light-on time, seconds after local midnight.
    cycle_start: int | None = None
    firmware: str | None = None
    # Device clock minus local wall clock, in seconds.
    clock_drift: int | None = None

    def apply(self, observation: Observation, now_wall: int) -> AukState:
        """Return the state after applying an observation."""
        if observation.kind == "light":
            return replace(self, light_mode=LightMode(observation.value))
        if observation.kind == "growth":
            return replace(self, growth_mode=GrowthMode(observation.value))
        if observation.kind == "cycle_start":
            return replace(self, cycle_start=int(observation.value))
        if observation.kind == "firmware":
            return replace(self, firmware=str(observation.value))
        if observation.kind == "clock":
            return replace(self, clock_drift=int(observation.value) - now_wall)
        return self

    @property
    def on_seconds(self) -> int:
        """Light-on duration of the daily cycle for the current growth mode."""
        return cycle_on_seconds(self.growth_mode)

    def lit(self, now_wall: int) -> bool | None:
        """Whether the light is physically on now."""
        if self.light_mode is None:
            return None
        return is_lit(self.light_mode, self.cycle_start, now_wall, self.on_seconds)

    def window(self, now_wall: int) -> CycleWindow | None:
        """The daily cycle window, if the light-on time is known."""
        if self.cycle_start is None:
            return None
        return cycle_window(self.cycle_start, now_wall, self.on_seconds)
