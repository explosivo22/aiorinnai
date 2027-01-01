"""The app's allowed values and the Celsius conversion (seam 2, values.py).

Expected values are the app's own tables, copied from docs/reference/
apk-5.1.1.md §4, never recomputed the way the code computes them.
"""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aiorinnai import RinnaiValidationError, TemperatureUnit, Timezone, values

# OverviewFragment's full wheel, °F (apk-5.1.1.md §4).
APP_WHEEL = (
    98, 100, 102, 104, 106, 108, 110, 115, 120, 125, 130,
    135, 140, 145, 150, 155, 160, 165, 170, 175, 180, 185,
)  # fmt: skip

# What the app shows for each wheel value in Celsius, round((F-32)*5/9),
# worked by hand: 98 °F is 36.67 °C, shown as 37.
APP_CELSIUS = (
    37, 38, 39, 40, 41, 42, 43, 46, 49, 52, 54,
    57, 60, 63, 66, 68, 71, 74, 77, 79, 82, 85,
)  # fmt: skip


def test_the_wheel_is_the_apps() -> None:
    assert values._TEMPERATURES == APP_WHEEL


def test_with_no_limits_the_options_are_the_apps_defaults_98_to_140() -> None:
    assert values.temperature_options(None, None) == (
        98, 100, 102, 104, 106, 108, 110, 115, 120, 125, 130, 135, 140,
    )  # fmt: skip


def test_the_options_are_limited_to_the_water_heaters_own_limits() -> None:
    assert values.temperature_options(110, 160) == (
        110, 115, 120, 125, 130, 135, 140, 145, 150, 155, 160,
    )  # fmt: skip


def test_one_missing_limit_falls_back_to_its_own_default() -> None:
    assert values.temperature_options(120, None) == (120, 125, 130, 135, 140)
    assert values.temperature_options(None, 102) == (98, 100, 102)


def test_limits_between_wheel_values_keep_only_the_values_inside() -> None:
    assert values.temperature_options(99, 112) == (100, 102, 104, 106, 108, 110)


@pytest.mark.parametrize(
    ("minimum", "maximum"),
    [(140, 120), (60, 65), (186, 200), (111, 114)],
    ids=["minimum above maximum", "celsius limits", "above the wheel", "between"],
)
def test_limits_that_leave_nothing_offer_the_whole_wheel_as_the_app_does(
    minimum: int, maximum: int
) -> None:
    # OverviewFragment.updateTempWheelRange: an empty range falls back to
    # fullTempArray.
    assert values.temperature_options(minimum, maximum) == APP_WHEEL


@given(
    st.one_of(st.none(), st.integers(-50, 250)),
    st.one_of(st.none(), st.integers(-50, 250)),
)
def test_options_are_never_empty_and_lie_within_the_limits(
    minimum: int | None, maximum: int | None
) -> None:
    """Invariant: the options are never empty, are on the wheel, and either
    all lie inside both limits or, when none would, are the whole wheel."""
    options = values.temperature_options(minimum, maximum)
    low = 98 if minimum is None else minimum
    high = 140 if maximum is None else maximum
    assert options
    assert set(options) <= set(APP_WHEEL)
    assert options == APP_WHEEL or all(low <= t <= high for t in options)


@pytest.mark.parametrize(
    ("fahrenheit", "celsius"), list(zip(APP_WHEEL, APP_CELSIUS, strict=True))
)
def test_celsius_is_what_the_app_shows(fahrenheit: int, celsius: int) -> None:
    assert values._celsius(fahrenheit) == celsius


@given(st.integers(-1000, 1000))
def test_celsius_rounds_to_the_nearest_degree(fahrenheit: int) -> None:
    """Invariant: the result is within half a degree of the exact conversion."""
    exact = (fahrenheit - 32) * 5 / 9
    assert abs(values._celsius(fahrenheit) - exact) <= 0.5


def test_a_fahrenheit_option_is_returned_as_the_tables_value() -> None:
    options = values.temperature_options(None, None)
    result = values.checked_temperature(120.0, TemperatureUnit.FAHRENHEIT, options)
    assert result == 120
    assert type(result) is int


@pytest.mark.parametrize(
    ("fahrenheit", "celsius"), list(zip(APP_WHEEL, APP_CELSIUS, strict=True))
)
def test_a_celsius_option_converts_to_its_fahrenheit_wheel_value(
    fahrenheit: int, celsius: int
) -> None:
    result = values.checked_temperature(celsius, TemperatureUnit.CELSIUS, APP_WHEEL)
    assert result == fahrenheit


@given(st.sampled_from(APP_WHEEL))
def test_celsius_round_trips_through_the_options(fahrenheit: int) -> None:
    """Invariant: every option, shown in Celsius, converts back to itself."""
    shown = values._celsius(fahrenheit)
    assert (
        values.checked_temperature(shown, TemperatureUnit.CELSIUS, APP_WHEEL)
        == fahrenheit
    )


@pytest.mark.parametrize(
    ("temperature", "unit"),
    [
        (121, TemperatureUnit.FAHRENHEIT),  # between wheel values
        (120.5, TemperatureUnit.FAHRENHEIT),  # never rounded
        (145, TemperatureUnit.FAHRENHEIT),  # above the default maximum
        (96, TemperatureUnit.FAHRENHEIT),  # below the wheel
        (120, TemperatureUnit.CELSIUS),  # a Fahrenheit value given as Celsius
        (48, TemperatureUnit.CELSIUS),  # between shown values (46 and 49)
        (48.9, TemperatureUnit.CELSIUS),  # never rounded
        (63, TemperatureUnit.CELSIUS),  # 145 °F, above the default maximum
    ],
)
def test_a_temperature_off_the_options_raises_the_validation_error(
    temperature: float, unit: TemperatureUnit
) -> None:
    options = values.temperature_options(None, None)
    with pytest.raises(RinnaiValidationError):
        values.checked_temperature(temperature, unit, options)


@given(st.integers(-100, 300).filter(lambda c: c not in APP_CELSIUS))
def test_a_celsius_value_the_app_never_shows_is_refused(celsius: int) -> None:
    """Invariant: only a Celsius value the app shows for an option is accepted."""
    with pytest.raises(RinnaiValidationError):
        values.checked_temperature(celsius, TemperatureUnit.CELSIUS, APP_WHEEL)


def test_the_duration_tables_are_the_apps() -> None:
    assert values.RWM200_DURATIONS == (5, 15, 30, 45, 60)
    assert values.CONTROL_R_DURATIONS == (5, 15, 30, 60, 120, 240, 360)


def test_a_listed_duration_is_returned() -> None:
    result = values.checked_duration(15, values.RWM200_DURATIONS)
    assert result == 15
    assert type(result) is int


@pytest.mark.parametrize("duration", [0, 1, 10, 120, -5, True])
def test_a_duration_off_the_rwm200_options_raises_the_validation_error(
    duration: int,
) -> None:
    with pytest.raises(RinnaiValidationError):
        values.checked_duration(duration, values.RWM200_DURATIONS)


@given(st.integers(-1000, 1000))
def test_only_a_listed_duration_is_accepted(duration: int) -> None:
    """Invariant: a duration passes exactly when the table lists it."""
    table = values.CONTROL_R_DURATIONS
    if duration in table:
        assert values.checked_duration(duration, table) == duration
    else:
        with pytest.raises(RinnaiValidationError):
            values.checked_duration(duration, table)


def test_the_timezones_are_the_apps_twelve() -> None:
    assert {zone.name: zone.value for zone in Timezone} == {
        "EASTERN": "EST5EDT,M3.2.0,M11.1.0",
        "CENTRAL": "CST6CDT,M3.2.0,M11.1.0",
        "MOUNTAIN": "MST7MDT,M3.2.0,M11.1.0",
        "PACIFIC": "PST8PDT,M3.2.0,M11.1.0",
        "ALASKA": "AKST9AKDT,M3.2.0,M11.1.0",
        "HAWAII": "HAW10",
        "ATLANTIC": "AST4ADT,M4.1.0/00:01:00,M10.5.0/00:01:00",
        "NEWFOUNDLAND": "NST+3:30NDT+2:30,M3.2.0/00:01:00,M11.1.0/00:01:00",
        "ARIZONA": "MST7",
        "PUERTO_RICO": "AST4",
        "GUAM": "ChST-10",
        "SAMOA": "WST11",
    }


def test_a_timezone_from_the_list_is_accepted_as_a_plain_string() -> None:
    assert values.checked_timezone("HAW10") is Timezone.HAWAII


@pytest.mark.parametrize(
    "timezone", ["", "America/Chicago", "CST6CDT", "est5edt,m3.2.0,m11.1.0", "UTC"]
)
def test_a_timezone_off_the_list_raises_the_validation_error(timezone: str) -> None:
    with pytest.raises(RinnaiValidationError):
        values.checked_timezone(timezone)


def test_a_water_heater_name_is_trimmed_and_kept_as_typed() -> None:
    assert values.checked_water_heater_name(" Garage_2 - Main ") == "Garage_2 - Main"


@pytest.mark.parametrize("name", ["", " \t ", "Garage.", "Gar/age", "Cafe\u0301"])
def test_a_water_heater_name_the_app_refuses_raises(name: str) -> None:
    with pytest.raises(RinnaiValidationError):
        values.checked_water_heater_name(name)


DETAILS = {
    "email": "pat@example.com",
    "firstname": "Pat",
    "lastname": "Smith-Jones",
    "street": "22 Oak Ave., Apt #4",
    "city": "Peoria",
    "state": "Illinois",
    "country": "United States",
    "zip_code": "61602",
    "phone_country_code": "+1",
    "phone": "3095550123",
}


def test_valid_details_come_back_under_the_clouds_field_names() -> None:
    fields = values.checked_account_details(**DETAILS)

    assert fields == {
        **{key: value for key, value in DETAILS.items() if key != "zip_code"},
        "zip": "61602",
    }


@pytest.mark.parametrize(
    ("country", "zip_code"),
    [
        ("United States", "61602-1234"),
        ("UNITED STATES", "61602"),
        ("us", "61602"),
        ("Canada", "k1a0b1"),
        ("Canada", "K1A 0B1"),
        ("United Kingdom", "K1A 0B1"),  # the app checks any other country as Canada
    ],
)
def test_the_zip_pattern_follows_the_country(country: str, zip_code: str) -> None:
    fields = values.checked_account_details(
        **{**DETAILS, "country": country, "zip_code": zip_code}
    )

    assert fields["zip"] == zip_code


@pytest.mark.parametrize(
    ("country", "zip_code"),
    [
        ("United States", "K1A 0B1"),
        ("Canada", "61602"),
        ("Canada", "K1A  0B1"),
        ("United States of America", "61602"),  # not "United States" itself
    ],
)
def test_a_zip_off_the_countrys_pattern_raises(country: str, zip_code: str) -> None:
    with pytest.raises(RinnaiValidationError):
        values.checked_account_details(
            **{**DETAILS, "country": country, "zip_code": zip_code}
        )


def test_names_may_reach_the_apps_lengths_but_not_pass_them() -> None:
    values.checked_account_details(
        **{**DETAILS, "firstname": "P" * 25, "lastname": "S" * 30}
    )
    with pytest.raises(RinnaiValidationError):
        values.checked_account_details(**{**DETAILS, "firstname": "P" * 26})


# The account flows' checks: LoginViewModel, UserRegistrationFirstStepFragment,
# ResetPasswordFragment, EnterEmailCodeFragment and ChangePasswordFragment
# (apk-5.1.1.md §1.6).


def test_an_email_is_trimmed_and_lowercased() -> None:
    assert values.checked_email("  Someone@Example.COM ") == "someone@example.com"


@pytest.mark.parametrize("email", ["", "   ", "someone", "someone@", "a b@example.com"])
def test_an_email_the_app_refuses_raises(email: str) -> None:
    with pytest.raises(RinnaiValidationError):
        values.checked_email(email)


@pytest.mark.parametrize(
    "password",
    [
        "Rinnai-pass1",
        "12345678",  # eight characters, one of them a digit
        "a1" + "b" * 28,  # thirty
        "!@#$%^&*()-_=+.:;,?~|[]{}/9",  # every symbol inputFilter lets through
    ],
)
def test_a_password_the_app_accepts_is_kept(password: str) -> None:
    assert values.checked_password(password) == password


def test_a_password_is_trimmed_before_it_is_checked() -> None:
    assert values.checked_password("  Rinnai-pass1 ") == "Rinnai-pass1"


@pytest.mark.parametrize(
    "password",
    [
        "",
        "Rinnai1",  # seven characters
        "a1" + "b" * 29,  # thirty-one
        "Rinnai-pass",  # no digit
        "Rinnai pass1",  # inputFilter refuses a space
        "Rinnai'pass1",  # and a quote
        "Rinnaï-pass1",  # and a letter beyond ASCII
        "Rinnai-pass\u0661",  # and a digit beyond ASCII (Arabic-Indic one)
    ],
)
def test_a_password_the_app_refuses_raises(password: str) -> None:
    with pytest.raises(RinnaiValidationError):
        values.checked_password(password)


def test_a_code_is_six_digits_trimmed() -> None:
    assert values.checked_confirmation_code(" 012345 ") == "012345"


@pytest.mark.parametrize(
    "code",
    [
        "",
        "12345",
        "1234567",
        "12a456",
        "123 45",
        "\u0660\u0661\u0662\u0663\u0664\u0665",
    ],
)
def test_a_code_the_app_refuses_raises(code: str) -> None:
    with pytest.raises(RinnaiValidationError):
        values.checked_confirmation_code(code)
