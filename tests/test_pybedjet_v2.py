"""Tests for the BedJet V2 command path in pybedjet."""

from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.bedjet.pybedjet import BedJet, OperatingMode
from custom_components.bedjet.pybedjet.bedjet import BEDJET2_COMMAND_UUID, BedJetState


def _v2_device(
    mode: OperatingMode = OperatingMode.HEAT, *, muted: bool = False
) -> BedJet:
    """Return a running V2 that records commands instead of sending them."""
    device = BedJet(SimpleNamespace(address="AA:BB:CC:DD:EE:FF", name="BEDJET"))
    device._is_v2 = True
    device._beeps_muted = muted
    device._state = BedJetState(
        operating_mode=mode,
        target_temperature=40,
        fan_speed=100,
        runtime_remaining=timedelta(minutes=90, seconds=30),
        maximum_runtime=timedelta(hours=1),
    )
    device._send_command = AsyncMock(return_value=True)
    return device


async def test_v2_command_is_written_with_response() -> None:
    """A V2 command goes out as a write request, which the V2 acts on."""
    device = BedJet(SimpleNamespace(address="AA:BB:CC:DD:EE:FF", name="BEDJET"))
    client = MagicMock(is_connected=True, write_gatt_char=AsyncMock())
    device._client = client
    device._is_v2 = True

    assert await device._send_command(bytearray([0x02, 0x01, 0x02]))

    client.write_gatt_char.assert_awaited_once_with(
        BEDJET2_COMMAND_UUID, bytearray([0x58, 0x02, 0x01, 0x02, 0xA2]), response=True
    )


async def test_v2_fan_speed_keeps_run_time() -> None:
    """Changing the fan keeps the mode and temperature and doesn't shorten the run."""
    device = _v2_device()

    await device.set_fan_speed(50)

    device._send_command.assert_awaited_once_with(
        bytearray([0x07, 0x0E, 0x02, 10, 80, 1, 31, 0x00])
    )


@pytest.mark.parametrize(
    ("minutes", "expected"),
    [(20, (0, 20)), (0, (0, 1)), (60, (1, 0)), (240, (1, 0))],
)
async def test_v2_set_runtime(minutes: int, expected: tuple[int, int]) -> None:
    """The run time is sent as hours and minutes, within what the BedJet allows."""
    device = _v2_device(muted=True)

    await device.set_runtime_remaining(minutes=minutes)

    device._send_command.assert_awaited_once_with(
        bytearray([0x07, 0x0E, 0x02, 20, 80 | 0x80, *expected, 0x00])
    )


@pytest.mark.parametrize("mode", [OperatingMode.STANDBY, OperatingMode.TURBO])
async def test_v2_set_runtime_needs_heat_or_cool(mode: OperatingMode) -> None:
    """Setting the run time never starts a BedJet that is off or changes turbo."""
    device = _v2_device(mode)

    with pytest.raises(ValueError, match="heating or cooling"):
        await device.set_runtime_remaining(minutes=20)

    device._send_command.assert_not_awaited()
