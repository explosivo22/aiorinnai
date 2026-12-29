"""The Recirculation Schedule encoding, both ways, and its checks (seam 2, values.py).

Expected strings are the app's, from docs/reference/apk-5.1.1.md §4.1:
``CreateScheduleFragment`` writes the days as ``{1=M,3=W,5=F}`` and the
window as ``{start=HH:mm,end=HH:mm}``; ``SchedulesAdapter`` and
``ConversionHelper.convertTime`` read them back, older ``hh:mm a`` times
included.
"""

from __future__ import annotations

from datetime import UTC, datetime, time

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aiorinnai import RinnaiValidationError, Weekday, values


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


def test_the_schedule_date_is_written_as_the_app_writes_it() -> None:
    moment = datetime(2026, 1, 2, 3, 4, 59)  # noqa: DTZ001  # a wall-clock time

    assert values.encode_schedule_date(moment) == "02/01/2026 03:04"


def checked(
    **changes: object,
) -> tuple[str, tuple[Weekday, ...], values.TimeWindow]:
    arguments: dict[str, object] = {
        "name": "Mornings",
        "days": [Weekday.MONDAY],
        "start": time(6, 0),
        "end": time(8, 0),
        "minute_step": 1,
    } | changes
    return values.checked_recirculation_schedule(**arguments)  # type: ignore[arg-type]  # the test varies each argument's type


def test_a_valid_schedule_comes_back_as_the_app_sends_it() -> None:
    assert checked(name=" Mornings ", days=[Weekday.FRIDAY, "M", Weekday.FRIDAY]) == (
        "Mornings",
        (Weekday.MONDAY, Weekday.FRIDAY),
        values.TimeWindow(start=time(6, 0), end=time(8, 0)),
    )


# etScheduleName's android:digits (valid_input_with_special_char), one line.
APP_NAME_CHARACTERS = (
    "1234567890qwertyuiopasdfghjklzxcvbnm "
    "QWERTYUIOPASDFGHJKLZXCVBNM!?:;,.@#$%&^*()-+={}[]~|/_"
)


def test_every_character_the_app_allows_in_a_name_is_accepted() -> None:
    (name, _, _) = checked(name=APP_NAME_CHARACTERS)
    assert name == APP_NAME_CHARACTERS.strip()


@pytest.mark.parametrize(
    "changes",
    [
        {"name": ""},
        {"name": "  "},
        {"name": "Kid's"},  # an apostrophe the app's field refuses
        {"name": "Café"},
        {"name": "Two\nlines"},
        {"days": []},
        {"days": ["Mo"]},
        {"days": "Su"},
        {"start": time(8, 0)},
        {"start": time(9, 0)},
        {"start": time(6, 0, 1)},
        {"end": time(8, 0, 0, 1)},
        {"start": time(6, 0, tzinfo=UTC)},
        {"start": time(6, 5), "minute_step": 15},  # an RWM200 steps by 15
        {"end": time(8, 59), "minute_step": 15},
    ],
)
def test_a_schedule_the_app_could_not_save_is_refused(
    changes: dict[str, object],
) -> None:
    with pytest.raises(RinnaiValidationError):
        checked(**changes)


def test_an_rwm200_takes_quarter_hours() -> None:
    assert checked(start=time(6, 15), end=time(23, 45), minute_step=15)


@pytest.mark.parametrize(
    ("now", "runs"),
    [
        (datetime(2026, 12, 28, 6, 0), True),  # noqa: DTZ001  # Monday, first minute
        (datetime(2026, 12, 28, 8, 0, 59), True),  # noqa: DTZ001  # last minute
        (datetime(2026, 12, 28, 5, 59, 59), False),  # noqa: DTZ001  # a minute early
        (datetime(2026, 12, 28, 8, 1), False),  # noqa: DTZ001  # a minute late
        (datetime(2026, 12, 29, 7, 0), False),  # noqa: DTZ001  # Tuesday
        (datetime(2026, 12, 27, 7, 0), True),  # noqa: DTZ001  # Sunday, the app's 0
        (datetime(2026, 12, 28, 7, 0, tzinfo=UTC), True),  # its own wall-clock time
    ],
)
def test_runs_at_reads_now_as_the_app_does(now: datetime, runs: bool) -> None:  # noqa: FBT001  # a parametrized value
    window = values.TimeWindow(start=time(6, 0), end=time(8, 0))

    assert values.runs_at([Weekday.SUNDAY, Weekday.MONDAY], window, now) is runs
