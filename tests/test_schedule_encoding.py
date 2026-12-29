"""The Recirculation Schedule string encoding, both ways (seam 2, values.py).

Expected strings are the app's, from docs/reference/apk-5.1.1.md §4.1:
``CreateScheduleFragment`` writes the days as ``{1=M,3=W,5=F}`` and the
window as ``{start=HH:mm,end=HH:mm}``; ``SchedulesAdapter`` and
``ConversionHelper.convertTime`` read them back, older ``hh:mm a`` times
included.
"""

from __future__ import annotations

from datetime import time

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aiorinnai import Weekday, values


def test_days_encode_as_the_app_writes_them_sunday_first() -> None:
    days = [Weekday.FRIDAY, Weekday.MONDAY, Weekday.SUNDAY, Weekday.WEDNESDAY]

    assert values.encode_days(days) == "{0=Su,1=M,3=W,5=F}"


def test_a_window_encodes_as_the_app_writes_it() -> None:
    window = values.TimeWindow(start=time(6, 0), end=time(18, 5))

    assert values.encode_window(window) == "{start=06:00,end=18:05}"


def test_days_decode_in_week_order() -> None:
    assert values.decode_days("{1=M,3=W,5=F,0=Su}") == (
        Weekday.SUNDAY,
        Weekday.MONDAY,
        Weekday.WEDNESDAY,
        Weekday.FRIDAY,
    )


def test_no_days_decode_as_none() -> None:
    assert values.decode_days("{}") == ()


@pytest.mark.parametrize(
    ("encoded", "start", "end"),
    [
        ("{start=06:00,end=08:00}", time(6, 0), time(8, 0)),
        ("{start=6:05,end=23:59}", time(6, 5), time(23, 59)),
        # Older schedules, which the app still reads (convertTime).
        ("{start=06:00 am,end=07:30 pm}", time(6, 0), time(19, 30)),
        ("{start=12:15 am,end=12:45 PM}", time(0, 15), time(12, 45)),
    ],
)
def test_a_window_decodes_from_either_format_the_app_reads(
    encoded: str, start: time, end: time
) -> None:
    assert values.decode_window(encoded) == values.TimeWindow(start=start, end=end)


@pytest.mark.parametrize(
    "encoded",
    [
        "1=M,3=W",  # no braces
        "{1=M,3}",  # no abbreviation
        "{1=Mo}",  # not the app's abbreviation
        "{2=M}",  # the number of another day
        "{1=M,1=M}",  # a day twice
        "{ 1=M}",
    ],
)
def test_days_the_app_could_not_have_written_are_refused(encoded: str) -> None:
    with pytest.raises(ValueError, match="days"):
        values.decode_days(encoded)


@pytest.mark.parametrize(
    "encoded",
    [
        "{start=06:00}",
        "start=06:00,end=08:00",
        "{start=24:00,end=08:00}",
        "{start=06:60,end=08:00}",
        "{start=13:00 pm,end=08:00}",
        "{start=0:00 am,end=08:00}",
        "{start=06:00:00,end=08:00}",
        "{start=,end=08:00}",
        "{start=\uff16:00,end=08:00}",  # a fullwidth 6, not an ASCII digit
    ],
)
def test_a_window_the_app_could_not_have_written_is_refused(encoded: str) -> None:
    with pytest.raises(ValueError, match="time window"):
        values.decode_window(encoded)


minutes = st.times().map(lambda t: t.replace(second=0, microsecond=0))


@given(st.sets(st.sampled_from(Weekday)))
def test_days_survive_the_round_trip(days: set[Weekday]) -> None:
    """Invariant: decoding what was encoded gives the same days, in week order."""
    decoded = values.decode_days(values.encode_days(days))
    assert set(decoded) == days
    assert list(decoded) == sorted(decoded, key=lambda day: day.number)


@given(minutes, minutes)
def test_a_window_survives_the_round_trip(start: time, end: time) -> None:
    """Invariant: decoding what was encoded gives the same window."""
    window = values.TimeWindow(start=start, end=end)
    assert values.decode_window(values.encode_window(window)) == window
