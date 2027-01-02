# Spec 0001: Ground-up rebuild of aiorinnai (0.6.0)

Status: ready-for-agent

- **Branch:** `rebuild`
- **Tracked:** locally; no GitHub issues. User stories are ticked off here as slices land. Each slice is a ticket in `0001-ground-up-rebuild/issues/`, with its reading list and, once it lands, its notes and decisions.
- **Reference:** the official Rinnai Central Android app, 5.1.1 (build 358), is the source of truth for every endpoint, payload, allowed value and auth flow. Its decompiled findings are committed under the repo's reference docs. Vocabulary follows `GLOSSARY.md`, rules follow `CODING_STANDARDS.md`, and decisions follow `docs/adr/`.

## Problem Statement

People who automate a Rinnai tankless **Water Heater**, above all the Home Assistant integration, depend on aiorinnai to talk to the Rinnai Control-R cloud. Version 0.5.1 has drifted from the official app, and it behaves in ways an integration cannot trust:

- It signs in through a Cognito app client the official app no longer uses, sends commands to a host the app no longer uses, and sends some commands with payloads the app never sends. Setting the **Recirculation** duration is one of them.
- It accepts temperatures and durations the app would never offer, and rejects some the app does offer.
- It runs blocking boto3/pycognito calls on worker threads, ignores its own timeout when Home Assistant passes in a session, and sends a token check to the executor before every request.
- It sometimes drops failures silently, returning `{}`, `None` or a `success=False` object instead of raising, so the integration cannot tell a wrong password from an outage from a bad response.
- The integration has to store the user's password to stay signed in.
- Many things the app can do are missing: **Recirculation Schedules**, **Alert History**, **Firmware Update**, connection status, timezone, renaming a **Water Heater**, **Account** profile, **Dealer Monitoring**, and the app's account flows (sign-up, password reset, password change).
- Local network control lives inside the integration instead of the library.

## Solution

A clean, ground-up rewrite released as 0.6.0. It is a deliberate breaking change with no compatibility shims, and it ships a migration guide for the integration.

- **One client.** A single async client works over a caller-supplied HTTP session. It signs in exactly the way the official app does, keeps itself signed in from saved tokens alone, and tells the caller whenever its tokens change so they can be saved.
- **Readable state.** Every **Water Heater** is a typed, read-only snapshot. It keeps the original cloud response for diagnostics and offers properties that apply the app's own unit scaling.
- **Commands.** Every command the app sends for Control-R heaters exists, sends the app's exact payload, accepts only the values the app would offer (and publishes those values), and raises a specific, categorised error on any failure. Nothing fails silently.
- **Local control.** A local network client gives the same commands and the same error categories without the cloud.

## User Stories

### Signing in and staying signed in

1. As an integration developer, I want to sign in with an **Account**'s email and password, so that I can get tokens for that **Account**. ✅ slice 3
2. As an integration developer, I want sign-in to use the same Cognito flow, app client and secret hash as the official app, so that it keeps working as long as the app does. ✅ slice 3
3. As an integration developer, I want sign-in to make no blocking calls on the event loop, so that Home Assistant raises no blocking-call warnings and stays responsive. ✅ slice 3 (the SRP maths takes about 40 ms of CPU per sign-in, with no I/O)
4. As an integration developer, I want sign-in to go through the HTTP session I supply, so that it uses Home Assistant's shared session, proxy and SSL settings. ✅ slice 3
5. As an integration developer, I want to create a client from saved tokens alone, so that Home Assistant never stores the user's password. ✅ slice 3
6. As an integration developer, I want the client to refresh tokens on its own before they expire, so that I never manage expiry. ✅ slice 3 (tested on the auth module over the real transport, and through the reads in slice 4)
7. As an integration developer, I want one callback each time tokens change, so that I can save them to the config entry right away. ✅ slice 3
8. As an integration developer, I want overlapping requests to trigger only one token refresh, so that parallel polls don't race or waste refresh calls. ✅ slice 3 (tested on the auth module over the real transport, and through the reads in slice 4)
9. As an existing Home Assistant user, I want tokens issued by the old app client to keep refreshing, so that upgrading doesn't force me to sign in again. ✅ slice 3 (tested on the auth module over the real transport, and through the reads in slice 4)
10. As an existing Home Assistant user, I want my next sign-in to move me to the current app client, so that I stop depending on the old one. ✅ slice 3
11. As an integration developer, I want a wrong password to raise an invalid-credentials error, so that I can start Home Assistant's reauth flow. ✅ slice 3
12. As an integration developer, I want an expired or revoked refresh token to raise the same invalid-credentials error, so that the integration asks the user to sign in again. ✅ slice 3 (tested on the auth module over the real transport, and through the reads in slice 4)
13. As an integration developer, I want an unknown email to raise an account-not-found error, so that I can show "no such account". ✅ slice 3
14. As an integration developer, I want an unconfirmed **Account** to raise an account-not-confirmed error, so that I can tell the user to confirm their email. ✅ slice 3
15. As an integration developer, I want a forced password reset to raise a password-reset-required error, so that I can tell the user what to do. ✅ slice 3 (`PasswordResetRequiredException` and the `NEW_PASSWORD_REQUIRED` challenge)
16. As an integration developer, I want throttling by Cognito to raise a rate-limit error, so that I can retry later instead of starting reauth. ✅ slice 3
17. As an integration developer, I want a request rejected with 401 to be retried once with a fresh token, so that a token that expires between checks doesn't fail a poll. ✅ slice 3 (tested on the auth module over the real transport, and through the reads in slice 4)
18. As an integration developer, I want read-only access to the current tokens, so that I can inspect them in tests and diagnostics. ✅ slice 3
19. As an integration developer, I want a stable **Account** id, so that I can use it as the config entry's unique id and check that reauth signs into the same **Account**. ✅ slice 3 (the ID token's `sub`)

### Account flows (parity with the app)

20. As a library user, I want to sign up a new **Account**, so that I can do everything the app's registration does. ✅ slice 10
21. As a library user, I want to confirm a sign-up with the emailed code, so that a new **Account** can sign in. ✅ slice 10
22. As a library user, I want to resend the confirmation code, so that I can recover from a lost email. ✅ slice 10
23. As a library user, I want to start a forgotten-password reset, so that I can recover an **Account**. ✅ slice 10
24. As a library user, I want to finish the reset with the code and a new password, so that I can sign in again. ✅ slice 10
25. As a signed-in library user, I want to change my password, so that I can rotate it without the app. ✅ slice 10
26. As a library user, I want each account flow to raise the same categorised errors as sign-in, so that I handle them the same way. ✅ slice 10

### Reading Account and Water Heater state

27. As an integration developer, I want to fetch the signed-in **Account**, so that I can show its name and use its id. ✅ slice 4
28. As an integration developer, I want to fetch all of the **Account**'s **Water Heaters** in one call, so that one coordinator poll updates every heater. ✅ slice 4 (`get_water_heaters`: `DeviceByUser` for the list, then `GetDevice` and the Module read per heater, so a heater reads the same whichever way it is fetched)
29. As an integration developer, I want results that span several pages to be followed to the end, so that no **Water Heater** or **Recirculation Schedule** goes missing. ✅ slice 4 (for the Account and its Water Heaters); slice 6 (`GetDevice` takes no page token for its schedules, so a second page raises `RinnaiApiError` rather than going missing)
30. As an integration developer, I want to fetch one **Water Heater** by id, so that I can refresh it after a command. ✅ slice 4
31. As an integration developer, I want an unknown **Water Heater** id to raise a not-found error, so that I don't treat a missing heater as an empty one. ✅ slice 4
32. As an integration developer, I want an **Account** with no cloud record after sign-in to raise a not-found error, so that the problem shows instead of being hidden. ✅ slice 4
33. As an integration developer, I want each **Water Heater** as a typed, read-only snapshot, so that I can compare snapshots and skip updates when nothing changed. ✅ slice 4
34. As an integration developer, I want each snapshot to keep the original cloud response, so that diagnostics can show exactly what the cloud sent. ✅ slice 4 (`raw`, out of `repr` and equality; `module.raw` for the Module read)
35. As an integration developer, I want a documented list of sensitive keys in that response, so that diagnostics can redact them. ✅ slice 4 (`SENSITIVE_KEYS`; the README lists them in slice 12)
36. As an integration developer, I want the set-point, inlet and outlet temperatures, so that I can show water temperatures. ✅ slice 4
37. As an integration developer, I want flow rate in gallons per minute, scaled the way the app scales it, so that the value matches the app. ✅ slice 4
38. As an integration developer, I want combustion hours, combustion cycles, pump hours, pump cycles, fan current and fan frequency, scaled as the app scales them, so that maintenance sensors match the app. ✅ slice 4
39. As an integration developer, I want the other heater readings the app shows (heat-exchanger outlet, bypass servo, flow control position, exhaust, antifreeze and internal temperatures), so that advanced diagnostics are available. ✅ slice 4
40. As an integration developer, I want the raw value behind every scaled property, so that I can check the scaling. ✅ slice 4
41. As an integration developer, I want Recirculation state, **Recirculation** duration, **Vacation Mode**, priority status and operation state, so that switches and selectors show the true state. ✅ slice 4
42. As an integration developer, I want the **Module**'s WiFi network, signal strength, local IP and firmware version, so that I can show connectivity diagnostics. ✅ slice 4
43. As an integration developer, I want the model, serial number, heater and **Module** firmware versions, so that I can fill in Home Assistant's device registry. ✅ slice 4
44. As an integration developer, I want each **Water Heater**'s online status from the cloud, so that I can mark entities unavailable when it is offline. ✅ slice 4 (`module.online`, from the app's shadow-by-serial read, as the app decides it: a refused read is offline)
45. As an integration developer, I want the **Module** model (RWM200 or older Control-R), so that the right options and features are offered. ✅ slice 4 (`module.model`, classified as the app does)
46. As an integration developer, I want unknown enum values to come through as an explicit "unknown" with the raw value kept, so that new cloud values neither crash parsing nor get lost. ✅ slice 4 (`AccountRole`, the first enum the reads parse)
47. As an integration developer, I want a response that lacks a field the library needs, or cannot be parsed, to raise an API error, so that bad data never turns into wrong state. ✅ slice 4
48. As an integration developer, I want GraphQL errors in any response to raise an API error that carries the cloud's message, so that every query fails the same way. ✅ slice 2 (the check is in the one GraphQL path; tested through the reads in slice 4)

### Temperature

49. As an integration developer, I want to set the **Water Heater**'s temperature, sending exactly the app's payload, so that it behaves as in the app. ✅ slice 5
50. As an integration developer, I want the list of temperatures the app would offer for this heater (98–110 °F in steps of 2, 110–185 °F in steps of 5, limited to the heater's own min/max, defaulting to 98–140), so that a selector shows only valid choices. ✅ slice 5 (`WaterHeater.temperature_options`)
51. As an integration developer, I want to give a temperature in Celsius and have it converted to Fahrenheit and checked against the same allowed values, so that metric users are supported. ✅ slice 5 (a Celsius value must be an option as the app shows it, `round((F - 32) * 5 / 9)`)
52. As an integration developer, I want a temperature outside the allowed values to raise a validation error before anything is sent, so that the service call fails clearly. ✅ slice 5

### Recirculation

53. As an integration developer, I want to start **Recirculation**, sending only the app's start payload, so that it behaves as in the app. ✅ slice 5
54. As an integration developer, I want to start **Recirculation** with a duration in one call, so that I keep the convenience 0.5.1 gave me. ✅ slice 5 (the app's duration command, then its start command)
55. As an integration developer, I want to stop **Recirculation**, so that I can end it early. ✅ slice 5
56. As an integration developer, I want to set the **Recirculation** duration as its own command, with the app's payload, so that it matches the app. I also need to know that this stops **Recirculation**. ✅ slice 5
57. As an integration developer, I want the allowed durations for this **Module** (5/15/30/45/60 minutes for RWM200, 5/15/30/60/120/240/360 otherwise), so that a selector offers only valid choices. ✅ slice 5 (`WaterHeater.recirculation_duration_options`)
58. As an integration developer, I want a duration outside the allowed values to raise a validation error before anything is sent, so that the service call fails clearly. ✅ slice 5

### Recirculation Schedules

59. As an integration developer, I want to list a **Water Heater**'s **Recirculation Schedules**, so that I can show them. ✅ slice 6 (`WaterHeater.schedule`, read with the Water Heater, as the app reads it)
60. As an integration developer, I want each **Recirculation Schedule** typed with its name, days, time windows and active flag, so that I don't parse the cloud's string format. ✅ slice 6 (`RecirculationSchedule`: `days` as `Weekday`s, `times` as a `TimeWindow`; the app writes and reads one window)
61. As an integration developer, I want to create a **Recirculation Schedule** from days and time windows, encoded exactly as the app encodes them, so that the app shows it correctly. ✅ slice 6
62. As an integration developer, I want creating a **Recirculation Schedule** to also send the shadow commands the app sends afterwards, including starting **Recirculation** when the current time is inside a window, so that the heater acts as it would after using the app. ✅ slice 6 (the app sends them before the mutation, not after; `now` picks the clock)
63. As an integration developer, I want to update a **Recirculation Schedule**, so that I can change its days, times or name. ✅ slice 6
64. As an integration developer, I want to make a **Recirculation Schedule** active or inactive, so that I can pause it without deleting it. ✅ slice 6
65. As an integration developer, I want to delete a **Recirculation Schedule**, so that I can remove it. ✅ slice 6
66. As an integration developer, I want invalid days or time windows to raise a validation error before anything is sent, so that bad schedules never reach the cloud. ✅ slice 6

### Vacation Mode, operation, maintenance and timezone

67. As an integration developer, I want to turn **Vacation Mode** on and off with the app's exact payloads, so that it behaves as in the app. ✅ slice 5 (on sends the holiday flag alone, as the app's TimerFragment does)
68. As an integration developer, I want to turn the **Water Heater** on and off, documented as a command the official app doesn't send, so that I keep the 0.5.1 feature while knowing its risk. ✅ slice 5 (`set_operation_enabled`)
69. As an integration developer, I want to request a **Maintenance Retrieval**, so that the next read has fresh diagnostic values, as the app's status screen does. ✅ slice 5 (`request_maintenance_retrieval`)
70. As an integration developer, I want to set the **Water Heater**'s timezone from the app's list, so that schedules run at the right local time. ✅ slice 5 (`Timezone`)
71. As an integration developer, I want a timezone outside that list to raise a validation error, so that the heater never gets a timezone it can't use. ✅ slice 5

### Alerts

72. As an integration developer, I want a **Water Heater**'s **Alert History**, newest first, so that I can show recent faults. ✅ slice 7 (`get_alert_history`: the app's `ErrorByDate`, `sortDirection: DESC`; one page by default, as the app reads it, more with `max_pages`)
73. As an integration developer, I want each **Alert** to say whether it is an error or a warning, with its code and time, so that I can raise the right notification. ✅ slice 7 (`AlertHistoryEntry.alert` is an `Alert` with its `AlertKind` and code; the entry has `created_at` and `updated_at`)
74. As an integration developer, I want the app's description for every Control-R **Alert** code, so that users see "Ignition failure" rather than "11". ✅ slice 7 (`Alert.description`, from `Common.allAlertDescription`)
75. As an integration developer, I want the descriptions for the board error codes too, so that codes the cloud reports are always explained. ✅ slice 7 (from `board_error_codes.json`, for codes the Control-R table lacks)
76. As an integration developer, I want an unknown **Alert** code to come back as unknown with its code kept, so that new codes never crash anything. ✅ slice 7 (`description` is None; `code` is kept)
77. As an integration developer, I want the **Water Heater**'s current error and warning codes as **Alerts**, so that a problem sensor shows the active fault. ✅ slice 7 (`WaterHeaterInfo.alerts`)

### Firmware Update

78. As an integration developer, I want to know a **Module**'s installed firmware version and whether a **Firmware Update** is available, so that I can drive Home Assistant's update entity. ✅ slice 8 (`module.module_firmware_version`, and `module.firmware_update_available` as the app decides it)
79. As an integration developer, I want to ask the cloud for the latest firmware, as the app does, so that "available" is current. ✅ slice 8 (for an onboarded Module the app has no other check: "available" comes from the Module read, which every Water Heater read sends again)
80. As an integration developer, I want to start a **Firmware Update** through a deliberately named method, so that it can't be triggered by accident. **Deferred** (slice 8): app 5.1.1 hides the only button that starts one, so the library has no such method; see slice 8.
81. As an integration developer, I want starting a **Firmware Update** on a **Module** that isn't an RWM200, or that has none available, to raise a validation error, so that the library won't try an install the app wouldn't offer. **Deferred** with story 80.

### Water Heater, Account and Dealer management

82. As an integration developer, I want to rename a **Water Heater**, so that its name matches the app. ✅ slice 9 (`rename_water_heater` sends the name only, not the timezone the app's Edit screen resends; see slice 9)
83. As a library user, I want to update my **Account** profile fields the app lets me edit, so that I have parity with the app. ✅ slice 9 (`update_account`, the app's personal Save; a Dealer's Account is refused, and the picker fields are checked only as present)
84. As a library user, I want to see pending **Dealer Monitoring** requests for my **Water Heaters**, so that I know who asks to watch them. **Deferred** (slice 9): in app 5.1.1 only a Dealer's Account sees requests, and no screen of an owner's reads them; see slice 9.
85. As a library user, I want to accept, decline or cancel **Dealer Monitoring**, so that I control who watches my **Water Heater**. **Deferred** with story 84: the app sends every one of these as the Dealer.

### Local network control

86. As an integration developer, I want a local client that talks to a **Water Heater** over the LAN without the cloud, so that control works when the internet is down. ✅ slice 11 (`RinnaiLocalClient`)
87. As an integration developer, I want the local client to give status and system info as the same kind of typed models, so that entities don't care which path filled them. **Partly** (slice 11): met for status (`LocalWaterHeater` holds `WaterHeaterInfo` and `WaterHeaterShadow`); system info is raw only until a real reply is captured (`LocalSystemInfo`, see slice 11)
88. As an integration developer, I want the local client to offer the same commands (temperature, **Recirculation**, **Vacation Mode**, on/off, **Maintenance Retrieval**), with the same names and validation, so that switching paths is trivial. ✅ slice 11 (the commands take the `LocalWaterHeater` and send the cloud client's settings; see slice 11)
89. As an integration developer, I want local failures to raise the same error categories (connection, API, validation), so that error handling is shared. ✅ slice 11
90. As an integration developer, I want a quick local connection test, so that a config flow can check the host. ✅ slice 11 (`check_connection`)

### Transport behaviour

91. As an integration developer, I want every request to have its own timeout (10 s by default, as the app uses), even on a session I supplied, so that a hung request never blocks a poll. ✅ slice 2 (tested at the transport, and through the reads in slice 4)
92. As an integration developer, I want connection errors retried once by default, configurable, and HTTP error responses never retried, so that the library doesn't pile its retries on top of Home Assistant's. ✅ slice 2 (tested at the transport, and through the reads in slice 4)
93. As an integration developer, I want timeouts, DNS failures, refused connections and 5xx responses to raise a connection error, so that Home Assistant marks the update failed and retries later. ✅ slice 2 (tested at the transport, and through the reads in slice 4)
94. As an integration developer, I want other 4xx responses and malformed bodies to raise an API error, so that I can tell bugs from outages. ✅ slice 2 (tested at the transport, and through the reads in slice 4)
95. As an integration developer, I want no raw aiohttp, asyncio, JSON or parsing exception to ever reach me, so that I only catch the library's errors. ✅ slice 2 (for the HTTP request path), slice 3 (Cognito), slice 4 (model parsing)
96. As an integration developer, I want the library never to close a session I supplied, so that Home Assistant's shared session survives. ✅ slice 2
97. As a script author, I want the client to work as an async context manager with its own session when I supply none, so that quick scripts stay short. ✅ slice 2 (creating and closing its own session is tested at the transport, and through the reads in slice 4)
98. As an integration developer, I want an honest library user agent, so that Rinnai can see the traffic is from aiorinnai. ✅ slice 2
99. As a user who pastes logs into public issues, I want no password, token, secret hash or Authorization header in any log line, repr or error message, so that my **Account** stays safe. ✅ slice 3 for sign-in and refresh, slice 4 for the reads (later request paths add their own tests)
100. As an integration developer, I want to know the cloud may show the old value for a few minutes after a command, so that I can show the new state optimistically. The library itself caches nothing. ✅ slice 5 (in each command's docstring and MIGRATION.md)

### Maintainers and contributors

101. As the integration maintainer, I want a migration guide mapping every 0.5.1 call the integration uses to its 0.6.0 replacement, so that I can port the integration without reading the diff.
102. As the integration maintainer, I want the guide to map each library error to the Home Assistant exception it should become, so that reauth, retry and service errors are correct.
103. As the integration maintainer, I want the guide to explain moving the config entry from a stored password to tokens only, so that existing users migrate cleanly.
104. As the integration maintainer, I want the guide to list the new features and options I can expose as entities, so that the integration can reach parity with the app.
105. As the integration maintainer, I want the guide updated in the same commit as each change, so that it always matches the branch.
106. As the library maintainer, I want a smoke script that reads credentials from environment variables and exercises sign-in, reads and a harmless command against my real **Account**, so that I can confirm the new app client, the new host and on/off before release.
107. As the library maintainer, I want only boto3-free, pycognito-free runtime dependencies, so that installs are small and Home Assistant's dependency rules are met. ✅ slice 5
108. As a contributor or coding agent, I want the agent guidance, the README and the coding standards to describe the rewritten library, so that guidance matches the code.
109. As the library maintainer, I want IDE state, the setup.py shim, the duplicate pytest config and stray build output removed, so that the repo holds only what it needs. ✅ slice 1
110. As the library maintainer, I want CI to type-check strictly, lint, test on Python 3.12–3.14 at 100 % line and branch coverage, and confirm the built wheel contains the typing marker, so that quality can't regress. ✅ slice 1 (the 0.5.1 files were exempt through `LEGACY` lists until slice 5 removed them)
111. As the library maintainer, I want every internal module tested directly as well as through the public API, so that a failing test names the module that broke.
112. As the library maintainer, I want opt-in live tests against my real **Account**, so that the whole library is proven against the real cloud, not only against fixtures.
113. As the library maintainer, I want a test that fails when a GraphQL document drifts from the app's, so that the library can't silently fall behind the APK again.

## Implementation Decisions

- **Clean break, 0.6.0.** No shims for the 0.5.1 API. The version bump is recommended to the maintainer, never made by an agent (CODING_STANDARDS.md §15.2). The Python floor rises to 3.12. The build backend becomes hatchling, configured only in pyproject.
- **One client.** A single client class is the whole cloud surface. It is built with an optional HTTP session, optional saved tokens, an optional token-updated callback, a per-request timeout (default 10 s) and a connection-retry count (default 1), all keyword-only. The `api.device` / `api.user` handlers are gone.
- **Methods take Water Heater snapshots.** Commands take the snapshot (or its id where only the id is needed), raise on failure and return nothing. Queries return models or raise. The exception is a mutation whose response the caller needs: creating, changing or pausing a **Recirculation Schedule** returns the schedule as the cloud saved it, because a new schedule's id comes only in that response. Method names follow the glossary: Maintenance Retrieval, Vacation Mode, Recirculation Schedule, Alert History, Firmware Update, Dealer Monitoring.
- **Modules.** These are deep modules, each with a small interface:
  - **Auth:** in-house async SRP, refresh and the account flows (ADR 0001).
  - **Transport:** the one request path. It adds the timeout, retry, 401 refresh-and-retry, status mapping, GraphQL error check and body parsing.
  - **GraphQL documents:** the app's operations, with their selection sets copied from APK 5.1.1. The only change is dropping fields that carry third-party secrets nothing uses (SmartThings tokens, OAuth callback values).
  - **Models.**
  - **Values and validation:** allowed temperatures, durations, timezones, schedule encoding and the Celsius conversion.
  - **Alert catalogue:** code to description, for both tables.
  - **Errors.**
  - **Local client.**
  - **Public package namespace.** Exactly what consumers import; `__all__` stays in sync.
- **Auth contract.**
  - Sign-in uses Cognito USER_SRP_AUTH with the current app client and its secret hash.
  - Refresh uses REFRESH_TOKEN_AUTH and keeps the old refresh token when none comes back. It runs when the ID token is within 5 minutes of its `exp`, read from the JWT itself, behind one lock.
  - The saved tokens contain the ID, access and refresh tokens, the expiry, the Cognito username needed for the secret hash, and the app client ID that issued them. Tokens from the old client refresh through the old client (ADR 0002).
  - The token-updated callback fires after every sign-in and refresh, with a JSON-serialisable tokens value.
- **Endpoints, copied exactly from the APK.**
  - GraphQL goes to the AppSync URL with only the API key header.
  - Shadow commands use PATCH on the `prod.iotapi-rinnai.us/old` thing-shadow path, with a JSON body and the ID token as Bearer.
  - Connection and firmware status come from the shadow-by-serial GET.
  - Firmware Update is status only: the shadow-by-serial GET's `ota_upgrade`, read as the app reads it. Neither firmware POST is sent (slice 8).
  - Renaming sends `UpdateDevice` with the id and name only, and the Account profile `UpdateRinnaiUser` with the personal Save's eleven fields. No `MonitorByDealer` or `UpdateDealerMonitoring` is sent (slice 9).
  - The account flows send Cognito's `SignUp`, `ConfirmSignUp`, `ResendConfirmationCode`, `ForgotPassword`, `ConfirmForgotPassword` and `ChangePassword` as the app's SDK does, sign-up then the app's `CreateRinnaiUser`, and a reset first the app's `GetUserByEmail` lookup. Every flow, sign-in included, checks the email, password and code as the app does before any I/O (slice 10).
  - The user agent is `aiorinnai/<version>`.
- **Command payloads** are the app's, one to one:
  - **Temperature:** priority status plus the domestic temperature in °F.
  - **Start or stop Recirculation:** the enabled flag only.
  - **Recirculation duration:** the duration as a number plus enabled = false.
  - **Vacation Mode on:** the holiday flag. **Off:** holiday off plus schedule enabled.
  - **Before saving a created or edited Recirculation Schedule:** schedule enabled, plus recirculation enabled when now is inside its window. The mutation follows only once this is accepted.
  - **Maintenance Retrieval:** its flag.
  - **Timezone:** a POSIX string from the app's 12-entry list.
  - **On/off:** the operation-enabled flag, documented as unverified.
- **Allowed values** live in one place and are exposed on the snapshot (temperature options, duration options). Anything outside them raises the validation error before any I/O. Values are never rounded or clamped silently.
- **Models** are frozen, slotted mashumaro dataclasses. Field names mirror the cloud's names; the raw payload is kept apart from repr and equality. Typed properties apply the app's scaling exactly:
  - flow ×0.1 gal/min
  - combustion hours and pump hours ×100
  - fan current ×10 mA
  - combustion cycles as reported

  Enums fall back to an explicit unknown. The exception is `Weekday`: a week has seven days, so a day the library cannot read is a malformed schedule and raises. Recirculation Schedule days and times are parsed from, and written back to, the app's string encoding.
- **Error tree** (the four categories in CODING_STANDARDS.md, with subclasses):

  ```
  RinnaiError
  ├── RinnaiAuthenticationError
  │   ├── RinnaiInvalidCredentialsError     (wrong password; expired/revoked refresh token)
  │   ├── RinnaiAccountNotFoundError
  │   ├── RinnaiAccountNotConfirmedError
  │   └── RinnaiPasswordResetRequiredError
  ├── RinnaiConnectionError                 (timeouts, network, 5xx)
  │   └── RinnaiRateLimitError              (Cognito throttling)
  ├── RinnaiApiError                        (GraphQL errors, other 4xx, bad/missing payload, unknown Cognito code)
  │   └── RinnaiNotFoundError               (unknown Water Heater, missing Account record)
  └── RinnaiValidationError(ValueError)     (bad argument, before any I/O)
  ```

  Nothing is dropped silently: no empty-value fallbacks, no suppressed exceptions (CODING_STANDARDS.md §7.3).
- **No hidden state.** The library caches nothing between calls. Cloud lag after commands is documented for the integration to handle.
- **Local client** is built from a host. It uses the TCP console protocol on port 9798, moved from the integration and cleaned up. It parses responses into the shared models and raises the shared errors. It needs no auth.
- **Dependencies at runtime:** aiohttp and mashumaro only.
- **Docs that change with the code:** the migration guide for the integration maintainer, updated in every slice; the README; the agent guidance, updated in the same commit as the rewrite; and the APK findings, committed as reference.
- **Delivery:** vertical slices on `rebuild`, test-first, one Conventional Commit each, in this order. Each slice names its user stories; stories 99, 105, 111 and 113 apply to every slice that touches them. Read the slice's ticket before starting it, and record what landed there.
  1. repo cleanup and tooling (stories 109, 110): landed. [Ticket](0001-ground-up-rebuild/issues/01-repo-cleanup-and-tooling.md).
  2. errors and transport (stories 48, 91–98): landed. [Ticket](0001-ground-up-rebuild/issues/02-errors-and-transport.md).
  3. auth (stories 1–19, 99): landed. [Ticket](0001-ground-up-rebuild/issues/03-auth.md).
  4. reads and models (stories 27–47, plus the public-API tests that slices 2 and 3 left for the first request method (6, 8, 9, 12, 17, 91–95, 97)): landed. [Ticket](0001-ground-up-rebuild/issues/04-reads-and-models.md).
  5. temperature, Recirculation, Vacation Mode, on/off, Maintenance Retrieval and timezone commands (stories 49–58, 67–71, 100, and 107 once `api.py` goes): landed. [Ticket](0001-ground-up-rebuild/issues/05-temperature-recirculation-vacation-mode-on-off.md).
  6. Recirculation Schedules (stories 59–66, and 29 for schedule pages): landed. [Ticket](0001-ground-up-rebuild/issues/06-recirculation-schedules.md).
  7. Alerts (stories 72–77): landed. [Ticket](0001-ground-up-rebuild/issues/07-alerts.md).
  8. Firmware Update (stories 78–81): landed. [Ticket](0001-ground-up-rebuild/issues/08-firmware-update.md).
  9. Water Heater, Account and Dealer management (stories 82–85): landed. [Ticket](0001-ground-up-rebuild/issues/09-water-heater-account-and-dealer-management.md).
  10. account flows (stories 20–26): landed. [Ticket](0001-ground-up-rebuild/issues/10-account-flows.md).
  11. local client (stories 86–90): landed. [Ticket](0001-ground-up-rebuild/issues/11-local-client.md).
  12. docs, smoke script and agent guidance (stories 101–104, 106, 108, 112). [Ticket](0001-ground-up-rebuild/issues/12-docs-smoke-script-and-agent-guidance.md).

## Testing Decisions

- **What a good test is:** it drives the library only through what consumers import and checks only what they can see: return values, the exception type raised, the exact HTTP requests sent (method, URL, headers that matter, JSON body), and what the token callback received. A test never reaches into private attributes or patches internal functions, so refactors don't break tests.
- **Full tests at three levels.** Every slice adds tests at each level it touches (CODING_STANDARDS.md §12.11).
- **Seams:**
  1. **The public client APIs, with only the network faked.** HTTP is faked with aioresponses for Cognito, AppSync and the shadow API. The local client is tested against an in-process fake TCP server on localhost. This one seam covers nearly every story.
  2. **Each internal module, tested directly.** The modules are:
     - the SRP maths, against fixed known-answer vectors;
     - the secret hash and JWT expiry parsing;
     - the error mapping for every Cognito code, HTTP status class and aiohttp exception;
     - the allowed temperature, duration and timezone tables, and Celsius conversion;
     - the Recirculation Schedule encoding, both ways;
     - the Alert catalogue;
     - every model's parsing and scaled properties;
     - the local protocol parser.

     SRP depends on a random ephemeral value, so the client accepts an optional random source for it, used only by tests. Sign-in at seam 1 is then repeatable too.
  3. **Live, against the real cloud.** Tests marked `live` run only when `RINNAI_EMAIL` and `RINNAI_PASSWORD` are set, and never in CI. They cover sign-in on the current client, refresh, every read, Alert History, firmware status, and the commands with the cloud response checked after each. Each command is reverted afterwards: temperature back to its old value, Recirculation stopped, Vacation Mode back to its old state, and a test Recirculation Schedule created then deleted. On/off is not run live unless you opt in with an extra variable; Firmware Update has no method to run (slice 8). Responses captured here replace the hand-made fixtures, scrubbed. Together with the smoke script, this is where the three unverified facts get proven.
- **What gets tested:** every public method gets:
  - a success test asserting the exact request the app would send;
  - one test per error category it can raise, asserting the exact exception class;
  - a validation test proving nothing was sent;
  - for reads, a parse test against fixtures shaped exactly like the app's GraphQL selection sets, including an unknown extra field, an unknown enum value and a missing required field.

  Token refresh gets tests for: refresh before expiry, a single refresh under concurrent calls, 401 refresh-and-retry, refresh through the old client, and the callback firing. Timeouts are tested with an injected session.
- **No network, no credentials** in the default test suite. Live tests are opt-in, as above.
- **Property-based tests** (Hypothesis) for the pure encoders and converters: the Recirculation Schedule round-trip, Celsius conversion, the allowed-value tables and the error mapping.
- **Drift test:** every GraphQL document the library sends is compared with the app's document in the APK reference.
- **Prior art:** the existing suite already mocks HTTP with aioresponses and covers retries, token handling and validation. It is a starting point for style, but it will be rewritten against the new public API, because it tests 0.5.1 internals.
- **Gates:** strict mypy (tests included), ruff lint and format, pytest in strict mode with warnings as errors, and 100 % line and branch coverage, on Python 3.12–3.14.

## Out of Scope

- Updating the Home Assistant integration itself. It follows in its own repo after 0.6.0 is released, using the migration guide.
- Other Rinnai product lines in the app: heat pump water heaters (REHP, RJHP), boilers (RCB), and the Pro / dealer dashboard (Monitor-by-Dealer as a dealer, Pro product information).
- WiFi onboarding of a **Module** over its access point, local firmware upload, and device registration and deletion (CreateDevice / DeleteDevice).
- The app-version gate, push notifications, carousel and troubleshooting content, and anything that needs the AES-encrypted IAM keys in the app.
- Shadow fields the app never writes (lock, zigbee, log level). On/off is the only exception, kept for continuity.
- Client-side caching or optimistic state.
- Pushing the branch, opening a PR, tagging, or editing `__version__`.

## Further Notes

- The old app client, the `prod.iotapi-rinnai.us` host and on/off are unverified until the maintainer runs the smoke script (story 106, written in slice 12) against a real **Account**. A failure there becomes a spec update, not a silent fallback.
- The board error code table comes from the app's Pro screens. It is included only so that codes are always explained.
- If a new APK version changes an endpoint or payload, re-decompile it, record the new version beside the facts, and update this spec.
