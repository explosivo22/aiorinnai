"""Recirculation Schedules read from a Water Heater's record (seam 2, models.py).

Expected values come from the GetDevice fixture, whose schedule is shaped as
the app writes one (docs/reference/apk-5.1.1.md §4.1), read by hand.
"""

from __future__ import annotations

from datetime import time
from typing import TYPE_CHECKING

import pytest

from aiorinnai import (
    RecirculationSchedule,
    RinnaiApiError,
    TimeWindow,
    WaterHeater,
    Weekday,
)
from aiorinnai.models import parse
from tests.fixtures import fixture

if TYPE_CHECKING:
    from aiorinnai.transport import JSONObject


def record() -> JSONObject:
    data: JSONObject = fixture("GetDevice")["data"]["getDevice"]
    return data


def heater(device: JSONObject) -> WaterHeater:
    return parse(
        WaterHeater, {**device, "module": fixture("shadow_serial")}, "a Water Heater"
    )


def with_schedule(**changes: object) -> WaterHeater:
    device = record()
    device["schedule"]["items"][0].update(changes)
    return heater(device)


def test_a_water_heater_reads_its_recirculation_schedules() -> None:
    (schedule,) = heater(record()).schedule or ()

    assert schedule.id == "1d2e3f40-5a6b-4c7d-8e9f-0a1b2c3d4e5f"
    assert schedule.serial_id == "ABC1234567"
    assert schedule.name == "Weekdays"
    assert schedule.days == (
        Weekday.MONDAY,
        Weekday.TUESDAY,
        Weekday.WEDNESDAY,
        Weekday.THURSDAY,
        Weekday.FRIDAY,
    )
    assert schedule.times == TimeWindow(start=time(6, 0), end=time(8, 0))
    assert schedule.active is True
    assert schedule.schedule_date == "02/01/2024 03:04"
    assert schedule.created_at == "2024-01-02T03:04:05.000Z"


def test_a_schedule_keeps_its_record_in_raw() -> None:
    (schedule,) = with_schedule(extra="kept").schedule or ()

    assert schedule.raw["days"] == ["{1=M,2=T,3=W,4=Th,5=F}"]
    assert schedule.raw["extra"] == "kept"
    assert "raw" not in repr(schedule)


def test_no_schedules_are_an_empty_tuple() -> None:
    device = record()
    device["schedule"]["items"] = []

    assert heater(device).schedule == ()


def test_a_null_schedule_connection_is_none() -> None:
    device = record()
    device["schedule"] = None

    assert heater(device).schedule is None


def test_more_schedules_than_one_read_returns_is_an_api_error() -> None:
    """GetDevice takes no page token for its schedules, so none may go missing."""
    device = record()
    device["schedule"]["nextToken"] = "more"

    with pytest.raises(RinnaiApiError):
        heater(device)


@pytest.mark.parametrize(
    "changes",
    [
        {"days": "{1=M}"},  # not a list
        {"days": []},
        {"days": ["{1=M}", "{2=T}"]},  # the app writes and reads one
        {"days": ["{1=Mo}"]},
        {"times": ["{start=06:00}"]},
        {"times": []},
        {"times": ["{start=06:00,end=08:00}", "{start=09:00,end=10:00}"]},
        {"times": None},
        {"id": ""},
        {"id": None},
    ],
)
def test_a_schedule_the_library_cannot_read_is_an_api_error(
    changes: JSONObject,
) -> None:
    with pytest.raises(RinnaiApiError):
        with_schedule(**changes)


def test_a_schedule_parses_on_its_own() -> None:
    item = record()["schedule"]["items"][0]

    schedule = parse(RecirculationSchedule, item, "a Recirculation Schedule")

    assert schedule == (heater(record()).schedule or ())[0]
