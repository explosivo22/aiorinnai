"""Model parsing and scaled properties (spec 0001, Testing Decisions seam 2).

Expected values come from the fixtures and from the app's scaling
(docs/reference/apk-5.1.1.md §5.3), worked by hand.
"""

from __future__ import annotations

import dataclasses
import logging
from typing import TYPE_CHECKING

import pytest

from aiorinnai import (
    SENSITIVE_KEYS,
    Account,
    AccountRole,
    ModuleModel,
    ModuleStatus,
    RinnaiApiError,
    WaterHeater,
    console,
)
from aiorinnai.models import parse
from tests.fixtures import (
    NAMES,
    NOT_GRAPHQL,
    console_reply,
    console_sysinfo,
    fixture,
)
from tests.selection import DOCUMENTS

if TYPE_CHECKING:
    from aiorinnai.transport import JSONObject


def record() -> JSONObject:
    """The GetDevice record of the fixture Water Heater."""
    data: JSONObject = fixture("GetDevice")["data"]["getDevice"]
    return data


def heater(
    device: JSONObject | None = None, status: JSONObject | None = None
) -> WaterHeater:
    payload = {
        **(record() if device is None else device),
        "module": fixture("shadow_serial") if status is None else status,
    }
    return parse(WaterHeater, payload, "a Water Heater")


def with_info(**info: object) -> WaterHeater:
    device = record()
    device["info"] = {**device["info"], **info}
    return heater(device)


def test_a_water_heater_reads_its_record() -> None:
    water_heater = heater()

    assert water_heater.id == "ABC1234567"
    assert water_heater.thing_name == "ABC1234567"
    assert water_heater.device_name == "Garage"
    assert water_heater.model == "RUR199iN"
    assert water_heater.vacation is False
    assert water_heater.created_at == "2020-05-06T07:08:09.000Z"


def test_temperatures_are_read_from_their_strings() -> None:
    info = heater().info
    assert info is not None

    assert info.domestic_temperature == 120
    assert info.m02_outlet_temperature == 118
    assert info.m08_inlet_temperature == 58
    assert info.m11_heat_exchanger_outlet_temperature == 121
    assert info.m21_exhaust_temperature == 130
    assert info.m15_indoor_antifreeze_temperature == 62
    assert info.m17_outdoor_antifreeze_temperature == 60
    assert info.m14_internal_temperature == 75


def test_readings_are_scaled_as_the_app_scales_them() -> None:
    info = heater().info
    assert info is not None

    assert info.flow_rate == 2.5  # 25 x 0.1 gal/min
    assert info.combustion_hours == 1700  # 17 x 100
    assert info.pump_hours == 300  # 3 x 100
    assert info.fan_current == 210  # 21 x 10 mA
    assert info.m04_combustion_cycles == 1534  # as reported


def test_each_scaled_property_keeps_its_raw_value() -> None:
    info = heater().info
    assert info is not None

    assert (info.m01_water_flow_rate_raw, info.m03_combustion_hours_raw) == (25, 17)
    assert (info.m19_pump_hours, info.m09_fan_current) == (3, 21)


def test_an_unreported_reading_scales_to_none() -> None:
    info = with_info(
        m01_water_flow_rate_raw=None,
        m03_combustion_hours_raw=None,
        m19_pump_hours=None,
        m09_fan_current=None,
    ).info
    assert info is not None

    assert (info.flow_rate, info.combustion_hours) == (None, None)
    assert (info.pump_hours, info.fan_current) == (None, None)


def test_flow_is_scaled_without_float_noise() -> None:
    info = with_info(m01_water_flow_rate_raw="3").info
    assert info is not None

    assert info.flow_rate == 0.3


def test_the_shadow_reads_state_and_limits() -> None:
    shadow = heater().shadow
    assert shadow is not None

    assert shadow.set_domestic_temperature == 120
    assert (
        shadow.minimum_domestic_temperature,
        shadow.maximum_domestic_temperature,
    ) == (
        98,
        140,
    )
    assert shadow.recirculation_enabled is False
    assert shadow.recirculation_duration == 15
    assert shadow.schedule_holiday is False
    assert shadow.priority_status is True
    assert shadow.operation_enabled is True
    assert shadow.timezone == "CST6CDT,M3.2.0,M11.1.0"


def test_connectivity_and_device_registry_values() -> None:
    water_heater = heater()
    info = water_heater.info
    assert info is not None

    assert (info.wifi_ssid, info.wifi_signal_strength) == ("HomeNet", -52)
    assert info.local_ip == "192.0.2.10"
    assert (info.firmware_version, info.module_firmware_version) == ("21", "2.10")
    assert water_heater.module.module_firmware_version == "2.10"
    assert info.serial_id == "ABC1234567"


def test_null_info_and_shadow_are_none() -> None:
    device = record()
    device["info"] = None
    device["shadow"] = None

    water_heater = heater(device)

    assert (water_heater.info, water_heater.shadow) == (None, None)


def test_numbers_may_come_as_json_numbers() -> None:
    info = with_info(domestic_temperature=125, m01_water_flow_rate_raw=40.0).info
    assert info is not None

    assert (info.domestic_temperature, info.flow_rate) == (125, 4.0)


@pytest.mark.parametrize(
    "info",
    [
        {"domestic_temperature": "12.5"},
        {"domestic_temperature": 12.5},
        {"domestic_temperature": "hot"},
        {"domestic_temperature": True},
        {"wifi_ssid": 7},
    ],
    ids=["decimal string", "decimal", "text", "boolean", "number for text"],
)
def test_a_value_of_the_wrong_kind_is_an_api_error(info: dict[str, object]) -> None:
    with pytest.raises(RinnaiApiError):
        with_info(**info)


@pytest.mark.parametrize("value", ["false", "yes", 0])
def test_a_flag_that_is_not_a_boolean_is_an_api_error(value: object) -> None:
    device = record()
    device["shadow"] = {**device["shadow"], "recirculation_enabled": value}

    with pytest.raises(RinnaiApiError):
        heater(device)


@pytest.mark.parametrize("empty", ["id", "thing_name"])
def test_an_empty_id_or_thing_name_is_an_api_error(empty: str) -> None:
    device = record()
    device[empty] = ""

    with pytest.raises(RinnaiApiError):
        heater(device)


def test_only_ascii_digits_are_a_number() -> None:
    with pytest.raises(RinnaiApiError):
        with_info(domestic_temperature="\u0661\u0662\u0660")  # Arabic-Indic 120


@pytest.mark.parametrize("missing", ["id", "thing_name"])
def test_a_record_without_what_the_library_needs_is_an_api_error(
    missing: str,
) -> None:
    device = record()
    del device[missing]

    with pytest.raises(RinnaiApiError):
        heater(device)


def test_a_payload_that_is_not_an_object_is_an_api_error() -> None:
    with pytest.raises(RinnaiApiError):
        parse(WaterHeater, ["not", "an", "object"], "a Water Heater")


def test_unknown_fields_are_kept_in_raw_and_change_nothing() -> None:
    device = record()
    device["brand_new_field"] = {"from": "the cloud"}

    water_heater = heater(device)

    assert water_heater == heater()
    assert water_heater.raw["brand_new_field"] == {"from": "the cloud"}


def test_raw_is_the_record_without_the_module() -> None:
    water_heater = heater()

    assert water_heater.raw == record()
    assert water_heater.module.raw == fixture("shadow_serial")


def test_raw_stays_out_of_repr_and_equality() -> None:
    device = record()
    device["street"] = "2 Other St"

    water_heater = heater(device)

    assert water_heater == heater()
    assert "Other St" not in repr(water_heater)
    assert " raw=" not in repr(water_heater)


def test_snapshots_compare_by_value() -> None:
    assert heater() == heater()
    assert with_info(domestic_temperature="125") != heater()


def test_a_snapshot_is_read_only() -> None:
    water_heater = heater()

    with pytest.raises(dataclasses.FrozenInstanceError):
        water_heater.device_name = "Attic"  # type: ignore[misc]  # proving it is refused


@pytest.mark.parametrize(
    ("status", "online"),
    [
        ({"connected": True, "thingName": "thing"}, True),
        ({"connected": False, "thingName": "thing"}, False),
        ({"connected": True, "thingName": "  "}, False),
        ({"connected": True, "thingName": None}, False),
        ({"connected": True}, False),
    ],
)
def test_a_module_is_online_when_connected_with_a_thing_name(
    status: JSONObject, *, online: bool
) -> None:
    assert parse(ModuleStatus, status, "a status").online is online


@pytest.mark.parametrize(
    ("module_model", "model"),
    [
        ("RWM200", ModuleModel.RWM200),
        ("rwm200", ModuleModel.RWM200),
        # StringsKt.D(module_model, "RWM200", true) is equalsIgnoreCase: no
        # partial match and no trimming (apk-5.1.1.md §0).
        ("Rinnai RWM200 v2", ModuleModel.CONTROL_R),
        (" RWM200", ModuleModel.CONTROL_R),
        ("RWM101", ModuleModel.CONTROL_R),
        (None, ModuleModel.CONTROL_R),
    ],
)
def test_the_module_model_is_classified_as_the_app_does(
    module_model: str | None, model: ModuleModel
) -> None:
    status = {"connected": True, "module_model": module_model}

    assert parse(ModuleStatus, status, "a status").model is model


@pytest.mark.parametrize(
    ("status", "available"),
    [
        ({"connected": True, "module_model": "RWM200", "ota_upgrade": True}, True),
        ({"connected": True, "module_model": "RWM200", "ota_upgrade": False}, False),
        ({"connected": True, "module_model": "RWM200"}, False),
        ({"connected": True, "module_model": "RWM200", "ota_upgrade": None}, False),
        ({"connected": True, "module_model": "RWM101", "ota_upgrade": True}, False),
        ({"connected": True, "ota_upgrade": True}, False),
        # The app reads ota_upgrade whether or not the Module is connected.
        ({"connected": False, "module_model": "RWM200", "ota_upgrade": True}, True),
    ],
)
def test_a_firmware_update_is_available_as_the_app_decides_it(
    status: JSONObject, *, available: bool
) -> None:
    # As OverviewFragment.checkFirmwareUpdateStatus sets doUpgrade: ota_upgrade
    # (false when absent) on an RWM200, and false on any other Module.
    module = parse(ModuleStatus, status, "a status")

    assert module.firmware_update_available is available


def test_a_refused_module_read_offers_no_firmware_update() -> None:
    assert ModuleStatus(connected=False).firmware_update_available is False


def account(**changes: object) -> Account:
    item = fixture("GetUserByEmail")["data"]["getUserByEmail"]["items"][0]
    return parse(Account, {**item, **changes}, "an Account")


def test_an_account_reads_its_record() -> None:
    signed_in = account()

    assert signed_in.id == "6c1b7a2e-1f0d-4b8e-9a3c-5d2e7f8a9b0c"
    assert signed_in.name == "Test Person"
    assert signed_in.roles == (AccountRole.END_USER,)
    assert signed_in.raw["username"] == "someone@example.com"


def test_an_account_reads_the_details_the_app_edits() -> None:
    signed_in = account()

    assert (
        signed_in.street,
        signed_in.city,
        signed_in.state,
        signed_in.zip,
        signed_in.country,
        signed_in.phone_country_code,
        signed_in.phone,
    ) == ("1 Main St", "Springfield", "IL", "62701", "US", "+1", "5550100")


def test_an_unknown_role_is_unknown_and_kept_in_raw(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.DEBUG, logger="aiorinnai"):
        signed_in = account(roles=["EndUser", "Astronaut"])

    assert signed_in.roles == (AccountRole.END_USER, AccountRole.UNKNOWN)
    assert signed_in.raw["roles"] == ["EndUser", "Astronaut"]
    assert "Astronaut" in caplog.text


def test_null_roles_are_none() -> None:
    assert account(roles=None).roles is None


@pytest.mark.parametrize(
    "roles", ["EndUser", {"role": "EndUser"}, ["EndUser", 5], [None]]
)
def test_roles_that_are_not_a_list_of_names_are_an_api_error(roles: object) -> None:
    with pytest.raises(RinnaiApiError):
        account(roles=roles)


def test_an_unknown_role_is_logged_once(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG, logger="aiorinnai"):
        account(roles=["Pilot"])
        account(roles=["Pilot"])

    assert caplog.text.count("Pilot") == 1


def test_an_empty_account_id_is_an_api_error() -> None:
    with pytest.raises(RinnaiApiError):
        account(id="")


# Every personal value in the fixtures: what diagnostics must not show.
PERSONAL = {
    "someone@example.com",
    "Test Person",
    "Test",
    "Person",
    "1 Main St",
    "1 Main St, Springfield, IL",
    "Springfield",
    "62701",
    "5550100",
    39.78,
    -89.65,
    "6c1b7a2e-1f0d-4b8e-9a3c-5d2e7f8a9b0c",
    "ABC1234567",
    "0123456789",
    "AC000W000000001",
    "HomeNet",
    "192.0.2.10",
    "198.51.100.7",
    "00:00:5e:00:53:01",
    "1d2e3f40-5a6b-4c7d-8e9f-0a1b2c3d4e5f",
    "Test Plumbing Co",
    "io-user-4242",
    "io-company-4242",
    "device-key-4242",
}


def redact(value: object, keys: frozenset[str]) -> object:
    """Redact by key at any depth, as Home Assistant's async_redact_data does."""
    if isinstance(value, dict):
        return {
            key: "**REDACTED**" if key in keys else redact(item, keys)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact(item, keys) for item in value]
    return value


def leaves(value: object) -> list[object]:
    if isinstance(value, dict):
        return [leaf for item in value.values() for leaf in leaves(item)]
    if isinstance(value, list):
        return [leaf for item in value for leaf in leaves(item)]
    return [value]


@pytest.mark.parametrize("name", NAMES)
def test_redacting_the_sensitive_keys_leaves_no_personal_data(name: str) -> None:
    """Every fixture, found by glob, so a new response cannot skip the check."""
    response = fixture(name)
    assert PERSONAL & set(leaves(response)), "the fixture holds personal data"

    redacted = redact(response, SENSITIVE_KEYS)

    assert not PERSONAL & set(leaves(redacted))


def keys(value: object) -> set[str]:
    """Every key of ``value``, at any depth."""
    if isinstance(value, dict):
        return {str(key) for key in value} | {
            key for item in value.values() for key in keys(item)
        }
    return set()


def test_redacting_the_console_replies_leaves_no_identifiers() -> None:
    listed = console.properties(console_reply("list").decode().splitlines())
    # Every identifier in the real replies, scrubbed to these pseudonyms.
    identifiers = {
        "ap_mac_addr-1",
        "public_ip-2",
        "local_ip-3",
        "wifi_ssid-4",
        "serial-number-5",
        "ayla-dsn-6",
        "mac-address-7",
        "uuid-8",
    }
    assert identifiers <= set(leaves(listed)) | set(leaves(console_sysinfo()))

    redacted = [
        redact(listed, SENSITIVE_KEYS),
        redact(console_sysinfo(), SENSITIVE_KEYS),
    ]

    assert not identifiers & set(leaves(redacted))


def test_every_sensitive_key_is_a_field_the_cloud_or_console_sends() -> None:
    """Guards the list against typos: each key must name a field sent."""
    fields = set(" ".join(DOCUMENTS.values()).split())
    for name in NOT_GRAPHQL:
        fields |= set(fixture(name))
    fields |= set(console.properties(console_reply("list").decode().splitlines()))
    fields |= keys(console_sysinfo())

    assert fields >= SENSITIVE_KEYS


@pytest.mark.parametrize("status", [["connected"], None, "online"])
def test_a_module_status_that_is_not_an_object_is_an_api_error(
    status: object,
) -> None:
    with pytest.raises(RinnaiApiError):
        parse(WaterHeater, {**record(), "module": status}, "a Water Heater")


def test_a_ready_module_status_is_taken_as_it_is() -> None:
    offline = ModuleStatus(connected=False)

    water_heater = parse(WaterHeater, {**record(), "module": offline}, "a heater")

    assert water_heater.module is offline


def with_shadow(**shadow: object) -> WaterHeater:
    device = record()
    device["shadow"] = {**device["shadow"], **shadow}
    return heater(device)


def test_temperature_options_follow_the_shadows_limits() -> None:
    water_heater = with_shadow(
        minimum_domestic_temperature="110", maximum_domestic_temperature="125"
    )
    assert water_heater.temperature_options == (110, 115, 120, 125)


def test_temperature_options_default_to_98_to_140_without_limits() -> None:
    expected = (98, 100, 102, 104, 106, 108, 110, 115, 120, 125, 130, 135, 140)
    no_limits = with_shadow(
        minimum_domestic_temperature=None, maximum_domestic_temperature=None
    )
    no_shadow = heater({**record(), "shadow": None})

    assert no_limits.temperature_options == expected
    assert no_shadow.temperature_options == expected


@pytest.mark.parametrize(
    ("module_model", "durations"),
    [
        ("RWM200", (5, 15, 30, 45, 60)),
        ("rwm200", (5, 15, 30, 45, 60)),
        ("rwm200-b", (5, 15, 30, 60, 120, 240, 360)),
        ("CONTROL-R", (5, 15, 30, 60, 120, 240, 360)),
        (None, (5, 15, 30, 60, 120, 240, 360)),
    ],
)
def test_duration_options_follow_the_module_model(
    module_model: str | None, durations: tuple[int, ...]
) -> None:
    status = {**fixture("shadow_serial"), "module_model": module_model}
    assert heater(status=status).recirculation_duration_options == durations
