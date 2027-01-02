"""Typed, read-only snapshots of what the Rinnai cloud reports (spec 0001, Models).

Every model is a frozen, slotted mashumaro dataclass whose field names mirror
the cloud's (CODING_STANDARDS.md §6). Top-level models keep the response they
were built from in ``raw``, out of ``repr`` and equality, for diagnostics.

Values are checked strictly: a number may come as a JSON number or as a
string of digits, as the app accepts both, but nothing is rounded, guessed or
coerced, so bad data raises instead of turning into wrong state (story 47).
"""

from __future__ import annotations

import functools
import logging
import re
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Final, override

from mashumaro import DataClassDictMixin, field_options, pass_through
from mashumaro.config import BaseConfig
from mashumaro.exceptions import MissingField

from aiorinnai import values
from aiorinnai.alerts import Alert, AlertKind
from aiorinnai.errors import RinnaiApiError

_LOGGER = logging.getLogger(__name__)

_INTEGER: Final = re.compile(r"-?[0-9]+")  # ASCII only: \d takes any script's digits


def _strict_int(value: object) -> int:
    """Read an integer sent as a JSON number or as a string of digits."""
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str) and _INTEGER.fullmatch(value):
        return int(value)
    raise ValueError("not an integer")


def _strict_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    raise ValueError("not a boolean")


def _strict_str(value: object) -> str:
    if isinstance(value, str):
        return value
    raise ValueError("not a string")


class _Model(DataClassDictMixin):
    """The base of every model: values are read strictly."""

    __slots__ = ()

    class Config(BaseConfig):
        """mashumaro would make ``"yes"`` true and 1.7 into 1; refuse instead."""

        serialization_strategy = {  # noqa: RUF012  # mashumaro reads this class attribute
            int: {"deserialize": _strict_int},
            bool: {"deserialize": _strict_bool},
            str: {"deserialize": _strict_str},
        }


SENSITIVE_KEYS: Final = frozenset(
    {
        # Who and where: the Account's identity, address and location.
        "address",
        "city",
        "company",
        "dealer_user_email",
        "email",
        "firstname",
        "lastname",
        "lat",
        "lng",
        "name",
        "phone",
        "state",
        "street",
        "username",
        "zip",
        # Ids and serial numbers that identify the Account or its hardware.
        "ayla-dsn",
        "ayla_dsn",
        "clientId",
        "dealer_id",
        "dealer_uuid",
        "device_id",
        "dsn",
        "gateway_dsn",
        "heater_serial_number",
        "id",
        "io_company_guid",
        "io_user_id",
        "key",
        "principalIdentifier",
        "serial",
        "serial-number",
        "serial_id",
        "sessionIdentifier",
        "thingName",
        "thing_name",
        "user_id",
        "user_uuid",
        "uuid",
        # The home network.
        "ap_mac_addr",
        "ipAddress",
        "local-ip",
        "local_ip",
        "mac-address",
        "public_ip",
        "wifi_ssid",
        # A token for the Account's terms acceptance.
        "terms_token",
    }
)
"""Keys whose values identify the Account, its home or its hardware.

Redact these, at any depth, before showing a model's ``raw`` response in
diagnostics, for example with Home Assistant's ``async_redact_data``.
"""

# The field that keeps the unmodified response (§6.3): passed through as it
# came, and kept out of repr (personal data) and equality (snapshots compare by
# value).
_RAW: Final = {"serialize": pass_through, "deserialize": pass_through}


class AccountRole(StrEnum):
    """A role an Account holds (the cloud's ``UserRoles``)."""

    END_USER = "EndUser"
    DEALER = "Dealer"
    SUPPORT_MANAGER = "SupportManager"
    SUPPORT_AGENT = "SupportAgent"
    DEVELOPMENT = "Development"
    SUPER_ADMIN = "SuperAdmin"
    UNKNOWN = "unknown"
    """A role the library does not know yet; ``Account.raw`` keeps its name."""

    @classmethod
    @override
    def _missing_(cls, value: object) -> AccountRole:
        _log_unknown_role(repr(value))
        return cls.UNKNOWN


@functools.cache
def _log_unknown_role(value: str) -> None:
    """Log an unknown role once, not on every poll (§6.4.2)."""
    _LOGGER.debug("Unknown Account role %s", value)


def _roles(value: object) -> tuple[AccountRole, ...]:
    """Read ``roles``, a list of role names; mashumaro handles null itself.

    mashumaro would iterate a string character by character, and turn any
    item into a role; refuse both, so bad data raises (story 47).
    """
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError("not a list of role names")
    return tuple(AccountRole(item) for item in value)


def _require_text(*values: str) -> None:
    """Refuse an empty id or thing name: the library cannot use one (§7.3.4)."""
    if not all(values):
        raise ValueError("an id the library needs is empty")


@dataclass(frozen=True, slots=True, kw_only=True)
class Account(_Model):
    """The signed-in Account, as ``GetUserByEmail`` reports it."""

    id: str
    """The Account's record id; Water Heaters name it as ``user_uuid``."""
    email: str | None = None
    name: str | None = None
    firstname: str | None = None
    lastname: str | None = None
    street: str | None = None
    city: str | None = None
    state: str | None = None
    zip: str | None = None
    country: str | None = None
    """As saved: the app's Save sends a country's name, such as
    ``United States``; older records may hold a code, such as ``US``."""
    phone_country_code: str | None = None
    """The dialling code, as the app writes it: ``+1``."""
    phone: str | None = None
    roles: tuple[AccountRole, ...] | None = field(
        default=None, metadata={"deserialize": _roles}
    )
    raw: dict[str, Any] = field(
        default_factory=dict, repr=False, compare=False, metadata=_RAW
    )
    """The Account's record as the cloud sent it, for diagnostics."""

    @classmethod
    @override
    def __pre_deserialize__(cls, d: dict[Any, Any]) -> dict[Any, Any]:
        return {**d, "raw": d}

    @classmethod
    @override
    def __post_deserialize__(cls, obj: Account) -> Account:
        _require_text(obj.id)
        return obj


class ModuleModel(StrEnum):
    """The kind of Module, which decides the Recirculation durations offered.

    The app tells them apart by ``module_model``: one that equals
    ``RWM200``, ignoring case, is an RWM200; any other is shown as Control-R.
    """

    RWM200 = "RWM200"
    CONTROL_R = "Control-R"


@dataclass(frozen=True, slots=True, kw_only=True)
class ModuleStatus(_Model):
    """A Module's connection and firmware, from the app's shadow-by-serial read."""

    connected: bool
    thing_name: str | None = field(
        default=None, metadata=field_options(alias="thingName")
    )
    module_model: str | None = None
    module_firmware_version: str | None = None
    ota_upgrade: bool | None = None
    """Whether a Firmware Update is available or being installed."""
    raw: dict[str, Any] = field(
        default_factory=dict, repr=False, compare=False, metadata=_RAW
    )
    """The response as the cloud sent it, for diagnostics; empty when the
    read was refused, which the app, and so the library, takes as offline."""

    @classmethod
    @override
    def __pre_deserialize__(cls, d: dict[Any, Any]) -> dict[Any, Any]:
        return {**d, "raw": d}

    @property
    def online(self) -> bool:
        """Whether the Module is online: connected, with a thing name (as the app)."""
        return self.connected and bool(self.thing_name and self.thing_name.strip())

    @property
    def model(self) -> ModuleModel:
        """The kind of Module, classified as the app classifies it."""
        # StringsKt.D(module_model, "RWM200", true): equalsIgnoreCase, untrimmed.
        if self.module_model is not None and self.module_model.upper() == "RWM200":
            return ModuleModel.RWM200
        return ModuleModel.CONTROL_R

    @property
    def firmware_update_available(self) -> bool:
        """Whether the cloud offers this Module a Firmware Update, as the app reads it.

        True when an RWM200 reports ``ota_upgrade``; never for another
        Module (``OverviewFragment.checkFirmwareUpdateStatus``). It stays True
        while the update installs, as the app polls until it clears. The
        library cannot start one: app 5.1.1 hides the button that would
        (apk-5.1.1.md §2.4).
        """
        return self.model is ModuleModel.RWM200 and self.ota_upgrade is True


def _alert_code(sent: str | None) -> str | None:
    """Trim a reported code as the app trims it to look it up; None if blank."""
    return (sent or "").strip() or None


def _module_status(value: object) -> ModuleStatus:
    """Take the client's `ModuleStatus` as it is, or read one from its response."""
    if isinstance(value, ModuleStatus):
        return value
    if not isinstance(value, dict):
        raise ValueError("not a Module status")  # noqa: TRY004  # mashumaro wants ValueError
    return ModuleStatus.from_dict(value)


def _one(value: object) -> str:
    """Read the one-string list the app writes ``days`` and ``times`` as.

    The app writes one string in each, and reads only that one; a list of
    another length is not one it wrote, so refuse it rather than guess.
    """
    if not isinstance(value, list) or len(value) != 1 or not isinstance(value[0], str):
        raise ValueError("not a list of one string")  # mashumaro wants ValueError
    return value[0]


def _days(value: object) -> tuple[values.Weekday, ...]:
    return values.decode_days(_one(value))


def _times(value: object) -> values.TimeWindow:
    return values.decode_window(_one(value))


@dataclass(frozen=True, slots=True, kw_only=True)
class RecirculationSchedule(_Model):
    """A Recirculation Schedule: the days and time of day Recirculation runs.

    Read from the app's string encoding, so the days and window are typed.
    """

    id: str
    """The schedule's id, which changing or deleting it needs."""
    serial_id: str | None = None
    """The id of the Water Heater it belongs to."""
    name: str | None = None
    """The name the Account gave it."""
    days: tuple[values.Weekday, ...] = field(metadata={"deserialize": _days})
    """The days it runs on, Sunday first."""
    times: values.TimeWindow = field(metadata={"deserialize": _times})
    """The time of day it runs, on each of its days."""
    active: bool | None = None
    """Whether it runs; an inactive schedule is kept but paused."""
    schedule_date: str | None = None
    """When it was last saved, as the app writes it: ``dd/MM/yyyy HH:mm``."""
    created_at: str | None = field(
        default=None, metadata=field_options(alias="createdAt")
    )
    """When the cloud created it, ISO 8601 in UTC."""
    updated_at: str | None = field(
        default=None, metadata=field_options(alias="updatedAt")
    )
    """When the cloud last saved it, ISO 8601 in UTC."""
    raw: dict[str, Any] = field(
        default_factory=dict, repr=False, compare=False, metadata=_RAW
    )
    """The schedule's record as the cloud sent it, for diagnostics."""

    @classmethod
    @override
    def __pre_deserialize__(cls, d: dict[Any, Any]) -> dict[Any, Any]:
        return {**d, "raw": d}

    @classmethod
    @override
    def __post_deserialize__(cls, obj: RecirculationSchedule) -> RecirculationSchedule:
        _require_text(obj.id)
        return obj


@dataclass(frozen=True, slots=True, kw_only=True)
class AlertHistoryEntry(_Model):
    """One entry of a Water Heater's Alert History (an ``ErrorByDate`` item)."""

    id: str
    serial_id: str
    """The id of the Water Heater that reported it."""
    error_code: str | None = None
    """The error code as sent; null or blank when the entry is a warning."""
    warning_code: str | None = None
    """The warning code as sent."""
    active: bool | None = None
    created_at: str | None = field(
        default=None, metadata=field_options(alias="createdAt")
    )
    """When the cloud recorded it, ISO 8601 in UTC; the history is sorted by it."""
    updated_at: str = field(metadata=field_options(alias="updatedAt"))
    """When the cloud last saved it, ISO 8601 in UTC; the time the app shows."""
    raw: dict[str, Any] = field(
        default_factory=dict, repr=False, compare=False, metadata=_RAW
    )
    """The entry as the cloud sent it, for diagnostics."""

    @classmethod
    @override
    def __pre_deserialize__(cls, d: dict[Any, Any]) -> dict[Any, Any]:
        return {**d, "raw": d}

    @classmethod
    @override
    def __post_deserialize__(cls, obj: AlertHistoryEntry) -> AlertHistoryEntry:
        _require_text(obj.id, obj.serial_id)
        return obj

    @property
    def alert(self) -> Alert | None:
        """The Alert this entry records, or None when both codes are null.

        Read as ``ErrorHistoryAdapter`` reads it: the error code if it is not
        null, else the warning code, trimmed as the app trims it to look it
        up. The app checks for null only, so a blank error code is an error
        with an empty code, even beside a warning; the app lists an entry
        with neither code as "N/A".
        """
        if self.error_code is not None:
            return Alert(kind=AlertKind.ERROR, code=self.error_code.strip())
        if self.warning_code is not None:
            return Alert(kind=AlertKind.WARNING, code=self.warning_code.strip())
        return None


def _schedules(value: object) -> tuple[RecirculationSchedule, ...]:
    """Read ``Device.schedule``, the connection of a Water Heater's schedules.

    ``GetDevice`` takes no page token for it, so a connection with more pages
    cannot be read whole; refuse it, so that no schedule goes missing.
    """
    if not isinstance(value, dict):
        raise ValueError("not a connection")  # noqa: TRY004  # mashumaro wants ValueError
    items = value.get("items")
    if not isinstance(items, list):
        raise ValueError("not a list of Recirculation Schedules")  # noqa: TRY004  # as above
    if value.get("nextToken") is not None:
        raise ValueError("more Recirculation Schedules than one read returns")
    return tuple(RecirculationSchedule.from_dict(item) for item in items)


@dataclass(frozen=True, slots=True, kw_only=True)
class WaterHeater(_Model):
    """A snapshot of a Water Heater: its record, readings, state and Module.

    Built from the app's ``GetDevice`` and shadow-by-serial reads. Snapshots
    compare by value, so an unchanged Water Heater compares equal.
    """

    id: str
    """The Water Heater's id, which the app also uses as its serial."""
    thing_name: str
    """The IoT thing that shadow commands go to."""
    device_name: str | None = None
    model: str | None = None
    firmware: str | None = None
    dsn: str | None = None
    user_uuid: str | None = None
    vacation: bool | None = None
    connected_at: str | None = None
    created_at: str | None = field(
        default=None, metadata=field_options(alias="createdAt")
    )
    updated_at: str | None = field(
        default=None, metadata=field_options(alias="updatedAt")
    )
    info: WaterHeaterInfo | None = None
    """What the Water Heater last reported; None while it has reported nothing."""
    shadow: WaterHeaterShadow | None = None
    """The state the cloud holds for it; None while it holds none."""
    schedule: tuple[RecirculationSchedule, ...] | None = field(
        default=None, metadata={"deserialize": _schedules}
    )
    """Its Recirculation Schedules; None while the cloud sends none."""
    module: ModuleStatus = field(metadata={"deserialize": _module_status})
    """The Module's connection and firmware."""
    raw: dict[str, Any] = field(
        default_factory=dict, repr=False, compare=False, metadata=_RAW
    )
    """The ``GetDevice`` record as the cloud sent it, for diagnostics."""

    @classmethod
    @override
    def __pre_deserialize__(cls, d: dict[Any, Any]) -> dict[Any, Any]:
        # The client adds the Module's status under "module", which no
        # GraphQL response can hold: the document selects no such field.
        return {**d, "raw": {key: value for key, value in d.items() if key != "module"}}

    @classmethod
    @override
    def __post_deserialize__(cls, obj: WaterHeater) -> WaterHeater:
        _require_text(obj.id, obj.thing_name)
        return obj

    @property
    def temperature_options(self) -> tuple[int, ...]:
        """The set-points, °F, the app offers for this Water Heater.

        The app's wheel (98-110 in steps of 2, then 110-185 in steps of 5),
        limited to the shadow's minimum and maximum, or to 98-140 where the
        shadow reports none. Limits that leave no value offer the whole
        wheel, as the app does. `RinnaiClient.set_temperature` takes only
        these.
        """
        shadow = self.shadow
        return values.temperature_options(
            None if shadow is None else shadow.minimum_domestic_temperature,
            None if shadow is None else shadow.maximum_domestic_temperature,
        )

    @property
    def recirculation_schedule_minute_step(self) -> int:
        """The minutes a Recirculation Schedule's times step by on this Module.

        15 on an RWM200, whose app time pickers offer only quarter hours;
        1 on any other Module. While the Module is offline its model is
        unknown, so this is 1, as the app shows it.
        """
        if self.module.model is ModuleModel.RWM200:
            return values.RWM200_SCHEDULE_MINUTE_STEP
        return values.CONTROL_R_SCHEDULE_MINUTE_STEP

    @property
    def recirculation_duration_options(self) -> tuple[int, ...]:
        """The Recirculation durations, in minutes, the app offers for this Module.

        5, 15, 30, 45 or 60 on an RWM200; 5, 15, 30, 60, 120, 240 or 360 on
        any other Module. While the Module is offline its model is unknown,
        so these are the Control-R durations, as the app shows them.
        """
        if self.module.model is ModuleModel.RWM200:
            return values.RWM200_DURATIONS
        return values.CONTROL_R_DURATIONS


@dataclass(frozen=True, slots=True, kw_only=True)
class WaterHeaterInfo(_Model):
    """What a Water Heater last reported (``Device.info``).

    Temperatures are in °F. Scaled readings are properties; the fields hold
    the values as reported.
    """

    serial_id: str | None = None
    model: str | None = None
    firmware_version: str | None = None
    """The Water Heater's own firmware."""
    module_firmware_version: str | None = None
    domestic_temperature: int | None = None
    """The set-point the Water Heater reports, °F."""
    m01_water_flow_rate_raw: int | None = None
    m02_outlet_temperature: int | None = None
    m03_combustion_hours_raw: int | None = None
    m04_combustion_cycles: int | None = None
    m05_fan_frequency: int | None = None
    """Hz."""
    m07_water_flow_control_position: int | None = None
    m08_inlet_temperature: int | None = None
    m09_fan_current: int | None = None
    m11_heat_exchanger_outlet_temperature: int | None = None
    m12_bypass_servo_position: int | None = None
    """Degrees of opening."""
    m14_internal_temperature: int | None = None
    m15_indoor_antifreeze_temperature: int | None = None
    m17_outdoor_antifreeze_temperature: int | None = None
    m19_pump_hours: int | None = None
    m20_pump_cycles: int | None = None
    m21_exhaust_temperature: int | None = None
    internal_temperature: int | None = None
    wifi_ssid: str | None = None
    wifi_signal_strength: int | None = None
    """dBm."""
    local_ip: str | None = None
    error_code: str | None = None
    """The error code the Water Heater reports now, as sent; blank for none."""
    warning_code: str | None = None
    """The warning code the Water Heater reports now, as sent; blank for none."""

    @property
    def alerts(self) -> tuple[Alert, ...]:
        """The Alerts the Water Heater reports now: its error, then its warning.

        Empty when both codes are null or blank. Each code is trimmed, as the
        app trims one to look it up. No screen of the app reads these two
        fields (it shows Alert History instead), so "blank is none" is the
        library's reading, unverified until the live tests.
        """
        return tuple(
            Alert(kind=kind, code=code)
            for kind, sent in (
                (AlertKind.ERROR, self.error_code),
                (AlertKind.WARNING, self.warning_code),
            )
            if (code := _alert_code(sent))
        )

    @property
    def flow_rate(self) -> float | None:
        """Water flow in gallons per minute: ``m01_water_flow_rate_raw`` x 0.1."""
        raw = self.m01_water_flow_rate_raw
        return None if raw is None else raw / 10  # / 10: x 0.1 adds float noise

    @property
    def combustion_hours(self) -> int | None:
        """Hours of combustion: ``m03_combustion_hours_raw`` x 100."""
        raw = self.m03_combustion_hours_raw
        return None if raw is None else raw * 100

    @property
    def pump_hours(self) -> int | None:
        """Hours the pump has run: ``m19_pump_hours`` x 100."""
        raw = self.m19_pump_hours
        return None if raw is None else raw * 100

    @property
    def fan_current(self) -> int | None:
        """Fan current in mA: ``m09_fan_current`` x 10."""
        raw = self.m09_fan_current
        return None if raw is None else raw * 10


@dataclass(frozen=True, slots=True, kw_only=True)
class WaterHeaterShadow(_Model):
    """The state the cloud holds for a Water Heater (``Device.shadow``)."""

    heater_serial_number: str | None = None
    model: str | None = None
    module_firmware_version: str | None = None
    set_domestic_temperature: int | None = None
    """The last set-point sent, °F."""
    minimum_domestic_temperature: int | None = None
    maximum_domestic_temperature: int | None = None
    set_priority_status: bool | None = None
    priority_status: bool | None = None
    set_recirculation_enabled: bool | None = None
    recirculation_enabled: bool | None = None
    """Whether Recirculation is running."""
    recirculation_duration: int | None = None
    """Minutes."""
    schedule_holiday: bool | None = None
    """Whether Vacation Mode is on."""
    schedule_enabled: bool | None = None
    set_operation_enabled: bool | None = None
    operation_enabled: bool | None = None
    do_maintenance_retrieval: bool | None = None
    recirculation_not_configured: bool | None = None
    timezone: str | None = None
    """A POSIX timezone string."""


@dataclass(frozen=True, slots=True, kw_only=True)
class LocalWaterHeater(_Model):
    """A snapshot of a Water Heater read over the LAN, from its Module's console.

    The console names its properties as the cloud's ``Device.info`` and
    ``Device.shadow`` do, so both are read from the same reply, into the same
    models a `WaterHeater` holds. `RinnaiLocalClient`'s commands take it.
    """

    info: WaterHeaterInfo
    """What the Water Heater reports, read from the properties ``Device.info`` names."""
    shadow: WaterHeaterShadow
    """Its state, read from the properties ``Device.shadow`` names."""
    raw: dict[str, Any] = field(
        default_factory=dict, repr=False, compare=False, metadata=_RAW
    )
    """Every property the console listed, for diagnostics.

    Each value as the console listed it, read as `WaterHeaterInfo` reads
    them: text, with ``true``, ``false`` and ``null`` as True, False and
    None, and without the hex, age and leading ``+`` that follow or precede
    some values. A number stays text, such as ``"2412"``.
    """

    @classmethod
    @override
    def __pre_deserialize__(cls, d: dict[Any, Any]) -> dict[Any, Any]:
        return {"info": d, "shadow": d, "raw": dict(d)}

    @property
    def temperature_options(self) -> tuple[int, ...]:
        """The set-points, °F, the app offers for this Water Heater.

        As `WaterHeater.temperature_options`, limited to the minimum and
        maximum the console lists, or to 98-140 where it lists none.
        `RinnaiLocalClient.set_temperature` takes only these.
        """
        return values.temperature_options(
            self.shadow.minimum_domestic_temperature,
            self.shadow.maximum_domestic_temperature,
        )

    @property
    def recirculation_duration_options(self) -> tuple[int, ...]:
        """The Recirculation durations, in minutes, the app offers for this Module.

        Always the Control-R durations, 5, 15, 30, 60, 120, 240 or 360: the
        console lists no Module model, and the app shows these while the
        model is unknown.
        """
        return values.CONTROL_R_DURATIONS


@dataclass(frozen=True, slots=True, kw_only=True)
class LocalSystemInfo(_Model):
    """What a Module's console answers to ``sysinfo``: its ``sysinfo`` object.

    The fields are the keys a real Module sent (firmware 238), with their
    hyphens as underscores. Any may be missing; ``aws`` is only in ``raw``.
    """

    version: int | None = None
    firmware_version: str | None = field(
        default=None, metadata=field_options(alias="firmware-version")
    )
    """The Module's firmware."""
    serial_number: str | None = field(
        default=None, metadata=field_options(alias="serial-number")
    )
    """The Water Heater's serial, which the console's ``list`` leaves null."""
    ayla_dsn: str | None = field(default=None, metadata=field_options(alias="ayla-dsn"))
    mac_address: str | None = field(
        default=None, metadata=field_options(alias="mac-address")
    )
    local_ip: str | None = field(default=None, metadata=field_options(alias="local-ip"))
    boot_flag: str | None = field(
        default=None, metadata=field_options(alias="boot-flag")
    )
    boot_timestamp: str | None = field(
        default=None, metadata=field_options(alias="boot-timestamp")
    )
    """When the Module last started, in Unix seconds, as text."""
    boot_date: str | None = field(
        default=None, metadata=field_options(alias="boot-date")
    )
    """When the Module last started, as an ISO 8601 time with its offset."""
    raw: dict[str, Any] = field(
        default_factory=dict, repr=False, compare=False, metadata=_RAW
    )
    """The JSON object the console sent, ``sysinfo`` wrapper included."""

    @classmethod
    @override
    def __pre_deserialize__(cls, d: dict[Any, Any]) -> dict[Any, Any]:
        inner = d.get("sysinfo")
        if not isinstance(inner, dict):
            raise ValueError("no sysinfo object")  # noqa: TRY004  # mashumaro wants ValueError
        return {**inner, "raw": d}


def parse[M: DataClassDictMixin](
    model: type[M], payload: object, what: str, *, sender: str = "Rinnai cloud"
) -> M:
    """Build ``model`` from a response.

    Args:
        model: The model class.
        payload: The decoded JSON the cloud sent, or a console's properties.
        what: What the payload is, for the error message.
        sender: Who sent it, for the error message.

    Raises:
        RinnaiApiError: The payload is not an object, lacks a field the
            library needs, or holds a value of the wrong type.
    """
    if not isinstance(payload, dict):
        raise RinnaiApiError(f"{sender} sent {what} that is not an object")
    try:
        return model.from_dict(payload)
    except (MissingField, ValueError) as err:
        raise RinnaiApiError(f"{sender} sent {what} the library cannot read") from err
