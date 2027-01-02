# Changelog

All notable changes to aiorinnai are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project follows [SimVer](https://simversion.github.io/) (`0.MAJOR.UPDATE`: breaking changes bump the middle number). Each release's GitHub release notes are its section of this file. Releases up to 0.5.1 are described only in [GitHub Releases](https://github.com/explosivo22/aiorinnai/releases).

## [Unreleased]

### Added

- `RinnaiClient`, the single client that replaces `API`. It takes an optional `aiohttp` session, which it never closes, and works as an async context manager.
- `RinnaiClient.sign_in(email, password)` signs in as the official app does: Cognito SRP through the app's current app client, with its secret hash, in pure asyncio over the supplied session. No boto3 or pycognito call is made.
- `RinnaiClient(tokens=..., on_tokens_updated=...)` stays signed in from saved tokens alone. It refreshes the ID token within 5 minutes of its expiry, one refresh at a time, and refreshes once more when a request is answered 401. The callback receives the new `Tokens` after every sign-in and refresh. Tokens from the old app client keep refreshing through it until the next sign-in.
- `RinnaiClient.tokens` and `RinnaiClient.account_id` (the Account's Cognito `sub`). `Tokens` and `TokensCallback` are exported.
- Each Cognito error code maps to its error: `NotAuthorizedException` to `RinnaiInvalidCredentialsError`, `UserNotFoundException`, `UserNotConfirmedException` and `PasswordResetRequiredException` to their own errors, throttling (including too many password attempts) to `RinnaiRateLimitError`, and any other code to `RinnaiApiError`.
- `RinnaiClient.get_account()`, `get_water_heaters()` and `get_water_heater(id)` read the Account and its Water Heaters with the app's own GraphQL operations, following every page, plus the app's Module read for online status and the Module model. As in the app, a Module read the cloud refuses means that Water Heater is offline. No Account record or an unknown Water Heater raises `RinnaiNotFoundError`; GraphQL errors and unreadable responses raise `RinnaiApiError`.
- Typed, frozen snapshots: `Account`, `WaterHeater`, `WaterHeaterInfo`, `WaterHeaterShadow` and `ModuleStatus`, with `AccountRole` and `ModuleModel` (RWM200 when `module_model` equals `RWM200`, ignoring case, as the app reads it). Flow, combustion hours, pump hours and fan current are scaled as the app scales them, and each keeps its raw value. Each snapshot keeps the cloud's response in `raw`, out of `repr` and equality.
- `SENSITIVE_KEYS`, the keys to redact from `raw` before showing it in diagnostics.
- Commands, each sending exactly the official app's payload to the app's shadow URL, with the ID token as Bearer: `set_temperature`, `start_recirculation`, `stop_recirculation`, `set_recirculation_duration` (which, as in the app, also stops Recirculation), `set_vacation_mode`, `request_maintenance_retrieval` and `set_timezone`. `set_operation_enabled` turns the Water Heater on or off; the official app never sends it, so it is unverified. Each takes a `WaterHeater`, returns `None` and raises on failure.
- Recirculation Schedules. `WaterHeater.schedule` holds them as `RecirculationSchedule`s, with `days` as `Weekday`s and `times` as a `TimeWindow`. `create_recirculation_schedule`, `update_recirculation_schedule`, `set_recirculation_schedule_active` and `delete_recirculation_schedule` send the app's requests: create and change send its shadow command first, which starts Recirculation when now is inside the window. Each checks what the app's screen checks, including quarter hours on an RWM200 (`WaterHeater.recirculation_schedule_minute_step`), and returns the schedule as saved.
- Alerts. `RinnaiClient.get_alert_history(water_heater_id)` reads a Water Heater's Alert History with the app's `ErrorByDate`, newest first, as `AlertHistoryEntry`s: one page by default, as the app reads it, or up to `max_pages` pages (`None` for all). `WaterHeaterInfo.alerts` gives the current error and warning, and `WaterHeaterInfo.error_code` and `.warning_code` the codes as sent. Each `Alert` has its `AlertKind`, its code and a description in the app's words, from its Alert History table or, failing that, its board error codes; a code neither knows has no description and keeps its code.
- `ModuleStatus.firmware_update_available`: whether the cloud offers the Module a Firmware Update, read as the app reads it (an RWM200 reporting `ota_upgrade`). Each Water Heater read refreshes it. The library cannot start a Firmware Update, because the official app 5.1.1 hides the button that starts a cloud one.
- `RinnaiClient.rename_water_heater(water_heater, name=...)` renames a Water Heater with the app's `UpdateDevice`, and `RinnaiClient.update_account(account, ...)` changes the Account's details with the app's `UpdateRinnaiUser`, sending every field of the app's personal Save after the app's checks. `Account` now has `street`, `city`, `state`, `zip`, `country`, `phone_country_code` and `phone`. Dealer Monitoring is not offered: in the official app 5.1.1 only the Dealer manages it.
- Account flows, as the official app runs them: `RinnaiClient.sign_up` (Cognito's `SignUp`, then the app's `CreateRinnaiUser` with the Account's details), `confirm_sign_up`, `resend_confirmation_code`, `start_password_reset` (which first looks the Account's record up, as the app does, and raises `RinnaiAccountNotConfirmedError` for an Account whose email is unverified), `finish_password_reset` and `change_password`. Each checks its email, password and code as the app does before anything is sent, and raises the same errors as `sign_in` for the same Cognito codes.
- `WaterHeater.temperature_options` and `WaterHeater.recirculation_duration_options`: the values the app offers for that Water Heater and its Module. A command given any other value raises `RinnaiValidationError` before anything is sent; nothing is rounded or clamped. A Celsius temperature is accepted when it is one of the options as the app shows it in Celsius.
- `Timezone`, the app's 12 timezones as POSIX strings.
- `RinnaiLocalClient`, which controls a Water Heater over the LAN through its Module's console on port 9798, without the cloud or an Account. `get_status()` returns a `LocalWaterHeater` holding the same `WaterHeaterInfo` and `WaterHeaterShadow` models the cloud fills, `get_system_info()` a `LocalSystemInfo` with typed fields (serial, firmware, addresses, boot time), and `check_connection()` tests the host. Its commands have the cloud client's names and checks and take the `LocalWaterHeater`; the console must confirm each set with the value sent, and failures raise the cloud client's errors, a malformed host included. `SENSITIVE_KEYS` covers the console's serial numbers, ids and addresses too. Values are read as the real console writes them, `name:+ value` included.
- A new error tree. `RinnaiAuthenticationError` (with `RinnaiInvalidCredentialsError`, `RinnaiAccountNotFoundError`, `RinnaiAccountNotConfirmedError` and `RinnaiPasswordResetRequiredError`), `RinnaiConnectionError` (with `RinnaiRateLimitError`), `RinnaiApiError` (with `RinnaiNotFoundError`) and `RinnaiValidationError` all derive from `RinnaiError`.

### Changed

- **Breaking:** Python 3.12 or later is required.
- **Breaking:** the 0.5.1 constants are no longer in `aiorinnai.const`.
- `TemperatureUnit` is now a `StrEnum` with the same values, naming the unit of a command's argument.
- mashumaro is now a dependency. pycognito, boto3, botocore and attrs no longer are: the runtime dependencies are aiohttp and mashumaro only.
- The package is built with hatchling. The source distribution now includes the tests.
- `RinnaiError` is now the base of the new error tree.
- `RinnaiClient.sign_in` checks the email and password as the app's login screen does, before anything is sent: the email is trimmed and lowercased and must be an email address, and the password, trimmed, must be 8 to 30 ASCII letters, digits or `!@#$%^&*()-_=+.:;,?~|[]{}/` with at least one digit. Any other raises `RinnaiValidationError`.

### Removed

- **Breaking:** `api.user`, `User`, `Device.get_info` and the `UserInfo`, `DeviceInfo` and `ShadowData` types. Use `RinnaiClient`'s reads and models instead.
- **Breaking:** the 0.5.1 `API`, `Device` and `APIResponse`, and the 0.5.1 errors (`CloudError`, `Unauthenticated`, `RequestError`, `UnknownError`, `UserExists`, `UserNotFound`, `UserNotConfirmed`, `PasswordChangeRequired` and `AWS_EXCEPTIONS`). Use `RinnaiClient` and the `Rinnai*Error` tree; MIGRATION.md maps each one.
- **Breaking:** `TemperatureUnit.celsius_to_fahrenheit` and `fahrenheit_to_celsius`.
- The `setup.py` shim. Install with a PEP 517 front end such as pip.

[Unreleased]: https://github.com/explosivo22/aiorinnai/compare/0.5.1...HEAD
