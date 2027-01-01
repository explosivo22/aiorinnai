"""The values the official app offers, and the checks commands make before sending.

Every table is the app's, from docs/reference/apk-5.1.1.md §4 (Rinnai Central
5.1.1, build 358). A value outside them raises `RinnaiValidationError` before
any request; nothing is rounded or clamped to fit (spec 0001, Allowed values).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, time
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


class Weekday(StrEnum):
    """A day a Recirculation Schedule runs on, as the app abbreviates it.

    Listed Sunday first, the order the app's day picker lists them in on a
    US phone, which is the order the app writes them in.
    """

    SUNDAY = "Su"
    MONDAY = "M"
    TUESDAY = "T"
    WEDNESDAY = "W"
    THURSDAY = "Th"
    FRIDAY = "F"
    SATURDAY = "S"

    @property
    def number(self) -> int:
        """The day's number in the app's encoding: Sunday is 0, Saturday 6."""
        return _WEEK.index(self)

    @classmethod
    def of(cls, moment: datetime) -> Weekday:
        """Return the day of the week ``moment`` falls on."""
        return _WEEK[moment.isoweekday() % 7]  # isoweekday: Monday 1, Sunday 7


_WEEK: Final = tuple(Weekday)  # Sunday first, as the app numbers them

# The minutes the app's time pickers step by: 15 on an RWM200, otherwise 1
# (CreateScheduleFragment.timePickerIntervalTime).
RWM200_SCHEDULE_MINUTE_STEP: Final = 15
CONTROL_R_SCHEDULE_MINUTE_STEP: Final = 1

# The app's android:digits sets (res/values/strings.xml), named after their
# string resources: what a text field lets a user type.
_WITHOUT_SPECIAL_CHAR: Final = frozenset(
    "1234567890qwertyuiopasdfghjklzxcvbnm QWERTYUIOPASDFGHJKLZXCVBNM"
)  # valid_input_without_special_char
_SPECIAL_CHAR_HYPHEN_UNDERSCORE: Final = _WITHOUT_SPECIAL_CHAR | frozenset("-_")
# valid_input_special_char_hypen_underscore
_WITH_SPECIAL_CHAR: Final = _WITHOUT_SPECIAL_CHAR | frozenset(
    "!?:;,.@#$%&^*()-+={}[]~|/_"
)  # valid_input_with_special_char


def _typed(value: str, allowed: frozenset[str], message: str) -> str:
    """Return ``value`` trimmed, as the app trims a field, if it is a typed one.

    The app refuses a field that is empty once trimmed
    (``ValidationHelper.isFieldIsEmpty``), and its ``android:digits`` let
    only ``allowed`` be typed.

    Raises:
        RinnaiValidationError: With ``message``, when it is not.
    """
    trimmed = value.strip()
    if not trimmed or not set(trimmed) <= allowed:
        raise RinnaiValidationError(message)
    return trimmed


@dataclass(frozen=True, slots=True, kw_only=True)
class TimeWindow:
    """The time of day a Recirculation Schedule runs, on each of its days.

    Times are the Water Heater's local wall-clock times, to the minute.
    """

    start: time
    """When it starts."""
    end: time
    """When it ends, later the same day."""


def encode_days(days: Iterable[Weekday]) -> str:
    """Write days as the app does: ``{1=M,3=W,5=F}``, Sunday first."""
    chosen = set(days)
    return (
        "{"
        + ",".join(f"{day.number}={day.value}" for day in Weekday if day in chosen)
        + "}"
    )


def encode_window(window: TimeWindow) -> str:
    """Write a window as the app does: ``{start=06:00,end=08:00}``, 24-hour."""
    return f"{{start={window.start:%H:%M},end={window.end:%H:%M}}}"


_DAY: Final = re.compile(r"([0-6])=([A-Za-z]+)")
_WINDOW: Final = re.compile(r"\{start=([^,]*),end=([^,]*)\}")
# 24-hour "HH:mm", as the app writes; or "hh:mm a", as older schedules hold,
# which the app still reads (ConversionHelper.convertTime). ASCII digits only.
_TIME: Final = re.compile(r"([0-9]{1,2}):([0-9]{2})(?: ([AaPp][Mm]))?")


def decode_days(encoded: str) -> tuple[Weekday, ...]:
    """Read days the app wrote (``{1=M,3=W,5=F}``), in week order.

    Raises:
        ValueError: ``encoded`` is not days as the app writes them.
    """
    if not (encoded.startswith("{") and encoded.endswith("}")):
        raise ValueError("not a list of days")
    inner = encoded[1:-1]
    days: list[Weekday] = []
    for entry in inner.split(",") if inner else []:
        match = _DAY.fullmatch(entry)
        if match is None or match[2] not in Weekday:
            raise ValueError("not a list of days")
        day = Weekday(match[2])
        if day.number != int(match[1]) or day in days:
            raise ValueError("not a list of days")
        days.append(day)
    return tuple(sorted(days, key=lambda day: day.number))


def decode_window(encoded: str) -> TimeWindow:
    """Read a window the app wrote (``{start=06:00,end=08:00}``).

    Raises:
        ValueError: ``encoded`` is not a time window as the app writes one.
    """
    match = _WINDOW.fullmatch(encoded)
    if match is None:
        raise ValueError("not a time window")
    return TimeWindow(start=_decode_time(match[1]), end=_decode_time(match[2]))


def _decode_time(encoded: str) -> time:
    match = _TIME.fullmatch(encoded)
    if match is None:
        raise ValueError("not a time window")
    hour, minute, half = int(match[1]), int(match[2]), match[3]
    if half is not None:
        if not 1 <= hour <= 12:  # noqa: PLR2004  # a 12-hour clock
            raise ValueError("not a time window")
        hour = hour % 12 + (12 if half.lower() == "pm" else 0)
    if hour > 23 or minute > 59:  # noqa: PLR2004  # a 24-hour clock
        raise ValueError("not a time window")
    return time(hour, minute)


def encode_schedule_date(moment: datetime) -> str:
    """Write when a schedule was saved, as the app does: ``dd/MM/yyyy HH:mm``."""
    return f"{moment:%d/%m/%Y %H:%M}"


def checked_recirculation_schedule(
    name: str,
    days: Iterable[Weekday],
    start: time,
    end: time,
    *,
    minute_step: int,
) -> tuple[str, tuple[Weekday, ...], TimeWindow]:
    """Return a Recirculation Schedule's name, days and window, as the app sends them.

    Checks what the app's schedule screen lets a user save: a name of the
    characters its field allows, trimmed as the app trims it; at least one
    day; and a window whose start is before its end (the app's time pickers
    keep it so), on the minutes the pickers offer. Times must be wall-clock
    times, which is all the encoding holds.

    Args:
        name: The schedule's name.
        days: Its days; a `Weekday`'s value, such as ``"Th"``, also works.
        start: When it starts each day.
        end: When it ends.
        minute_step: The minutes the app's pickers step by for this Module,
            as `WaterHeater.recirculation_schedule_minute_step` gives it.

    Raises:
        RinnaiValidationError: Any of them is not one the app could save.
    """
    # etScheduleName allows valid_input_with_special_char.
    trimmed = _typed(
        name,
        _WITH_SPECIAL_CHAR,
        "A Recirculation Schedule needs a name of the letters, digits, spaces "
        "and symbols the app allows",
    )
    if isinstance(days, str):
        raise RinnaiValidationError("Give the days as a collection of Weekday")
    try:
        chosen = {Weekday(day) for day in days}
    except ValueError as err:
        raise RinnaiValidationError(
            "A day of a Recirculation Schedule must be a Weekday"
        ) from err
    if not chosen:
        raise RinnaiValidationError("A Recirculation Schedule needs at least one day")
    for moment in (start, end):
        if moment.tzinfo is not None or moment.second or moment.microsecond:
            raise RinnaiValidationError(
                "A Recirculation Schedule's times must be wall-clock times "
                "to the minute"
            )
        if moment.minute % minute_step:
            raise RinnaiValidationError(
                f"This Module's Recirculation Schedules run on steps of "
                f"{minute_step} minutes"
            )
    if start >= end:
        raise RinnaiValidationError(
            "A Recirculation Schedule must start before it ends"
        )
    ordered = tuple(day for day in Weekday if day in chosen)
    return trimmed, ordered, TimeWindow(start=start, end=end)


def checked_water_heater_name(name: str) -> str:
    """Return a Water Heater's new name as the app's Edit screen sends it.

    Trimmed, as ``EditDeviceFragment`` trims it; it must not be empty
    (``ValidationHelper.isFieldIsEmpty``) and may hold only the characters
    its field allows: letters, digits, spaces, hyphens and underscores.

    Raises:
        RinnaiValidationError: The app could not save this name.
    """
    # etDeviceName allows valid_input_special_char_hypen_underscore.
    return _typed(
        name,
        _SPECIAL_CHAR_HYPHEN_UNDERSCORE,
        "A Water Heater needs a name of letters, digits, spaces, hyphens and "
        "underscores, as in the app",
    )


# The rules of the app's screen for an Account's details (EditUserProfileFragment,
# its layout fragment_edit_user_profile, and ValidationHelper). Java's \d is ASCII only,
# so each pattern spells out [0-9].
_PERSON_NAME: Final = re.compile(r"[A-Za-z _@!#$%^&\-,]+")  # isNameValid
_FIRST_NAME_MAX_LENGTH: Final = 25  # first_name_max_length
_LAST_NAME_MAX_LENGTH: Final = 30  # last_name_max_length
# Android's Patterns.EMAIL_ADDRESS, which isValidEmailId matches.
_EMAIL: Final = re.compile(
    r"[a-zA-Z0-9+._%\-]{1,256}@[a-zA-Z0-9][a-zA-Z0-9\-]{0,64}"
    r"(\.[a-zA-Z0-9][a-zA-Z0-9\-]{0,25})+"
)
# How the screen shows a stored country code: as its name, which its Save
# then sends (EditUserProfileFragment.initLayout; Constants.COUNTRY_CODE).
_COUNTRY_NAMES: Final = {"CA": "Canada", "US": "United States"}
_US_ZIP: Final = re.compile(r"[0-9]{5}(?:-[0-9]{4})?")  # isZipCodeValid
_OTHER_ZIP: Final = re.compile(r"[A-Za-z][0-9][A-Za-z] ?[0-9][A-Za-z][0-9]")
# etPhoneNumber: inputType number, maxLength phone_number_max_length (10), and
# isValidPhoneNumber's exact length.
_PHONE: Final = re.compile(r"[0-9]{10}")


# The account flows' rules (apk-5.1.1.md §1.6). isPasswordValid's pattern,
# which every password field applies to its trimmed text. Where Java's . and
# Python's differ (line breaks), the character check below refuses anyway.
_PASSWORD: Final = re.compile(r"(?=.*?[0-9]).{8,30}")
# ValidationHelper.inputFilter, on every password field: what a user can type.
_PASSWORD_CHARACTERS: Final = frozenset(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    "!@#$%^&*()-_=+.:;,?~|[]{}/"
)  # isValidCharacter, isSpecialCharacter
# fragment_enter_email_code: six boxes of one digit each (android:digits
# 0123456789), joined; validateConfirmCode wants six once trimmed.
_CONFIRMATION_CODE: Final = re.compile(r"[0-9]{6}")


def checked_email(email: str) -> str:
    """Return an email as every account screen of the app sends it.

    Trimmed and lowercased (``Locale.ROOT``), then checked as
    ``validateEmailId`` checks it.

    Raises:
        RinnaiValidationError: The app would refuse the email.
    """
    address = email.strip().lower()
    if not _EMAIL.fullmatch(address):
        raise RinnaiValidationError("The email must be a valid email address")
    return address


def checked_password(password: str) -> str:
    """Return a password trimmed, as the app sends it, if the app accepts it.

    The app's rule for every password it takes, signing in included: 8 to 30
    characters with at least one digit (``isPasswordValid``), each an ASCII
    letter, a digit or one of ``!@#$%^&*()-_=+.:;,?~|[]{}/``, the only
    characters its password fields let anyone type (``inputFilter``).

    Raises:
        RinnaiValidationError: The app would refuse the password.
    """
    trimmed = password.strip()
    if not _PASSWORD.fullmatch(trimmed) or not set(trimmed) <= _PASSWORD_CHARACTERS:
        raise RinnaiValidationError(
            "The password must be 8 to 30 letters, digits or the symbols "
            "!@#$%^&*()-_=+.:;,?~|[]{}/, with at least one digit, as in the app"
        )
    return trimmed


def checked_confirmation_code(code: str) -> str:
    """Return an emailed code trimmed, if it is the app's six digits.

    Raises:
        RinnaiValidationError: The code is not six digits.
    """
    trimmed = code.strip()
    if not _CONFIRMATION_CODE.fullmatch(trimmed):
        raise RinnaiValidationError("The code must be the six digits emailed")
    return trimmed


def shown_country(stored: str | None) -> str | None:
    """Return a stored country as the app's screen shows it, and so saves it."""
    return _COUNTRY_NAMES.get(stored or "", stored)


def checked_account_details(
    *,
    email: str,
    firstname: str,
    lastname: str,
    street: str,
    city: str,
    state: str,
    country: str,
    zip_code: str,
    phone_country_code: str,
    phone: str,
) -> dict[str, str]:
    """Return an Account's details as the app's personal Save sends them.

    Each field is trimmed, as ``EditUserProfileFragment.setValues`` trims it,
    then checked as ``validateUserProfile`` and the fields' input rules check
    it: the names of the letters and symbols the app allows, the first at
    most 25 characters and the last at most 30; an email address; a street
    and city of the characters their fields allow; a state, country and
    dialling code, which the app's pickers fill, present; the zip in the
    US pattern when the country is ``United States`` or ``us``, ignoring
    case, else in the Canadian one, as the app reads it; and a phone of
    exactly 10 digits.

    Raises:
        RinnaiValidationError: The app could not save these details; the
            message names the first field at fault, in the app's order.
    """
    fields = {
        "email": email.strip(),
        "firstname": firstname.strip(),
        "lastname": lastname.strip(),
        "street": street.strip(),
        "city": city.strip(),
        "state": state.strip(),
        "country": country.strip(),
        "zip": zip_code.strip(),
        "phone_country_code": phone_country_code.strip(),
        "phone": phone.strip(),
    }
    for key, label, limit in (
        ("firstname", "first name", _FIRST_NAME_MAX_LENGTH),
        ("lastname", "last name", _LAST_NAME_MAX_LENGTH),
    ):
        value = fields[key]
        if not _PERSON_NAME.fullmatch(value) or len(value) > limit:
            raise RinnaiValidationError(
                f"The {label} must be 1 to {limit} letters, spaces or the "
                "symbols _@!#$%^&-, as in the app"
            )
    if not _EMAIL.fullmatch(fields["email"]):
        raise RinnaiValidationError("The Account has no valid email address")
    # etAddress allows valid_input_with_special_char.
    _typed(
        fields["street"],
        _WITH_SPECIAL_CHAR,
        "The street must be present, of the characters the app allows",
    )
    for key in ("country", "state"):
        if not fields[key]:
            raise RinnaiValidationError(f"The {key} must be present")
    # etCity allows valid_input_without_special_char.
    _typed(
        fields["city"],
        _WITHOUT_SPECIAL_CHAR,
        "The city must be present, of letters, digits and spaces",
    )
    united_states = fields["country"].casefold() in {"united states", "us"}
    if not (_US_ZIP if united_states else _OTHER_ZIP).fullmatch(fields["zip"]):
        raise RinnaiValidationError(
            "The zip must be a US ZIP code (12345 or 12345-6789) in the United "
            "States, and a Canadian postal code (A1A 1A1) elsewhere, as in the app"
        )
    if not fields["phone"]:
        raise RinnaiValidationError("The phone must be present")
    if not fields["phone_country_code"]:
        raise RinnaiValidationError("The phone's country code must be present")
    if not _PHONE.fullmatch(fields["phone"]):
        raise RinnaiValidationError("The phone must be exactly 10 digits")
    return fields


def runs_at(days: Iterable[Weekday], window: TimeWindow, now: datetime) -> bool:
    """Return whether ``now`` falls inside the window on one of ``days``.

    As the app's ``checkAndEnableRecirculation``, to the minute, both ends
    included. ``now`` is read as a wall-clock time, whatever its zone.
    """
    minute = now.time().replace(second=0, microsecond=0, tzinfo=None)
    return Weekday.of(now) in set(days) and window.start <= minute <= window.end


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
