# Migrating the Home Assistant integration from aiorinnai 0.5.1 to 0.6.0

0.6.0 is a clean break with no compatibility shims (spec 0001). This guide maps everything the integration uses to its replacement. It is updated in the same commit as each change on the `rebuild` branch, so it always matches the branch.

## Requirements

- **Python 3.12 or later.** 0.5.1 supported 3.11. Home Assistant already requires a newer Python, so the integration needs no change.
- **Only aiohttp and mashumaro at runtime.** pycognito, boto3, botocore and attrs are no longer dependencies, so nothing runs in an executor. If the integration imported any of them itself, it must now list them in its own `manifest.json`.

## API changes

**Breaking now:** the 0.5.1 `API`, `api.user`, `api.device`, `Device`, `APIResponse` and the 0.5.1 errors are gone. `RinnaiClient` signs in, reads state and sends the commands; [Commands](#commands) maps each `api.device` call. The account flows arrive in a later slice; Firmware Update is status only (see [Firmware Update](#firmware-update)).

### Client

`RinnaiClient` replaces `API`.

| 0.5.1 | 0.6.0 |
|---|---|
| `API(session=None, timeout=30.0, retry_count=3, retry_delay=1.0, retry_multiplier=2.0, executor_timeout=30.0)` | `RinnaiClient(*, session=None, tokens=None, on_tokens_updated=None, request_timeout=10.0, connection_retries=1)`; every argument is keyword-only |
| `executor_timeout` | gone: nothing runs in an executor |
| `timeout` applied only to a session the library created | `request_timeout` applies to every request, on Home Assistant's session too |
| `retry_count=3` attempts in all, with backoff (`retry_delay`, `retry_multiplier`), for connection errors | `connection_retries=1` immediate retry, for timeouts and connection errors only; HTTP errors are never retried |
| `await api.close()` | `await client.close()`, or `async with RinnaiClient() as client:`. Neither closes Home Assistant's session. |

### Signing in and staying signed in

The client signs in exactly as the official app does: Cognito SRP through the app's current app client (`42iagb39nn9vukjmphb9tda8g8`, with its secret hash), over Home Assistant's session, with nothing in an executor. It refreshes the ID token itself when it is within 5 minutes of expiry, one refresh at a time, and refreshes once and retries when a request is answered 401.

| 0.5.1 | 0.6.0 |
|---|---|
| `await api.async_login(email, password)` | `await client.sign_in(email, password)`. It checks both first, as the app's login screen does: the email is trimmed and lowercased and must be an email address, and the password, trimmed, must be 8 to 30 ASCII letters, digits or `!@#$%^&*()-_=+.:;,?~\|[]{}/` with at least one digit. Anything else raises `RinnaiValidationError` before anything is sent; in the config flow, show "invalid auth". |
| `await api.async_renew_access_token(email, access_token, refresh_token)` on every setup | `RinnaiClient(session=..., tokens=entry.data["tokens"], on_tokens_updated=...)`: the client refreshes on its own |
| `await api.async_check_token()` | gone: every request checks expiry from the JWT, locally |
| `api.access_token`, `api.refresh_token`, `api.id_token` | `client.tokens`: a copy of all of them as one `Tokens` dict, or `None` before sign-in |
| the integration compares and saves new tokens after each poll | `on_tokens_updated(tokens)` fires after every sign-in and refresh, in the order the tokens were issued; save `tokens` to the config entry there. It may be sync or async (`TokensCallback`); an exception from it is logged, not raised. |
| `CONF_STORED_PASSWORD`, kept to sign in again | not needed: store only the `Tokens` dict. When the refresh token stops working, the client raises `RinnaiInvalidCredentialsError`; start reauth. |
| the email as the config entry's unique id | `client.account_id`, the Account's Cognito `sub`, which never changes. Compare it after a reauth to make sure the same Account signed in. |

`Tokens` is a `TypedDict` that is already JSON-serialisable:

```python
{
    "id_token": "...",
    "access_token": "...",
    "refresh_token": "...",
    "expires_at": 1767225600,  # the ID token's exp, Unix seconds; read from the ID token on restore
    "username": "...",         # the Cognito username, for the secret hash
    "client_id": "42iagb39nn9vukjmphb9tda8g8",
}
```

Passing saved tokens that are malformed, or that name another app client, raises `RinnaiValidationError`.

**Moving existing config entries.** 0.5.1 entries hold `email`, `access_token` and `refresh_token` from the old app client, and no ID token. Build `Tokens` from them once, in a config entry migration, and the user need not sign in again (ADR 0002):

```python
tokens: Tokens = {
    "id_token": "",
    "access_token": data[CONF_ACCESS_TOKEN],
    "refresh_token": data[CONF_REFRESH_TOKEN],
    "expires_at": 0,            # refresh on the first request
    "username": data[CONF_EMAIL],
    "client_id": "5ghq3i6k4p9s7dfu34ckmec91",  # the old app client
}
```

These tokens keep refreshing through the old client. The next `sign_in` (a reauth, say) moves the entry to the current client. `account_id` needs an ID token, so read it after the first request, or after `sign_in`. Drop the stored password in the same migration.

### Reading state

Every read returns a typed, frozen snapshot instead of a dict, and raises instead of returning `None` or `{}`. Snapshots compare by value, so the coordinator can skip an update when `new == old`. `raw` takes no part in that comparison: while the integration reads anything from `raw` (see below), compare `raw` too, or that value goes stale.

| 0.5.1 | 0.6.0 |
|---|---|
| `await api.user.get_info()`, the Account with `devices.items` nested, or `None` | `await client.get_account()`, an `Account` (`id`, `email`, `name`, `firstname`, `lastname`, `street`, `city`, `state`, `zip`, `country`, `phone_country_code`, `phone`, `roles`); `await client.get_water_heaters()` for the heaters. An Account with no record raises `RinnaiNotFoundError`. |
| `user_info["devices"]["items"]` | `await client.get_water_heaters()`: a `list[WaterHeater]`, every page followed. It runs the app's `GetUserByEmail`, `DeviceByUser`, then `GetDevice` and the Module read for each heater at once, so each snapshot is complete. One coordinator poll is this one call. |
| `await api.device.get_info(device_id)`, the raw response, or `{}` | `await client.get_water_heater(water_heater_id)`, a `WaterHeater`. An unknown id raises `RinnaiNotFoundError`; an empty one raises `RinnaiValidationError` before anything is sent. |
| `device_info["data"]["getDevice"]` | the `WaterHeater` itself; its `raw` is that dict, unchanged |
| `ShadowData`, `DeviceInfo`, `UserInfo` (`TypedDict`s), `User` | gone: `WaterHeaterShadow`, `WaterHeaterInfo`, `WaterHeater`, `Account` |

Each read also sends the app's Module read (`GET https://prod.iotapi-rinnai.us/old/shadow/serial/{id}`, with the ID token), which gives `water_heater.module`, a `ModuleStatus`. That is where online status and the Module model now come from. `module.model` is `RWM200` only when `module_model` equals `"RWM200"`, ignoring case, as the app reads it; a longer value such as `"RWM200-B"` is `CONTROL_R`. As in the app, a Module read the cloud refuses with any HTTP error status means the heater is offline: `module.online` is `False`, and the other heaters still read. While offline, `module.model` reads `CONTROL_R`, as the app shows it, so cache the last `RWM200` if the integration needs it then. A timeout or network failure still raises `RinnaiConnectionError`.

The integration's device properties map to these fields. `info` and `shadow` are `None` while the cloud holds nothing for them, so check for `None` first. Temperatures are °F. Every number comes back as an `int`, whether the cloud sent `"120"` or `120`.

| Integration property (0.5.1 path) | 0.6.0 |
|---|---|
| `device_name`, `model`, `thing_name`, `user_uuid` | `water_heater.device_name`, `.model`, `.thing_name`, `.user_uuid` |
| `firmware_version` (`getDevice.firmware`) | `water_heater.firmware`; the heater's own firmware is `water_heater.info.firmware_version`, the Module's `water_heater.module.module_firmware_version` |
| `serial_number` (`info.serial_id`) | `water_heater.info.serial_id`; the heater's own serial is `water_heater.shadow.heater_serial_number` |
| `current_temperature` (`info.domestic_temperature`) | `water_heater.info.domestic_temperature` |
| `target_temperature` (`shadow.set_domestic_temperature`) | `water_heater.shadow.set_domestic_temperature` |
| `is_on` (`shadow.set_operation_enabled`) | `water_heater.shadow.operation_enabled` (reported) or `.set_operation_enabled` (last sent) |
| `is_recirculating` (`shadow.recirculation_enabled`) | `water_heater.shadow.recirculation_enabled`; its duration is `.recirculation_duration` (minutes) |
| `vacation_mode_on` (`shadow.schedule_holiday`) | `water_heater.shadow.schedule_holiday` |
| priority status | `water_heater.shadow.priority_status` |
| `outlet_temperature`, `inlet_temperature` | `water_heater.info.m02_outlet_temperature`, `.m08_inlet_temperature` |
| `water_flow_rate` (raw `m01_water_flow_rate_raw`) | **Changed:** `water_heater.info.flow_rate` is gal/min, raw × 0.1, as the app shows it; the raw value is `.m01_water_flow_rate_raw` |
| `operation_hours` (`info.operation_hours`) | the app shows combustion hours: `water_heater.info.combustion_hours` (`m03_combustion_hours_raw` × 100). `operation_hours` is still in `raw["info"]`. |
| `pump_hours` (raw `m19_pump_hours`) | **Changed:** `water_heater.info.pump_hours` is raw × 100 hours, as the app shows it; the raw value is `.m19_pump_hours` |
| `fan_current` (raw `m09_fan_current`) | **Changed:** `water_heater.info.fan_current` is raw × 10 mA, as the app shows it; the raw value is `.m09_fan_current` |
| `combustion_cycles`, `pump_cycles`, `fan_frequency` | `water_heater.info.m04_combustion_cycles`, `.m20_pump_cycles`, `.m05_fan_frequency` (as reported, as in the app) |
| `water_flow_control_position`, `bypass_servo_position` | `water_heater.info.m07_water_flow_control_position`, `.m12_bypass_servo_position` |
| `heat_exchanger_outlet_temperature`, `exhaust_temperature`, `outdoor_antifreeze_temperature` | `water_heater.info.m11_heat_exchanger_outlet_temperature`, `.m21_exhaust_temperature`, `.m17_outdoor_antifreeze_temperature`; also `.m15_indoor_antifreeze_temperature`, `.m14_internal_temperature`, `.internal_temperature` |
| `wifi_ssid`, `wifi_signal_strength` | `water_heater.info.wifi_ssid`, `.wifi_signal_strength` (dBm); also `.local_ip` |
| `last_known_state` (`activity.eventType`) | `water_heater.module.online`, as the app decides it: `connected`, with a thing name. The Module model is `water_heater.module.model` (`ModuleModel.RWM200` or `ModuleModel.CONTROL_R`). |
| `is_heating` (`info.domestic_combustion`), `wifi_channel_frequency`, `temperature_table` | not modelled: read `water_heater.raw["info"]` |
| `error_code`, `error_description` | `water_heater.info.alerts`: the current error, then the current warning, each an `Alert` with `kind`, `code` and `description`; see [Alerts](#alerts). The codes as sent are `.error_code` and `.warning_code`. |

A value of the wrong kind, such as `"hot"` where a number belongs, or a missing `id` or `thing_name`, raises `RinnaiApiError` rather than becoming wrong state. A field the library does not know is ignored and kept in `raw`.

**Diagnostics.** `water_heater.raw`, `water_heater.module.raw` and `account.raw` are the responses exactly as the cloud sent them. `raw` is left out of `repr` and equality. Redact them with the exported `SENSITIVE_KEYS` before showing them, in place of the integration's hand-written redaction:

```python
from homeassistant.components.diagnostics import async_redact_data
from aiorinnai import SENSITIVE_KEYS

async_redact_data(water_heater.raw, SENSITIVE_KEYS)
```

**Cloud lag.** The cloud may report the old value for a few minutes after a command; the app shows its own cached value for 5 minutes. The library caches nothing.

### Commands

Every command takes the `WaterHeater` snapshot, not a dict, and sends exactly the app's payload to the app's shadow URL (`PATCH https://prod.iotapi-rinnai.us/old/thing/{thing_name}/shadow`, the ID token as Bearer). It returns `None` and raises on failure: there is no `APIResponse` to check. Arguments are checked against what the app offers before anything is sent; a value it does not offer raises `RinnaiValidationError` (a `ValueError`), and is never rounded or clamped.

| 0.5.1 | 0.6.0 |
|---|---|
| `await api.device.set_temperature(dev, temp, unit=TemperatureUnit.FAHRENHEIT)`; any 100–140 °F | `await client.set_temperature(water_heater, temperature=120)`; one of `water_heater.temperature_options` |
| `set_temperature(dev, 49, TemperatureUnit.CELSIUS)`; any 38–60 °C, rounded | `client.set_temperature(water_heater, temperature=49, unit=TemperatureUnit.CELSIUS)`: one of the options as the app shows it in Celsius, `round((F - 32) * 5 / 9)`, so 49 °C sends 120 °F and 48 °C is refused |
| `await api.device.start_recirculation(dev, duration)`: sent the duration *as a string* with `set_recirculation_enabled: true`, a payload the app never sends; any 1–60 | `await client.start_recirculation(water_heater, duration=15)` sets the duration as the app does, then starts, in two PATCHes. `start_recirculation(water_heater)` starts with the duration already set, sending only the app's start payload. |
| none | `await client.set_recirculation_duration(water_heater, duration=15)`: the app's own duration command. **It also stops Recirculation**, as in the app. |
| `await api.device.stop_recirculation(dev)` | `await client.stop_recirculation(water_heater)` |
| `await api.device.enable_vacation_mode(dev)` | `await client.set_vacation_mode(water_heater, enabled=True)` |
| `await api.device.disable_vacation_mode(dev)` | `await client.set_vacation_mode(water_heater, enabled=False)`; as in the app, this also re-enables the Recirculation Schedules |
| `await api.device.turn_on(dev)`, `turn_off(dev)` | `await client.set_operation_enabled(water_heater, enabled=True)` or `False`. **Unverified:** the official app never sends this; keep it out of anything users rely on until the smoke script proves it against a real Account. That script is story 106, not yet written (slice 12). |
| `await api.device.do_maintenance_retrieval(dev)` | `await client.request_maintenance_retrieval(water_heater)`; fresh values arrive in `info` on a later read |
| none | `await client.set_timezone(water_heater, timezone=Timezone.CENTRAL)`: one of the app's 12 `Timezone`s, or its POSIX string |
| `TemperatureUnit.celsius_to_fahrenheit()`, `fahrenheit_to_celsius()` | gone: `TemperatureUnit` is now a `StrEnum` naming the unit of an argument; Home Assistant converts units itself |

**Allowed values for selectors.** Offer exactly these, and the commands will never refuse them:

- `water_heater.temperature_options`: the app's wheel in °F (98–110 in steps of 2, then 110–185 in steps of 5), limited to the shadow's `minimum_domestic_temperature`/`maximum_domestic_temperature`, or to 98–140 when the shadow reports none. When the limits leave no value (a minimum above the maximum, say), it is the whole wheel, as in the app, so it is never empty. Use its first and last values as the entity's `min_temp`/`max_temp`. A value between them, such as 121, is refused.
- `water_heater.recirculation_duration_options`: 5, 15, 30, 45, 60 on an RWM200; 5, 15, 30, 60, 120, 240, 360 on any other Module. The integration's default of 5 minutes is valid on both. While the Module is offline its model is unknown, so these are the Control-R durations, as in the app.
- `Timezone`: the app's 12 timezones.

Errors map as for reads: `RinnaiValidationError` → `ServiceValidationError`; `RinnaiAuthenticationError` → `ConfigEntryAuthFailed`, or start reauth; `RinnaiConnectionError` and `RinnaiApiError` → `HomeAssistantError`. A command answered 401 is refreshed and sent once more; a timeout is retried once, which is harmless, as every command sets state.

### Recirculation Schedules

New in 0.6.0; 0.5.1 had none. Each request is the app's, from its schedule screens (docs/reference/apk-5.1.1.md §4.1).

| Task | 0.6.0 |
|---|---|
| list | `water_heater.schedule`: a tuple of `RecirculationSchedule`, read with the Water Heater, or `None` when the cloud sends none. Each has `id`, `name`, `days` (a tuple of `Weekday`, Sunday first), `times` (a `TimeWindow` with `start` and `end`, `datetime.time`s to the minute), `active`, and `raw`. |
| create | `await client.create_recirculation_schedule(water_heater, name="Mornings", days=[Weekday.MONDAY, Weekday.FRIDAY], start=time(6, 0), end=time(8, 0))`; returns the new schedule |
| change | `await client.update_recirculation_schedule(water_heater, recirculation_schedule, end=time(9, 0))`: give only what changes; returns the schedule as saved. A schedule of another Water Heater raises `RinnaiValidationError`. |
| pause or resume | `await client.set_recirculation_schedule_active(recirculation_schedule, active=False)` |
| delete | `await client.delete_recirculation_schedule(recirculation_schedule)` |

- **Create and change also send a shadow command first**, as the app does: `schedule_enabled: true`, plus `set_recirculation_enabled: true` when the current time falls inside the window on one of its days. That starts Recirculation at once. Pass `now=dt_util.now()` so the check uses Home Assistant's timezone; the default is the machine's local clock, which in a container is often UTC. The schedule is saved only once the shadow command is accepted.
- **One window per schedule.** The app writes and reads one window per schedule, so the library does too. For two windows, create two schedules.
- **Allowed values.** A schedule needs a name of the characters the app's field allows (ASCII letters and digits, space, and `!?:;,.@#$%&^*()-+={}[]~|/_`), trimmed as the app trims it; at least one `Weekday`; and a start before its end, both wall-clock times on a minute of `water_heater.recirculation_schedule_minute_step` (15 on an RWM200, whose app offers only quarter hours; 1 otherwise). Anything else raises `RinnaiValidationError` before anything is sent. Offer times on that step in the time selector.
- **Reads can now fail on a schedule.** A schedule the library cannot read, or more schedules than one `GetDevice` returns (the app's query takes no page token for them), raises `RinnaiApiError` for the whole Water Heater, so none goes missing silently.
- **Retries.** A create carries an id the library makes, as the app does, so retrying a timed-out create can never make a second schedule. If the first attempt did land, the cloud should refuse the repeated id (unverified until the live tests), which raises `RinnaiApiError`; the next read shows the schedule.

### Alerts

New in 0.6.0; 0.5.1 had none beyond the raw `error_code`. Codes and descriptions are the app's (docs/reference/apk-5.1.1.md §6).

| Task | 0.6.0 |
|---|---|
| current Alerts | `water_heater.info.alerts`: a tuple of `Alert`, the error first, then the warning; empty when both codes are null or blank. Read with the Water Heater, so no extra request. |
| Alert History | `await client.get_alert_history(water_heater.id)`: a `list[AlertHistoryEntry]`, newest first. It reads one page of the app's `ErrorByDate` by default, as the app does: one request, with older entries on later pages left out. `max_pages=2` reads up to two pages, `max_pages=None` the whole history. |
| an entry | `entry.alert` (an `Alert`, or `None` when both codes are null, which the app lists as "N/A"; as in the app, a blank error code is an error with an empty `code`, even beside a warning), `entry.created_at` (the history's order) and `entry.updated_at` (the time the app shows), strings as the cloud sends them (ISO 8601 in UTC, unverified); `entry.raw` for the rest |
| what a code means | `alert.description`: the app's Alert History text, else the message of the app's matching board error code (which the app itself shows only on the Dealer's Product information screen); `None` for a code neither knows, with `alert.code` kept. `alert.kind` is `AlertKind.ERROR` or `AlertKind.WARNING`. |

- **Replace the integration's code table.** Drop `ERROR_CODE_DESCRIPTIONS` and its normalising: the library matches codes as the app does, trimmed but otherwise exact, so `"02"` is not `"2"`. A sensor's state can be `alert.code`, and its attribute `alert.description`.
- **Unverified:** that a blank current code means none (the app never reads the current codes; the fixtures send `""`). The live tests should confirm it.
- **Polling.** Alert History is not part of `get_water_heaters`; read it less often than the state, such as when `info.alerts` changes.
- Errors map as for reads; an empty `water_heater_id` raises `RinnaiValidationError` before anything is sent. An unknown id gives an empty history, not `RinnaiNotFoundError`: the cloud is expected to answer it as it answers a heater with no Alerts (unverified).

### Firmware Update

New in 0.6.0, and read-only. The library reports a Module's Firmware Update but cannot start one: app 5.1.1 hides the only button that starts a cloud Firmware Update, so no user can start one from the app's Water Heater screen (docs/reference/apk-5.1.1.md §2.4).

| Task | 0.6.0 |
|---|---|
| installed version | `water_heater.module.module_firmware_version` |
| update available | `water_heater.module.firmware_update_available`: `True` when an RWM200 reports `ota_upgrade`, as the app reads it; always `False` on another Module, and while the Module read is refused. It stays `True` while an update installs. |
| "latest" from the cloud | every `get_water_heater` and `get_water_heaters` sends the app's Module read again, so the flag is as current as the last poll; for an onboarded Module the app has no other check |

- **Update entity.** An update entity can show the installed version and whether an update is offered. It must not offer to install: the library has no method for that. It cannot show the latest version's number either, as nothing the library reads carries it (only the app's onboarding reads it, from S3).
- The flag is the cloud's raw `ota_upgrade`, also kept in `module.raw`.

### Renaming a Water Heater and editing the Account

New in 0.6.0; 0.5.1 had neither. Each sends the app's GraphQL mutation (docs/reference/apk-5.1.1.md §3.2) and returns `None`.

| Task | 0.6.0 |
|---|---|
| rename | `await client.rename_water_heater(water_heater, name="Garage")`: the name is trimmed, and must be ASCII letters, digits, spaces, `-` or `_`, as the app's field allows. Unlike the app's Edit screen, it sends no timezone; use `set_timezone` for that. |
| edit the Account's details | `await client.update_account(account, phone="3095550123")`, with `account` from `get_account()`: give only what changes (`firstname`, `lastname`, `street`, `city`, `state`, `country`, `zip_code`, `phone_country_code`, `phone`). It sends every field of the app's personal Save, the rest from `account`, and the email unchanged. |

- **Checks.** Every field is checked as the app checks it before anything is sent, including the fields not given: names of letters and `_@!#$%^&-,` (first at most 25, last at most 30), a 10-digit phone, and a zip in the US pattern when the country is `United States`, else the Canadian one. An Account the app's form would refuse, such as one with a 7-digit phone on record, needs the field given. Anything else raises `RinnaiValidationError`.
- **Country.** A stored `US` or `CA` is sent as `United States` or `Canada`, as the app's Save sends it.
- **Dealers.** `update_account` refuses an Account whose `roles` include `AccountRole.DEALER`; the app saves those another way.
- **Dealer Monitoring** is not offered: in app 5.1.1 only the Dealer sees and answers it.

### Account flows

New in 0.6.0; 0.5.1 had none. Each does what the app's own screen does (docs/reference/apk-5.1.1.md §1.6), returns `None`, and checks its arguments first as `sign_in` does: every email is trimmed and lowercased, every password held to the app's rule, and every code must be the six emailed digits. None signs in or changes the client's tokens.

| Task | 0.6.0 |
|---|---|
| create an Account | `await client.sign_up(email, password, firstname=..., lastname=..., street=..., city=..., state=..., country=..., zip_code=..., phone_country_code=..., phone=...)`: Cognito's `SignUp`, then the app's `CreateRinnaiUser` with the details and the `EndUser` role. The details are checked as for `update_account`. |
| confirm it with the emailed code | `await client.confirm_sign_up(email, code="123456")` |
| email the code again | `await client.resend_confirmation_code(email)` |
| start a forgotten-password reset | `await client.start_password_reset(email)`: as in the app, it first looks the Account's record up, and raises `RinnaiAccountNotFoundError` without asking Cognito when there is none. An Account whose email is unverified raises `RinnaiAccountNotConfirmedError`, as the app's reset screen reads Cognito's refusal. |
| finish it | `await client.finish_password_reset(email, code="123456", new_password=...)` |
| change the password, signed in | `await client.change_password(old_password=..., new_password=...)`: the new one must differ from the old. A wrong old password raises `RinnaiInvalidCredentialsError`. |

They raise the same errors as `sign_in` for the same Cognito codes. A wrong or expired code (`CodeMismatchException`, `ExpiredCodeException`), an email that already has an Account (`UsernameExistsException`) and a password Cognito refuses raise `RinnaiApiError` naming the code.

### Local control

New in the library: `RinnaiLocalClient` replaces the integration's own `custom_components/rinnai/local.py`, which can then be deleted. It talks to the Module's console on TCP port 9798, needs no Account, and keeps nothing between calls: each call opens its own connection, sends one command on it, and closes it. The official app has no LAN control (docs/reference/apk-5.1.1.md §2.5), so this follows `local.py`.

| `local.py` | 0.6.0 |
|---|---|
| `RinnaiLocalClient(host)` | `RinnaiLocalClient(host, *, port=9798, request_timeout=10.0)`; the timeout covers each console command, from connecting to the end of its reply, so `set_temperature`, which sends two, may take twice as long. A port outside 1–65535 raises `RinnaiValidationError`. |
| `await local.get_status()`: a `dict`, or `None` on any failure | `await local.get_status()`: a `LocalWaterHeater`, with `info` (`WaterHeaterInfo`) and `shadow` (`WaterHeaterShadow`) read from the same `list` reply, and every property in `raw`. It raises on failure. |
| `await local.get_sysinfo()`: a `dict`, or `None` | `await local.get_system_info()`: a `LocalSystemInfo`, with `version`, `firmware_version`, `serial_number`, `ayla_dsn`, `mac_address`, `local_ip`, `boot_flag`, `boot_timestamp` and `boot_date` (each may be `None`), and the JSON object as sent in `raw`. It raises `RinnaiApiError` for a reply with no `sysinfo` object. |
| `await local.test_connection()`: `True` or `False` | `await local.check_connection()`: returns `None`, or raises `RinnaiConnectionError` when nothing answers and `RinnaiApiError` when something other than the console does. In the config flow, show "cannot connect" for both. |
| `await local.set_temperature(120)` | `await local.set_temperature(status, temperature=120)`; one of `status.temperature_options`, or a Celsius option, as for the cloud. Sends `set_priority_status true` first, as the cloud command's payload does. |
| `await local.start_recirculation(5)` | `await local.start_recirculation(status, duration=5)`, or `start_recirculation(status)` to keep the duration set. With a duration it sets it first, as `set_recirculation_duration` does, and starts nothing if that fails. |
| none | `await local.set_recirculation_duration(status, duration=5)`: the duration, then Recirculation off, as the cloud command does. |
| `await local.stop_recirculation()` | `await local.stop_recirculation(status)` |
| `await local.enable_vacation_mode()`, `disable_vacation_mode()` | `await local.set_vacation_mode(status, enabled=True)` or `False`; off also sends `schedule_enabled true`, as the cloud command does |
| `await local.turn_on()`, `turn_off()` | `await local.set_operation_enabled(status, enabled=True)` or `False` |
| `await local.do_maintenance_retrieval()` | `await local.request_maintenance_retrieval(status)` |
| `True` or `False` from each command | `None`; a command the console does not confirm, naming the property and the value sent, raises `RinnaiApiError`, and nothing after it is sent |

Each command takes the `LocalWaterHeater` from `get_status`, as the cloud commands take a `WaterHeater`, and checks its arguments in the same way before anything is sent. `recirculation_duration_options` is always the Control-R set, 5, 15, 30, 60, 120, 240 and 360: the console lists no Module model.

**What changes in the data.**

- Numbers the console sends are read as strictly as the cloud's: `12.5` for a whole-number reading raises `RinnaiApiError`, where `local.py` made it a float.
- A `null` `set_domestic_temperature` stays `None`; `local.py` put `domestic_temperature` in its place.
- The `+` the console writes after many names (`schedule_enabled:+ true`) is dropped from every value, `raw` included; `local.py` dropped it only for `set_domestic_temperature` and `schedule_holiday`, so it read `schedule_enabled`, `timezone` and the rest as `"+"`. A quoted value keeps its spaces, where `local.py` kept only its first word.
- The console lists `heater_serial_number` and `model` as `null` (on the maintainer's Module), so `status.info.serial_number` and `status.info.model` may be `None`; the serial is in `get_system_info().serial_number`.
- `local.py`'s keys are `info` and `shadow` field names, so the entity code that read `_local_data[key]` reads the same field of `status.info` or `status.shadow`. Keys neither model has, such as `domestic_combustion`, `wifi_channel_frequency` or `temperature_table`, are in `status.raw`. There a number stays text (`"2412"`, where `local.py` gave `2412`), and `true`, `false` and `null` are `True`, `False` and `None`; convert what an entity needs. Redact `SENSITIVE_KEYS` from `raw` for diagnostics: `heater_serial_number`, `wifi_ssid`, `local_ip`, `ap_mac_addr` and `public_ip` from `list`, and `serial-number`, `ayla-dsn`, `mac-address`, `local-ip` and `uuid` from `sysinfo`, are among them. `serial_number` is no longer one: neither reply sends it.

**Errors.** Every failure raises the cloud client's categories, never `None` or `False`: `RinnaiConnectionError` when the console cannot be reached (a host that cannot be a host name included), resets before answering, closes without answering or takes longer than `request_timeout`; `RinnaiApiError` when it answers something unusable; `RinnaiValidationError` for an argument, before anything is sent. Messages name the Module's console, not its address. The hybrid mode's "any local failure falls back to cloud" can catch `RinnaiConnectionError` and `RinnaiApiError`; a `RinnaiValidationError` would fail on the cloud too.

**Timing, as in `local.py`.** The client waits up to 2 seconds for the console's greeting to begin, and until it ends (its `#   help for help` line, or half a second of quiet) before sending. A reply ends when the console closes the connection, confirms the set anywhere in what it sends, sends a whole `sysinfo` object, or is quiet for 2 seconds. So a `list` from a console that keeps the connection open takes 2 seconds longer than its reply, and `check_connection` 2 seconds more on a console that sends no greeting. A reset after part of a reply keeps that part, as `local.py` does.

**Unverified until tried on a real Module:** that the console accepts `set_priority_status`, which `local.py` never sent. The `list` and `sysinfo` replies and the confirmations of a number (`#? set 'set_domestic_temperature' to 130 (0x82)`) and a flag (`#? set 'schedule_enabled' to true`) are read from real captures, so `schedule_enabled`, which `local.py` never sent either, is accepted.

### Errors

Import every error from `aiorinnai`, never from a submodule. Every error derives from `RinnaiError`.

**Breaking now:** the 0.5.1 errors are gone, with the `API` that raised them. The integration's `from aiorinnai.errors import RequestError, UnknownError, PasswordChangeRequired, UserNotConfirmed, UserNotFound` (in `__init__.py`, `config_flow.py` and `device.py`), `from aiorinnai.api import API, Unauthenticated` and `from aiorinnai import API` all fail. Catch the errors in the right-hand column below instead. `aiorinnai.const` holds only the app's endpoints.

| 0.5.1 | 0.6.0 | Raise in Home Assistant |
|---|---|---|
| `Unauthenticated` (wrong password) | `RinnaiInvalidCredentialsError` (also for Cognito's `NotAuthorizedException` on refresh) | `ConfigEntryAuthFailed` (reauth); in the config flow, show "invalid auth" |
| `Unauthenticated` (refresh failed) | `RinnaiInvalidCredentialsError` | `ConfigEntryAuthFailed` |
| `UserNotFound` | `RinnaiAccountNotFoundError` | `ConfigEntryAuthFailed`; in the config flow, show "no such account" |
| `UserNotConfirmed` | `RinnaiAccountNotConfirmedError` | `ConfigEntryAuthFailed`; in the config flow, ask the user to confirm their email |
| `PasswordChangeRequired` | `RinnaiPasswordResetRequiredError` | `ConfigEntryAuthFailed`; in the config flow, ask the user to reset their password |
| `UnknownError` (a Cognito code the library does not know) | `RinnaiApiError` | `UpdateFailed`; in the config flow, show "unknown error" |
| `RequestError` (network, timeout, 5xx) | `RinnaiConnectionError` | `UpdateFailed` in the coordinator, `ConfigEntryNotReady` in setup, `HomeAssistantError` in a service |
| none (throttling surfaced as `UnknownError` or `RequestError`) | `RinnaiRateLimitError` (a `RinnaiConnectionError`) | as `RinnaiConnectionError` |
| `RequestError` (other 4xx), `{}` or `None` for a bad response, GraphQL `errors` sometimes ignored | `RinnaiApiError` | `UpdateFailed`, or `HomeAssistantError` in a service |
| `None` or an empty result for an unknown Water Heater or Account | `RinnaiNotFoundError` (a `RinnaiApiError`) | `UpdateFailed`; in the config flow, abort |
| `ValueError` for a bad argument | `RinnaiValidationError` (still a `ValueError`) | `ServiceValidationError` |
| `CloudError` (base of the Cognito errors) | `RinnaiAuthenticationError` covers the sign-in failures; there is no single replacement | |
| `UserExists` | `RinnaiApiError` from `sign_up`, naming `UsernameExistsException` | in a flow of your own, show "already registered" |
| `AWS_EXCEPTIONS` | removed: each Cognito code maps to its error | |

Catch the most specific class first. `RinnaiRateLimitError` is a `RinnaiConnectionError` and `RinnaiNotFoundError` is a `RinnaiApiError`.
