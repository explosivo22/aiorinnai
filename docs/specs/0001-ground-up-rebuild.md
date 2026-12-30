# Spec 0001: Ground-up rebuild of aiorinnai (0.6.0)

Status: ready-for-agent

- **Branch:** `rebuild`
- **Tracked:** locally in this file. Tick user stories off here as slices land; no GitHub issues.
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

20. As a library user, I want to sign up a new **Account**, so that I can do everything the app's registration does.
21. As a library user, I want to confirm a sign-up with the emailed code, so that a new **Account** can sign in.
22. As a library user, I want to resend the confirmation code, so that I can recover from a lost email.
23. As a library user, I want to start a forgotten-password reset, so that I can recover an **Account**.
24. As a library user, I want to finish the reset with the code and a new password, so that I can sign in again.
25. As a signed-in library user, I want to change my password, so that I can rotate it without the app.
26. As a library user, I want each account flow to raise the same categorised errors as sign-in, so that I handle them the same way.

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

82. As an integration developer, I want to rename a **Water Heater**, so that its name matches the app.
83. As a library user, I want to update my **Account** profile fields the app lets me edit, so that I have parity with the app.
84. As a library user, I want to see pending **Dealer Monitoring** requests for my **Water Heaters**, so that I know who asks to watch them.
85. As a library user, I want to accept, decline or cancel **Dealer Monitoring**, so that I control who watches my **Water Heater**.

### Local network control

86. As an integration developer, I want a local client that talks to a **Water Heater** over the LAN without the cloud, so that control works when the internet is down.
87. As an integration developer, I want the local client to give status and system info as the same kind of typed models, so that entities don't care which path filled them.
88. As an integration developer, I want the local client to offer the same commands (temperature, **Recirculation**, **Vacation Mode**, on/off, **Maintenance Retrieval**), with the same names and validation, so that switching paths is trivial.
89. As an integration developer, I want local failures to raise the same error categories (connection, API, validation), so that error handling is shared.
90. As an integration developer, I want a quick local connection test, so that a config flow can check the host.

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
- **Delivery:** vertical slices on `rebuild`, test-first, one Conventional Commit each, in this order. Each slice names its user stories; stories 99, 105, 111 and 113 apply to every slice that touches them.
  1. repo cleanup and tooling (stories 109, 110). This slice:
     - removes IDE state, the setup.py shim, `pytest.ini` and stray build output;
     - moves the build to hatchling and pyproject only, with the ruff, mypy, pytest and coverage settings from CODING_STANDARDS.md §13, including the banned-API table;
     - runs CI on every push, not only on pull requests into `main`, on Python 3.12–3.14, and adds a job that builds the sdist and wheel and checks the wheel contains the typing marker;
     - makes pre-commit run the project's own ruff and mypy as local hooks, dropping the separately pinned tool versions and the `attrs` / `types-boto3` / `--ignore-missing-imports` mypy hook;
     - adds a `scripts/doctor` check that the development Python can run asyncio and matches the project's Python floor, so a broken interpreter shows up before any hook or test runs.

     *Landed.* The old 0.5.1 files fail the strict gates, so `pyproject.toml` lists them in `LEGACY` blocks: ruff `extend-exclude`, a mypy `ignore_errors` override and coverage `omit`. Their runtime dependencies (pycognito, boto3, botocore, attrs) stay for now. **Every later slice deletes the old files it replaces, removes them from each `LEGACY` list and drops dependencies nothing uses any more, in the same commit.**
  2. errors and transport (stories 48, 91–98)

     *Landed.*
     - The error tree is in `errors.py` and is exported. The 0.5.1 errors moved to `legacy_errors.py` and now derive from the new `RinnaiError`. The 0.5.1 constants moved to `legacy_const.py`, which frees `const.py` for the app's values.
     - `transport.py` is the one request path. The auth slice plugs into it through its `TokenSource` protocol (`id_token`, `refresh_id_token`). `RinnaiClient` exists with its session, timeout and retry options, and has no request methods yet.
     - Retries happen at once, with no backoff. Only timeouts and `ClientConnectionError` are retried. Any other aiohttp failure, such as a truncated body, is a connection error and is not retried. HTTP 429 raises `RinnaiRateLimitError`.
     - The status is read from `resp.status`, never through `raise_for_status()`, whose error keeps the Authorization header in its `repr` (CODING_STANDARDS.md §8.4.3).
     - A 401 or 403 means "sign in again" only for a request that sent the Account's token. Without one, as on AppSync, it is a `RinnaiApiError`, because reauth cannot fix it.
     - The user agent reads `aiorinnai.__version__` at request time, so it never drifts from the release.
     - Moving the 0.5.1 errors breaks `from aiorinnai.errors import RequestError` and similar imports, which the integration uses. MIGRATION.md and the changelog say so. The names are still exported from `aiorinnai`.
     - **Open for slice 3:** the transport raises on any 4xx without reading the body. Cognito reports every failure as HTTP 400 with its code in `__type`, so the auth slice must extend this path, for example with a hook that maps an error body, rather than add a second one.
     - aioresponses 0.7.9, the latest release, cannot build responses on aiohttp 3.14. The `mock` fixture in `tests/conftest.py` works around it.
     - **Settled in slice 6:** retrying a timeout can repeat a mutation the cloud already applied. That is harmless for shadow commands, which set state. `CreateDeviceSchedule` keeps the retry: like the app, the library sends an id it made, so a repeat cannot create a second **Recirculation Schedule**. The cost: if the first attempt did land, the repeat should be refused (unverified), and the call raises `RinnaiApiError` although the schedule exists.
  3. auth (stories 1–19, 99)

     *Landed.*
     - `srp.py` holds the SRP maths and the secret hash, with no I/O. Its known answers were computed once with pycognito's independent implementation and are literals in the tests. One deliberate difference from pycognito: `SALT` is padded as a number, as the app's AWS Android SDK pads it (apk-5.1.1.md §1.5), so a salt with leading zero bytes signs as the app's does. Challenge values must be plain hex, and nothing from them reaches an error or its chain. The app's `u == 0` abort is left out: it needs a SHA-256 of 0. `auth.py` holds `Tokens`, the Cognito error mapping, JWT claims, and `Auth`, the transport's `TokenSource`.
     - The transport takes an `error_body` hook that maps an error response by its body before the status mapping applies, as slice 2 left open. Cognito answers with `Content-Type: application/x-amz-json-1.1`, set over `json=`'s default (checked against a real aiohttp 3.14 server).
     - `TokenSource.refresh_id_token` now takes the ID token the cloud rejected and refreshes only while it is still current, so concurrent 401s share one refresh.
     - `Tokens` is a JSON-serialisable `TypedDict`: `id_token`, `access_token`, `refresh_token`, `expires_at` (the ID token's `exp`), `username` (the challenge's `USERNAME`, which the refresh's secret hash needs) and `client_id`. Saved tokens are checked on construction. Empty ID and access tokens with `expires_at` 0 are allowed, so 0.5.1 entries, which kept no ID token, can be migrated; the first request refreshes them. MIGRATION.md shows how.
     - The callback fires once per new token set, never for restored tokens, holding the refresh lock so callbacks run in issue order and a slow one cannot save an older set last; an exception from it is logged (§8.6). `account_id` is the ID token's `sub`.
     - Restored tokens take their expiry from the ID token's `exp`; `expires_at` counts only when there is no ID token (0.5.1 entries). An ID token that is not a JWT with `exp` is a validation error.
     - The challenge's `USERNAME` is required, not defaulted to the email: it is stored and signs every refresh.
     - Cognito's message stays out of errors, which name only the code, since a message can repeat what was sent. It is read for one case: `NotAuthorizedException` with "Password attempts exceeded" is throttling, so it raises `RinnaiRateLimitError` (story 16), as the app tells it apart by its text.
     - Left for later: bundling the transport's per-request options into one value, should another option arrive.
     - No public method sends an authorized request yet, so refresh, single-flight and 401-retry are tested on `Auth` with the real `Transport`. Move or repeat them at the public API with the first request method (slice 4).
     - `api.py`, the 0.5.1 login, stays: `device.py` and `user.py` still send their requests through it. It goes with them in slices 4 and 5, and pycognito, boto3, botocore and attrs go with it.
     - `random_bytes`, the SRP random source for tests, is a public constructor option, as the Testing Decisions ask.
  4. reads and models

     Stories: 27–47, plus the public-API tests that slices 2 and 3 left for the first request method (6, 8, 9, 12, 17, 91–95, 97).

     *Landed.*
     - `graphql.py` holds `GetUserByEmail`, `DeviceByUser` and `GetDevice` as the app sends them, without `st_accesstoken`, `st_refreshtoken`, `callbackurl_oauthtoken` and `callbackurl_statecallback`; tests/test_graphql.py is the drift test. Variables are the app's: `{email: lowercased, limit: 10}`, `{user_uuid: Account.id}`, `{id}`.
     - `get_account` looks the Account up by the ID token's `email` claim, so it works from restored tokens and goes through the refresh path. That makes it, and the Module read, the public-API home of the refresh, single-flight, 401-retry and old-client tests (tests/test_client_requests.py).
     - `get_water_heater` and `get_water_heaters` add the app's `GET /old/shadow/serial/{id}` with the ID token (apk-5.1.1.md §2.2) as `WaterHeater.module`, the only source of online status and the Module model (stories 44, 45). `get_water_heaters` reads every heater with `GetDevice`, not from the `DeviceByUser` items, because `DeviceByUser` selects no `m03`, `m14`, `m15`, `m17` or `m21`: a poll costs 2 + 2N requests. The per-heater reads run in a `TaskGroup`, and its first library error is raised alone, outside the `except`, so it keeps its own cause. Should a task raise anything else, that is a bug, and it is raised alone in place of the group.
     - Paging follows `nextToken` to the end and raises `RinnaiApiError` on a token it has seen, which would page forever (§5.2.8).
     - `models.py`: values are read strictly through one base class's mashumaro strategy. A number may be a JSON number or a string of digits (the app's Apollo types are `String`), but `"12.5"`, `1.7`, `"yes"` for a boolean, or `5` for a string raise `RinnaiApiError`. mashumaro's defaults would truncate or coerce them silently. The fields the stories need are modelled, plus a few state fields the next slices use (`timezone`, `schedule_enabled`, `ota_upgrade`); everything else stays in `raw`. `info` and `shadow` are `None` when the cloud sends null; `id` and `thing_name` are required and must not be empty. `roles` must be a list of names: mashumaro's own handling would split a string into characters and make any item a role. An unknown role is logged once per value.
     - The 0.5.1 read path is gone: `user.py`, `api.user`, `Device.get_info`, the old read queries, and the read `TypedDict`s with their exports. mashumaro is a dependency.
     - **Open for the live tests:** two facts are unverified. That the ID token carries `email` (Cognito's default for this pool, not seen in the APK). That `info` values are strings of digits and never empty (an empty string raises today).
     - A Module read answered with any HTTP error status means offline, as in the app (apk-5.1.1.md §2.2: "Any non-200 status means not connected"); the maintainer chose this after review. A 401 first gets its one refresh and retry, and a refresh Cognito refuses still raises. A timeout or network failure carries no status and still raises `RinnaiConnectionError`, and a 200 the library cannot read still raises `RinnaiApiError`. The offline `ModuleStatus` has an empty `raw` and no `module_model`, so `module.model` reads `CONTROL_R`, as the app shows it. The transport's `error_body` hook does the mapping, so the one request path stays one.
     - Review: an empty Water Heater id is a validation error before any I/O, and the id is escaped in the Module path and kept out of error messages (§10.2). CODING_STANDARDS.md §10.4 now matches the GraphQL documents decision (§1.6).
     - **Left for later:** the transport sends no `operationName`, which Apollo adds to the body. The README still describes 0.5.1 and must list `SENSITIVE_KEYS` (§6.3.2); both are slice 12.
  5. temperature, Recirculation, Vacation Mode, on/off, Maintenance Retrieval and timezone commands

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
  6. Recirculation Schedules

     Stories: 59–66, and 29 for schedule pages.

     Read: apk-5.1.1.md §4.1, the schedule mutations in §3, and §3.1; the slice 2 open note on retrying a create.

     *Landed.*
     - The decompiled app corrected apk-5.1.1.md §4.1, which is rewritten. Create and edit PATCH the shadow **first** and send the mutation only once that is accepted, so the library does the same. Toggle and delete send their mutation alone. The app makes the schedule's id, a random UUID, and the library does too. An edit sends every field but `active`.
     - `values.py` holds the encoding (`Weekday`, `TimeWindow`, `encode_days`/`decode_days`, `encode_window`/`decode_window`), the app's checks (`checked_schedule`) and its window test (`runs_at`). Days are written Sunday first, the picker's order on a US phone. Times are read in `HH:mm` and in the older `hh:mm a` the app still reads, and written in `HH:mm`. A day whose number does not match its abbreviation is refused, though the app reads only the abbreviation.
     - `days` and `times` must each be a list of exactly one string, as the app writes and reads them. A schedule with more windows is one the app never made, so it raises `RinnaiApiError` rather than being guessed at.
     - Schedules are a field of the snapshot, `WaterHeater.schedule` (the cloud's name), parsed strictly with the rest of the Water Heater. A schedule the library cannot read fails the whole read (story 47). `None` when the cloud sends a null connection.
     - The client methods are `create_recirculation_schedule`, `update_recirculation_schedule`, `set_recirculation_schedule_active` and `delete_recirculation_schedule`. Create and update take `now`, the clock the window test and `schedule_date` use. It defaults to this machine's local time, as the app uses the phone's. MIGRATION.md tells the integration to pass Home Assistant's time.
     - The window test works to the minute, with both ends included. The app compares instants whose seconds come from whenever its calendars were made, which cannot be reproduced.
     - Fixed in passing: the command tests minted the expected ID token again for each check, so a second boundary between mint and check made them fail now and then. They now share one token set.
     - **Open for the live tests:** that AppSync refuses a repeated create id, and that an edit without `active` keeps it.
     - Review: the checks now match the app's screen. A name may hold only the characters its field allows (`valid_input_with_special_char`, one line). On an RWM200 the time pickers step by 15 minutes, so times must fall on a quarter hour there; `WaterHeater.recirculation_schedule_minute_step` publishes the step, following `module.model` as the duration options do. An update whose schedule names another Water Heater is a validation error, since it would move the schedule.
     - Review: the app's edit screen checks "now inside the window" against the moment the screen opened rather than the stored start, unless the user picks the start again (`initView`), so an edit can start Recirculation before the window opens. The library checks the real window for edits too, as it does for creates. apk-5.1.1.md §4.1 records the difference.
     - Review: create, update and set-active return the saved schedule; see **Methods take Water Heater snapshots**. CODING_STANDARDS.md §4.3.2, §6.4.2 and §7.3.1 now say so. Public parameters say `recirculation_schedule`, as the glossary avoids a bare "schedule"; `WaterHeater.schedule` keeps the cloud's name.
     - Not done: `{}` days still read as none. The app's list shows such a schedule with no days rather than failing, so refusing it would fail a read the app manages.
  7. Alerts

     Stories: 72–77.

     Read: apk-5.1.1.md §6.1, §6.2, §5.4, and `ErrorByDate` and `ListErrorCodess` in §3.

     *Landed.*
     - `alerts.py` is the Alert catalogue: `Alert` (`kind`, `code`, `description`), `AlertKind`, and the two tables, generated from the decompiled `Common.allAlertDescription` and `board_error_codes.json` and checked against apk-5.1.1.md §6.1 and §6.2. A code is matched as the app matches it: trimmed, otherwise exact, so `"02"` is not `"2"`. The Control-R table comes first, as the app's Alert History reads it. The board table then explains the codes it lacks: the app shows board messages only on its Pro screen, for codes read over Bluetooth and rewritten first (apk-5.1.1.md §6.2), so using them for cloud codes is this spec's choice (story 75), not the app's. 33 codes are in both tables, 24 with different text; the Control-R text wins.
     - `get_alert_history(water_heater_id)` sends `ErrorByDate` with `{serial_id, sortDirection: "DESC"}`, as `AlertDetailFragment` does, and returns `AlertHistoryEntry`s in the cloud's order. It takes the id, as only the id is needed. An unknown id gives an empty history, not `RinnaiNotFoundError` (§7.3.4): the app sends no `GetDevice` first, and `ErrorByDate` answers an unknown id as it answers a Water Heater with no Alerts (unverified), so the library cannot tell them apart without an extra request. It reads one page by default, as the app does, so a poll costs one request; `max_pages` reads more, and `None` the whole history. The maintainer chose this over following every page, as story 29 does for lists, because a long history would cost a request per page on every poll, and recent Alerts are what story 72 asks for. A `max_pages` below 1 is a validation error before any I/O.
     - `AlertHistoryEntry` requires `id`, `serial_id` and `updatedAt`, the fields the app's Apollo item declares non-null. `alert` is read as `ErrorHistoryAdapter` reads it: the error code if it is not null, else the warning code, trimmed. The app checks for null only, so a blank error code is an error `Alert` with an empty code, even beside a warning; review found a first draft that counted a blank code as none, against §5.2 rule 9. An entry with both codes null is kept with `alert` None, as the app lists it ("N/A"). The readings at the time of the Alert (`m01`, `m02`, `m04`, `m08`, `operation_hours`) stay in `raw`.
     - `WaterHeaterInfo.alerts` is the current error, then the current warning, from `info.error_code` and `info.warning_code`. No screen of the app reads those two fields (apk-5.1.1.md §6.1), so there is no app reading to follow, and blank meaning none is the library's. **Open for the live tests:** what the cloud sends for no fault, and whether history codes come blank or null.
     - `ListErrorCodess` is not sent. The Alert screen sends it to fill a cache when that is empty, but only the dealer dashboard's alerts read the cache (`AlertsListFragment`, `MonitorByDealer`), which is out of scope. The Control-R screens describe codes from the static table.
  8. Firmware Update

     Stories: 78–81.

     Read: apk-5.1.1.md §2.4, §2.2 (the `ota-update/latest` POST, which installs rather than reads; see below) and §1.4.

     *Landed.*
     - The decompiled app corrected apk-5.1.1.md §2.2 and §2.4. No user of app 5.1.1 can start the cloud Firmware Update (`POST /v1/device/{id}/firmware`) from a Water Heater's screen: `btnUpdateDeviceFirmware`, the only way to `ServiceHelper.updateOtaFirmware`, is `gone` in its layout and set GONE in every branch of `OverviewFragment`. The `ota-update/latest` POST that this slice's reading list called the latest-OTA read installs firmware rather than checking for it, and only onboarding sends it, when it has no serial for the Module; with one, onboarding uploads firmware over the Module's access point instead. For an onboarded Module, the app learns of an update from the Module read alone; only onboarding reads the newest version, from S3 with credentials the library does not use.
     - **Decision (maintainer, 2026-12-29): status only.** `ModuleStatus.firmware_update_available` is True when an RWM200 reports `ota_upgrade`, as `OverviewFragment.checkFirmwareUpdateStatus` sets `doUpgrade`; it ignores `connected`, as the app does, and is False after a refused read. It stays True while an update installs, as the app polls until `ota_upgrade` clears. With `module.module_firmware_version` this covers story 78; story 79 needs nothing new, since every Water Heater read sends the Module read again. Stories 80 and 81 are deferred, with no method that installs firmware, because app 5.1.1 hides the button that starts one. Recheck the button on the next app version.
     - Not offered: the latest version's number, which neither request returns.
  9. Water Heater, Account and Dealer management

     Stories: 82–85.

     Read: apk-5.1.1.md §3 (`UpdateDevice`, `UpdateRinnaiUser`, `UpdateDealerMonitoring`, `MonitorByDealer`) and §3.1.
  10. account flows

     Stories: 20–26.

     Read: apk-5.1.1.md §1.2, §1.5 and `CreateRinnaiUser` in §3; ADR 0001 (`docs/adr/0001-in-house-async-cognito-srp.md`).
  11. local client

     Stories: 86–90.

     Read: the integration's `custom_components/rinnai/local.py`; CODING_STANDARDS.md §8.7 and §12.5.
  12. docs, smoke script and agent guidance

     Stories: 101–104, 106, 108, 112.

     Read: CODING_STANDARDS.md §6.3.2, §9.6 and §12.11; MIGRATION.md.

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
