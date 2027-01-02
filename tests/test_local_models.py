"""The local snapshots, read from LAN console replies (seam 2).

A ``list`` reply holds the cloud's ``Device.info`` and ``Device.shadow``
names, so it is read into the same models (story 87). Expected values are
worked by hand from tests/fixtures/console_list.txt.
"""

from __future__ import annotations

import pytest

from aiorinnai import (
    LocalSystemInfo,
    LocalWaterHeater,
    RinnaiApiError,
    console,
)
from aiorinnai.models import parse
from tests.fixtures import console_reply, console_sysinfo


def properties(**changed: str | bool | None) -> dict[str, str | bool | None]:
    """The fixture's properties, with some changed."""
    lines = console_reply("list").decode().splitlines()
    return {**console.properties(lines), **changed}


def status(**changed: str | bool | None) -> LocalWaterHeater:
    return parse(LocalWaterHeater, properties(**changed), "a status")


def test_a_list_reply_reads_as_the_clouds_info_and_shadow() -> None:
    water_heater = status()

    assert water_heater.info.domestic_temperature == 120
    assert water_heater.info.model == "RUR199iN"
    assert water_heater.info.wifi_ssid == "Home Net"
    assert water_heater.info.wifi_signal_strength == -61
    assert water_heater.shadow.set_domestic_temperature == 120
    assert water_heater.shadow.heater_serial_number == "ABC1234567"
    assert water_heater.shadow.operation_enabled is True
    assert water_heater.shadow.schedule_holiday is False
    assert water_heater.shadow.recirculation_duration == 15


def test_readings_are_scaled_as_the_cloud_ones_are() -> None:
    info = status().info

    assert info.flow_rate == 2.3
    assert info.combustion_hours == 1200
    assert info.pump_hours == 700
    assert info.alerts == ()


def test_a_null_set_point_stays_none() -> None:
    """The integration fell back to the reading; the library fills in nothing."""
    assert status(set_domestic_temperature=None).shadow.set_domestic_temperature is None


def test_raw_keeps_every_property_as_sent() -> None:
    water_heater = status()

    assert water_heater.raw == properties()
    assert water_heater.raw["temperature_table"] == "A"  # no model reads it
    assert water_heater.raw["m04_combustion_cycles"] == "3456"  # text, as listed


def test_raw_stays_out_of_repr_and_equality() -> None:
    water_heater = status()
    other = parse(LocalWaterHeater, {**properties(), "extra": "1"}, "a status")

    assert "temperature_table" not in repr(water_heater)
    assert water_heater == other


def test_system_info_is_its_object_kept_out_of_repr() -> None:
    """Its raw is its only content, so it stays in equality (§6.3)."""
    info = LocalSystemInfo(raw={"ssid": "Home Net"})

    assert "Home Net" not in repr(info)
    assert info != LocalSystemInfo(raw={"ssid": "Other"})


def test_temperature_options_follow_the_reported_limits() -> None:
    water_heater = status(
        minimum_domestic_temperature="110", maximum_domestic_temperature="125"
    )

    assert water_heater.temperature_options == (110, 115, 120, 125)


def test_temperature_options_default_to_98_to_140_without_limits() -> None:
    bare = properties()
    del bare["minimum_domestic_temperature"], bare["maximum_domestic_temperature"]

    water_heater = parse(LocalWaterHeater, bare, "a status")

    assert water_heater.temperature_options == (
        98, 100, 102, 104, 106, 108, 110, 115, 120, 125, 130, 135, 140,
    )  # fmt: skip


def test_durations_are_the_control_r_ones() -> None:
    """The console reports no Module model; the app shows these while unknown."""
    assert status().recirculation_duration_options == (5, 15, 30, 60, 120, 240, 360)


@pytest.mark.parametrize(
    "changed",
    [
        {"domestic_temperature": "12.5"},
        {"operation_enabled": "yes"},
        {"wifi_ssid": True},
    ],
)
def test_a_value_of_the_wrong_kind_is_an_api_error(
    changed: dict[str, str | bool | None],
) -> None:
    with pytest.raises(RinnaiApiError):
        status(**changed)


def test_system_info_keeps_the_object_as_sent() -> None:
    sent = console_sysinfo()

    info = parse(LocalSystemInfo, sent, "its system info")

    assert info.raw == sent
