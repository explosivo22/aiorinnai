# Migrating the Home Assistant integration from aiorinnai 0.5.1 to 0.6.0

0.6.0 is a clean break with no compatibility shims (spec 0001). This guide maps everything the integration uses to its replacement. It is updated in the same commit as each change on the `rebuild` branch, so it always matches the branch.

## Requirements

- **Python 3.12 or later.** 0.5.1 supported 3.11. Home Assistant already requires a newer Python, so the integration needs no change.

## API changes

The 0.5.1 `API` and its `api.device` commands still work and still raise the 0.5.1 errors. Each later slice replaces part of them; this guide follows. **Breaking now:** `api.user` and `Device.get_info` are gone; read state through `RinnaiClient` instead (see [Reading state](#reading-state)).

### Client

`RinnaiClient` will replace `API`. So far it takes its options, signs in and reads state; its commands arrive slice by slice.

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
| `await api.async_login(email, password)` | `await client.sign_in(email, password)` |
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
| `await api.user.get_info()`, the Account with `devices.items` nested, or `None` | `await client.get_account()`, an `Account` (`id`, `email`, `name`, `firstname`, `lastname`, `roles`); `await client.get_water_heaters()` for the heaters. An Account with no record raises `RinnaiNotFoundError`. |
| `user_info["devices"]["items"]` | `await client.get_water_heaters()`: a `list[WaterHeater]`, every page followed. It runs the app's `GetUserByEmail`, `DeviceByUser`, then `GetDevice` and the Module read for each heater at once, so each snapshot is complete. One coordinator poll is this one call. |
| `await api.device.get_info(device_id)`, the raw response, or `{}` | `await client.get_water_heater(water_heater_id)`, a `WaterHeater`. An unknown id raises `RinnaiNotFoundError`; an empty one raises `RinnaiValidationError` before anything is sent. |
| `device_info["data"]["getDevice"]` | the `WaterHeater` itself; its `raw` is that dict, unchanged |
| `ShadowData`, `DeviceInfo`, `UserInfo` (`TypedDict`s), `User` | gone: `WaterHeaterShadow`, `WaterHeaterInfo`, `WaterHeater`, `Account` |

Each read also sends the app's Module read (`GET https://prod.iotapi-rinnai.us/old/shadow/serial/{id}`, with the ID token), which gives `water_heater.module`, a `ModuleStatus`. That is where online status and the Module model now come from. As in the app, a Module read the cloud refuses with any HTTP error status means the heater is offline: `module.online` is `False`, and the other heaters still read. While offline, `module.model` reads `CONTROL_R`, as the app shows it, so cache the last `RWM200` if the integration needs it then. A timeout or network failure still raises `RinnaiConnectionError`.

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
| `error_code` | `water_heater.raw["info"]["error_code"]` for now; **Alerts** arrive in a later slice |

A value of the wrong kind, such as `"hot"` where a number belongs, or a missing `id` or `thing_name`, raises `RinnaiApiError` rather than becoming wrong state. A field the library does not know is ignored and kept in `raw`.

**Diagnostics.** `water_heater.raw`, `water_heater.module.raw` and `account.raw` are the responses exactly as the cloud sent them. `raw` is left out of `repr` and equality. Redact them with the exported `SENSITIVE_KEYS` before showing them, in place of the integration's hand-written redaction:

```python
from homeassistant.components.diagnostics import async_redact_data
from aiorinnai import SENSITIVE_KEYS

async_redact_data(water_heater.raw, SENSITIVE_KEYS)
```

**Cloud lag.** The cloud may report the old value for a few minutes after a command; the app shows its own cached value for 5 minutes. The library caches nothing.

### Errors

Import every error from `aiorinnai`, never from a submodule. Every new error derives from `RinnaiError`, and so do the 0.5.1 errors while they remain.

**Breaking now:** `aiorinnai.errors` holds only the new errors, and `aiorinnai.const` only the app's endpoints. The integration's `from aiorinnai.errors import RequestError, UnknownError, …` in `__init__.py`, `config_flow.py` and `device.py` fails. Import the same names from `aiorinnai` instead; every 0.5.1 error is still exported there. `from aiorinnai.api import Unauthenticated` still works but should move too.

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
| `UserExists`, `AWS_EXCEPTIONS` | removed with the slices that replace their raisers (sign-up arrives with the account flows) | |

Catch the most specific class first. `RinnaiRateLimitError` is a `RinnaiConnectionError` and `RinnaiNotFoundError` is a `RinnaiApiError`.
