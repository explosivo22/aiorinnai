# Slice 5: temperature, Recirculation, Vacation Mode, on/off, Maintenance Retrieval and timezone commands

Status: resolved

Spec: [0001](../../0001-ground-up-rebuild.md), Delivery item 5.

Stories: 49–58, 67–71, 100, and 107 once `api.py` goes.

Read: apk-5.1.1.md §4 and §2.2; this spec's **Command payloads** and **Allowed values** (Implementation Decisions); CODING_STANDARDS.md §5.2.7 and §12.12.

*Landed.*
- `values.py` holds the app's tables: the temperature wheel, its 98–140 defaults, both duration tables and the 12 POSIX timezones (`Timezone`, a `StrEnum`), plus the checks. A check returns the table's own value, so `120.0` sends `120`, and anything else raises `RinnaiValidationError`; nothing is rounded. Celsius is accepted only as the app shows an option, `Math.round((F - 32) * 5 / 9)`, computed in integers. Every wheel value shows as a different Celsius value and none lands on a half, so each accepted Celsius value names exactly one °F option.
- `WaterHeater.temperature_options` filters the wheel by the shadow's limits, each defaulting on its own when null, and `recirculation_duration_options` follows `module.model`. While the Module is offline that is Control-R, as in the app.
- The client sends every command through one `_set_shadow`: `PATCH {SHADOW_API_URL}/thing/{thing_name}/shadow` on the one request path, with the thing name escaped. Any status below 400 is success and its body is ignored; the app treats any non-200 as failure, but the one request path does not tell 2xx and 3xx apart. The body goes as `json=`, so aiohttp adds `Content-Type: application/json`; the app sends none. Neither difference is known to matter, and the live tests should confirm that. A 401 gets its one refresh and resend; a 403 raises `RinnaiAuthenticationError`, as for any request that carries the Account's token.
- `start_recirculation(duration=...)` sends the app's duration command and then its start command. If the first fails, the second is not sent. Vacation Mode on sends `{"schedule_holiday": true}` alone (TimerFragment), as this spec's **Command payloads** says, not ScheduleFragment's variant, which also stops Recirculation.
- The 0.5.1 `API`, `Device`, `APIResponse`, its `TemperatureUnit` and its errors are gone, and so are `legacy_const.py`, `legacy_errors.py`, `types.py`, `tests/test_base.py` and every `LEGACY` list. Nothing raised the 0.5.1 errors any more. pycognito, boto3, botocore and attrs are no longer dependencies. `tests/test_integration_imports.py` records the integration's new breaks.
- Limits that leave no wheel value, such as a minimum above the maximum or limits in Celsius, offer the whole 98–185 wheel, as `updateTempWheelRange` does. The app's `TemperatureLimitsHelper` plays no part in the Control-R wheel (re-checked in the decompiled APK; apk-5.1.1.md §4). A limit the library cannot parse raises `RinnaiApiError`, as in slice 4 (story 47); there the app falls back to its default.
- CODING_STANDARDS.md §5.2.6 now says how the allowed values and the Celsius argument fit "no interpretation of data".
- **Left for later:** the README still documents the 0.5.1 `API`, against §15.4 (slice 12). The live tests and the smoke script that prove on/off and the new host are also slice 12.
