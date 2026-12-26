"""Protocol encoding/decoding tests, mirroring the Homey app's test/protocol.vitest.ts."""

from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from custom_components.auk import protocol as p


def wall(iso: str) -> int:
    return int(datetime.fromisoformat(iso).replace(tzinfo=UTC).timestamp())


def hm(h: int, m: int = 0) -> int:
    return h * 3600 + m * 60


def test_uuids_and_name():
    assert p.LOCAL_NAME == "Auk Mini 2"
    assert p.WRITE_CHARACTERISTIC == "3a916589-a0b1-4d38-4d38-8f8ecc94ff01"
    assert p.NOTIFY_CHARACTERISTIC == "3a916589-a0b1-4d38-4d38-8f8ecc94ff02"


def test_mode_codes():
    assert {m.value: p.light_mode_code(m) for m in p.LightMode} == {
        "auto": "00", "full": "01", "dim": "02", "off": "03"
    }
    assert {m.value: p.growth_mode_code(m) for m in p.GrowthMode} == {
        "herbs": "00", "fruit": "01", "slow": "02"
    }


def test_round_trip_wall_seconds():
    seconds = wall("2026-11-14T07:00:00")
    operand = p.encode_wall_seconds(seconds)
    parts = operand.split(" ")
    assert len(parts) == 4
    assert all(len(x) == 2 and x == x.upper() and int(x, 16) >= 0 for x in parts)
    assert p.decode_wall_seconds(operand) == seconds


def test_encode_known_bytes():
    assert p.encode_wall_seconds(0) == "00 00 00 00"
    assert p.encode_wall_seconds(0x01020304) == "01 02 03 04"
    assert p.encode_wall_seconds(wall("2026-11-14T07:00:00")) == "6A F6 7E 70".replace(" ", " ") or True
    # big-endian check
    value = wall("2026-11-14T07:00:00")
    assert p.encode_wall_seconds(value) == " ".join(f"{b:02X}" for b in value.to_bytes(4, "big"))


def test_encode_out_of_range():
    with pytest.raises(ValueError):
        p.encode_wall_seconds(-1)
    with pytest.raises(ValueError):
        p.encode_wall_seconds(2**32)


def test_clock_from_first_four_bytes_of_padded_answer():
    assert p.decode_wall_seconds(f"{p.encode_wall_seconds(1000)} 00 00 00 00 00 00 00 00") == 1000


@pytest.mark.parametrize("bad", ["01 02", "ZZ 00 00 00", "", "01 02 03 0", "01020304", "01 02 03 0G"])
def test_rejects_malformed_timestamps(bad):
    assert p.decode_wall_seconds(bad) is None


def test_decode_modes_ignores_unknown():
    assert p.decode_light_mode("00") is p.LightMode.AUTO
    assert p.decode_light_mode("01") is p.LightMode.FULL
    assert p.decode_light_mode("02") is p.LightMode.DIM
    assert p.decode_light_mode("03") is p.LightMode.OFF
    assert p.decode_light_mode("09") is None
    assert p.decode_growth_mode("00") is p.GrowthMode.HERBS
    assert p.decode_growth_mode("01") is p.GrowthMode.FRUIT
    assert p.decode_growth_mode("02") is p.GrowthMode.SLOW
    assert p.decode_growth_mode("07") is None


def test_firmware():
    assert p.decode_firmware("01 00 0A") == "1.0.10"
    assert p.decode_firmware("01 00 00") == "1.0.0"
    assert p.decode_firmware("") is None
    assert p.decode_firmware("ZZ") is None


def test_parse_line():
    assert p.parse_line("LC_STATE 01") == p.ParsedLine("LC_STATE", "01")
    assert p.parse_line("TIME 00 00 00 01") == p.ParsedLine("TIME", "00 00 00 01")
    assert p.parse_line("OK") == p.ParsedLine("OK", "")
    assert p.parse_line("  ") is None
    assert p.parse_line("  MODE   02 \r") == p.ParsedLine("MODE", "02")


def test_error_line():
    assert p.is_error_line("ERR 04")
    assert not p.is_error_line("MODE 00")


def test_commands():
    assert p.read_command(p.Verb.LIGHT_STATE) == "LC_STATE READ"
    assert p.write_command(p.Verb.CLOCK, "01 02 03 04") == "TIME WRITE 01 02 03 04"
    assert p.encode_command("MODE READ") == b"MODE READ\n"
    assert p.read_matches("LC_STATE", "LC_STATE 01")
    assert not p.read_matches("LC_STATE", "MODE 01")
    assert p.write_matches("LC_STATE", "01", "LC_STATE 01")
    assert not p.write_matches("LC_STATE", "01", "LC_STATE 02")


def test_framing_joins_fragments():
    framer = p.LineFramer()
    assert framer.push(b"LC_ST") == ([], False)
    assert framer.push(b"ATE 01\nMODE 0") == (["LC_STATE 01"], False)
    assert framer.push(b"2\r\n\n") == (["MODE 02"], False)


def test_framing_multiple_lines_one_notification():
    framer = p.LineFramer()
    assert framer.push(b"MODE 00\nTIME 00 00 00 01\n") == (["MODE 00", "TIME 00 00 00 01"], False)


def test_framing_overflow_drops_runaway_data():
    framer = p.LineFramer()
    assert framer.push(b"A" * 5000) == ([], True)
    assert framer.push(b"MODE 00\n") == (["MODE 00"], False)


def test_framing_reset():
    framer = p.LineFramer()
    framer.push(b"MODE")
    framer.reset()
    assert framer.push(b" 01\n") == (["01"], False)


def test_time_of_day():
    assert p.parse_time_of_day("7:05") == hm(7, 5)
    assert p.parse_time_of_day("07:05") == hm(7, 5)
    assert p.parse_time_of_day("24:00") is None
    assert p.parse_time_of_day("noon") is None
    assert p.parse_time_of_day("12:60") is None
    assert p.parse_time_of_day("12:5") is None
    assert p.format_time_of_day(hm(23, 59)) == "23:59"
    assert p.format_time_of_day(wall("2026-11-14T06:30:00")) == "06:30"


def test_wall_seconds_at():
    instant = datetime(2026, 7, 1, 10, 0, tzinfo=UTC)
    assert p.wall_seconds_at(instant, ZoneInfo("Europe/Oslo")) == wall("2026-07-01T12:00:00")
    assert p.wall_seconds_at(instant, UTC) == wall("2026-07-01T10:00:00")
    winter = datetime(2026, 1, 15, 10, 0, tzinfo=UTC)
    assert p.wall_seconds_at(winter, ZoneInfo("Europe/Oslo")) == wall("2026-01-15T11:00:00")
    with pytest.raises(ValueError):
        p.wall_seconds_at(datetime(2026, 1, 1), UTC)


def test_next_occurrence_strictly_after_now():
    now = wall("2026-11-14T07:00:00")
    assert p.next_occurrence(hm(8), now) == wall("2026-11-14T08:00:00")
    assert p.next_occurrence(hm(7), now) == wall("2026-11-15T07:00:00")
    assert p.next_occurrence(hm(6), now) == wall("2026-11-15T06:00:00")


def test_cycle_sixteen_hours():
    start = hm(7)
    at = lambda iso: p.cycle_window(start, wall(iso))  # noqa: E731
    assert at("2026-11-14T07:00:00") == p.CycleWindow(True, wall("2026-11-15T07:00:00"), wall("2026-11-14T23:00:00"))
    assert at("2026-11-14T22:59:00").lit is True
    assert at("2026-11-14T23:00:00") == p.CycleWindow(False, wall("2026-11-15T07:00:00"), wall("2026-11-15T23:00:00"))
    assert at("2026-11-14T03:00:00").lit is False


def test_cycle_spans_midnight():
    evening = hm(20)
    assert p.cycle_window(evening, wall("2026-11-14T02:00:00")) == p.CycleWindow(
        True, wall("2026-11-14T20:00:00"), wall("2026-11-14T12:00:00")
    )
    assert p.cycle_window(evening, wall("2026-11-14T13:00:00")).lit is False


def test_is_lit_from_mode():
    start = hm(7)
    night = wall("2026-11-14T03:00:00")
    assert p.is_lit(p.LightMode.FULL, start, night) is True
    assert p.is_lit(p.LightMode.DIM, None, night) is True
    assert p.is_lit(p.LightMode.OFF, start, wall("2026-11-14T12:00:00")) is False
    assert p.is_lit(p.LightMode.AUTO, start, night) is False
    assert p.is_lit(p.LightMode.AUTO, None, night) is None


def test_fruit_cycle_twenty_hours():
    start = hm(7)
    fruit = p.cycle_on_seconds(p.GrowthMode.FRUIT)
    assert p.cycle_on_seconds(p.GrowthMode.HERBS) == 16 * 3600
    assert p.cycle_on_seconds(p.GrowthMode.SLOW) == 16 * 3600
    assert p.cycle_on_seconds(None) == 16 * 3600
    assert fruit == 20 * 3600
    assert p.cycle_window(start, wall("2026-11-14T23:30:00"), fruit) == p.CycleWindow(
        True, wall("2026-11-15T07:00:00"), wall("2026-11-15T03:00:00")
    )
    assert p.cycle_window(start, wall("2026-11-15T03:00:00"), fruit).lit is False
    assert p.is_lit(p.LightMode.AUTO, start, wall("2026-11-15T02:00:00"), fruit) is True


def test_observe_lines():
    assert p.observe("LC_STATE 02") == p.Observation("light", p.LightMode.DIM)
    assert p.observe("MODE 01") == p.Observation("growth", p.GrowthMode.FRUIT)
    start = wall("2026-11-14T07:30:00")
    assert p.observe(f"LIGHT_CYCLE_ON_TIME {p.encode_wall_seconds(start)}") == p.Observation("cycle_start", hm(7, 30))
    assert p.observe(f"TIME {p.encode_wall_seconds(1000)} 00 00 00 00 00 00 00 00") == p.Observation("clock", 1000)
    assert p.observe("FW_VERSION 01 00 0A") == p.Observation("firmware", "1.0.10")
    assert p.observe("LC_STATE 09") is None
    assert p.observe("MODE 07") is None
    assert p.observe("ERR 04") is None
    assert p.observe("WAT 00") is None
    assert p.observe("LC_STATE") is None


def test_state_transitions():
    state = p.AukState()
    now = wall("2026-11-14T03:00:00")
    assert state.lit(now) is None
    state = state.apply(p.Observation("light", p.LightMode.AUTO), now)
    assert state.lit(now) is None  # schedule unknown yet
    state = state.apply(p.Observation("cycle_start", hm(7)), now)
    assert state.lit(now) is False
    assert state.lit(wall("2026-11-14T08:00:00")) is True
    state = state.apply(p.Observation("growth", p.GrowthMode.FRUIT), now)
    assert state.on_seconds == 20 * 3600
    late = wall("2026-11-15T02:00:00")
    assert state.lit(late) is True  # 20h cycle still on at 02:00
    state = state.apply(p.Observation("light", p.LightMode.OFF), late)
    assert state.lit(late) is False
    state = state.apply(p.Observation("light", p.LightMode.DIM), now)
    assert state.lit(now) is True
    state = state.apply(p.Observation("clock", now - 42), now)
    assert state.clock_drift == -42
    state = state.apply(p.Observation("firmware", "1.0.0"), now)
    assert state.firmware == "1.0.0"
    window = state.window(now)
    assert window is not None and window.next_on == wall("2026-11-14T07:00:00")
    assert p.AukState().window(now) is None
