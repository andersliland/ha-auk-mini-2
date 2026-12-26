"""Session request/response tests against the simulated device."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import pytest

from custom_components.auk.ble import AukConnectionError, AukProtocolError, AukSession
from custom_components.auk.protocol import GrowthMode, LightMode, Observation, encode_wall_seconds

from fake_auk import FakeAuk


def wall(iso: str) -> int:
    return int(datetime.fromisoformat(iso).replace(tzinfo=UTC).timestamp())


async def make_session(device: FakeAuk, **kwargs) -> tuple[AukSession, list[Observation]]:
    seen: list[Observation] = []
    holder: dict[str, AukSession] = {}
    link = device.connect(lambda data: holder["s"].handle_data(data))
    session = AukSession(link, seen.append, **kwargs)
    holder["s"] = session
    return session, seen


async def settle() -> None:
    for _ in range(5):
        await asyncio.sleep(0)


@pytest.mark.asyncio
async def test_reads_report_observations():
    device = FakeAuk()
    device.light_code = "02"
    device.mode_code = "01"
    session, seen = await make_session(device)
    await session.read_light_mode()
    await session.read_growth_mode()
    await session.read_cycle_start()
    await session.read_clock()
    await session.read_firmware()
    assert device.received == [
        "LC_STATE READ", "MODE READ", "LIGHT_CYCLE_ON_TIME READ", "TIME READ", "FW_VERSION READ"
    ]
    assert seen == [
        Observation("light", LightMode.DIM),
        Observation("growth", GrowthMode.FRUIT),
        Observation("cycle_start", 7 * 3600),
        Observation("clock", device.clock_wall),
        Observation("firmware", "1.0.0"),
    ]


@pytest.mark.asyncio
async def test_writes_are_confirmed_by_echo():
    device = FakeAuk()
    session, seen = await make_session(device)
    await session.set_light_mode(LightMode.OFF)
    await session.set_growth_mode(GrowthMode.SLOW)
    assert device.received == ["LC_STATE WRITE 03", "MODE WRITE 02"]
    assert device.light_code == "03" and device.mode_code == "02"
    assert Observation("light", LightMode.OFF) in seen


@pytest.mark.asyncio
async def test_unfragmented_answers():
    device = FakeAuk()
    device.fragment = False
    session, seen = await make_session(device)
    await session.read_light_mode()
    assert seen == [Observation("light", LightMode.AUTO)]


@pytest.mark.asyncio
async def test_rejected_command_raises():
    device = FakeAuk()
    device.mode_code = None  # older firmware answers ERR 04
    session, _ = await make_session(device)
    with pytest.raises(AukProtocolError, match="ERR 04"):
        await session.read_growth_mode()
    # session still usable afterwards
    await session.read_light_mode()


@pytest.mark.asyncio
async def test_timeout_retries_once_then_fails():
    device = FakeAuk()
    device.silent = True
    session, _ = await make_session(device, response_timeout=0.05, attempts=2)
    with pytest.raises(AukProtocolError, match="No answer to LC_STATE READ"):
        await session.read_light_mode()
    assert device.received == ["LC_STATE READ", "LC_STATE READ"]


@pytest.mark.asyncio
async def test_disconnect_fails_in_flight_command():
    device = FakeAuk()
    device.silent = True
    session, _ = await make_session(device, response_timeout=2)
    task = asyncio.create_task(session.read_light_mode())
    await settle()
    session.mark_closed()
    with pytest.raises(AukConnectionError):
        await task
    with pytest.raises(AukConnectionError):
        await session.read_clock()


@pytest.mark.asyncio
async def test_unsolicited_announcement_is_observed():
    device = FakeAuk()
    session, seen = await make_session(device)
    await session.read_light_mode()
    device.announce("LC_STATE 03")
    await settle()
    assert seen[-1] == Observation("light", LightMode.OFF)


@pytest.mark.asyncio
async def test_set_cycle_start_syncs_clock_then_writes_next_occurrence():
    device = FakeAuk()
    session, _ = await make_session(device)
    now = wall("2026-11-14T12:00:00")
    await session.set_cycle_start(6 * 3600, now)  # 06:00 already passed today -> tomorrow
    assert device.received == [
        f"TIME WRITE {encode_wall_seconds(now)}",
        f"LIGHT_CYCLE_ON_TIME WRITE {encode_wall_seconds(wall('2026-11-15T06:00:00'))}",
    ]
    device.received.clear()
    await session.set_cycle_start(18 * 3600, now)  # later today
    assert device.received[1] == f"LIGHT_CYCLE_ON_TIME WRITE {encode_wall_seconds(wall('2026-11-14T18:00:00'))}"
    await session.read_cycle_start()
    assert device.cycle_start_wall == wall("2026-11-14T18:00:00")


@pytest.mark.asyncio
async def test_commands_are_serialised():
    device = FakeAuk()
    session, seen = await make_session(device)
    await asyncio.gather(
        session.read_light_mode(), session.read_growth_mode(), session.set_light_mode(LightMode.FULL)
    )
    assert device.received == ["LC_STATE READ", "MODE READ", "LC_STATE WRITE 01"]
    assert seen[-1] == Observation("light", LightMode.FULL)


@pytest.mark.asyncio
async def test_answer_before_write_returns():
    """The device may answer before the write call resolves."""
    device = FakeAuk()
    device.fragment = False
    seen: list[Observation] = []
    holder: dict[str, AukSession] = {}

    class EagerLink:
        async def write(self, data: bytes) -> None:
            device.handle(data.decode().strip())
            await asyncio.sleep(0.01)

        async def close(self) -> None:
            pass

    device.link = object()  # mark connected for send()
    device.on_data = lambda data: holder["s"].handle_data(data)
    session = AukSession(EagerLink(), seen.append)
    holder["s"] = session
    await session.read_light_mode()
    assert seen == [Observation("light", LightMode.AUTO)]
