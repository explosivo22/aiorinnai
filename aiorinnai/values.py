"""The values the official app offers, and the checks commands make before sending.

Every table is the app's, from docs/reference/apk-5.1.1.md §4 (Rinnai Central
5.1.1, build 358). A value outside them raises `RinnaiValidationError` before
any request; nothing is rounded or clamped to fit (spec 0001, Allowed values).
"""

from __future__ import annotations

from enum import StrEnum
from typing import TYPE_CHECKING, Final

from aiorinnai.errors import RinnaiValidationError

if TYPE_CHECKING:
    from collections.abc import Iterable

# The app's temperature wheel, °F: steps of 2 to 110, then of 5 to 185
# (OverviewFragment).
_TEMPERATURES: Final = (
    *range(98, 110, 2),
    *range(110, 186, 5),
)

# What the app assumes when the shadow reports no limit
# (OverviewFragment.updateTempWheelRange).
_DEFAULT_MINIMUM_TEMPERATURE: Final = 98
_DEFAULT_MAXIMUM_TEMPERATURE: Final = 140

# Recirculation durations in minutes, by Module (OverviewFragment).
RWM200_DURATIONS: Final = (5, 15, 30, 45, 60)
CONTROL_R_DURATIONS: Final = (5, 15, 30, 60, 120, 240, 360)


class TemperatureUnit(StrEnum):
    """The unit a temperature is given in. The Water Heater itself takes °F."""

    FAHRENHEIT = "fahrenheit"
    CELSIUS = "celsius"


class Timezone(StrEnum):
    """The timezones the app offers, as the POSIX strings it writes.

    The app's ``Common.timezones``, named after ``Common.zones``. Each is a
    `str`, so the POSIX string itself is accepted wherever a `Timezone` is.
    """

    EASTERN = "EST5EDT,M3.2.0,M11.1.0"
    CENTRAL = "CST6CDT,M3.2.0,M11.1.0"
    MOUNTAIN = "MST7MDT,M3.2.0,M11.1.0"
    PACIFIC = "PST8PDT,M3.2.0,M11.1.0"
    ALASKA = "AKST9AKDT,M3.2.0,M11.1.0"
    HAWAII = "HAW10"
    ATLANTIC = "AST4ADT,M4.1.0/00:01:00,M10.5.0/00:01:00"
    NEWFOUNDLAND = "NST+3:30NDT+2:30,M3.2.0/00:01:00,M11.1.0/00:01:00"
    ARIZONA = "MST7"
    PUERTO_RICO = "AST4"
    GUAM = "ChST-10"
    SAMOA = "WST11"


def temperature_options(minimum: int | None, maximum: int | None) -> tuple[int, ...]:
    """Return the wheel values, °F, within a Water Heater's own limits.

    Args:
        minimum: The shadow's ``minimum_domestic_temperature``, or None for
            the app's default of 98.
        maximum: The shadow's ``maximum_domestic_temperature``, or None for
            the app's default of 140.

    Returns:
        The wheel values within the limits; or, when the limits leave none,
        the whole wheel, as the app offers then (``updateTempWheelRange``).
    """
    low = _DEFAULT_MINIMUM_TEMPERATURE if minimum is None else minimum
    high = _DEFAULT_MAXIMUM_TEMPERATURE if maximum is None else maximum
    # Limits that leave nothing, such as a minimum above the maximum, offer
    # the whole wheel, as the app's does.
    return tuple(t for t in _TEMPERATURES if low <= t <= high) or _TEMPERATURES


def _celsius(fahrenheit: int) -> int:
    """Return a °F value in °C, rounded as the app shows it.

    The app shows ``Math.round((F - 32) * 5 / 9)``, which rounds halves up;
    this computes the same in integers, so no float error creeps in.
    """
    return ((fahrenheit - 32) * 10 + 9) // 18


def checked_temperature(
    temperature: float, unit: TemperatureUnit, options: tuple[int, ...]
) -> int:
    """Return the °F option ``temperature`` stands for.

    A Celsius temperature must be one the app would show for an option, so
    it names exactly one °F value; it is never rounded to the nearest.

    Raises:
        RinnaiValidationError: ``temperature`` is not one of ``options``.
    """
    # Keyed by the value as given; 120.0 finds 120, as floats hash like ints.
    shown: dict[float, int]
    if unit is TemperatureUnit.CELSIUS:
        shown = {_celsius(t): t for t in options}  # one °C per option (spec 0001)
        symbol = "°C"
    else:
        shown = {t: t for t in options}
        symbol = "°F"
    if temperature not in shown:
        raise RinnaiValidationError(
            f"The Water Heater does not offer {temperature} {symbol}; "
            f"it offers {_listed(shown)}"
        )
    return shown[temperature]


def checked_duration(duration: int, options: tuple[int, ...]) -> int:
    """Return the Recirculation duration option ``duration`` stands for.

    Raises:
        RinnaiValidationError: ``duration`` is not one of ``options``.
    """
    if duration not in options:
        raise RinnaiValidationError(
            f"The Module does not offer a Recirculation duration of {duration} "
            f"minutes; it offers {_listed(options)}"
        )
    return options[options.index(duration)]


def checked_timezone(timezone: str) -> Timezone:
    """Return the app's `Timezone` for a POSIX string.

    Raises:
        RinnaiValidationError: ``timezone`` is not one the app offers.
    """
    try:
        return Timezone(timezone)
    except ValueError as err:
        raise RinnaiValidationError(
            f"{timezone!r} is not a timezone the app offers; use a Timezone"
        ) from err


def _listed(options: Iterable[float]) -> str:
    """Name the options offered, for a validation message."""
    return ", ".join(str(option) for option in options) or "none"
