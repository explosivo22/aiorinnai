# Mistakes log

Read this before making any change. Append new entries at the top (newest first) whenever a correction or an avoidable failure occurs that no check caught. A mistake that ruff, mypy, a test or a hook reported is already guarded: fix it and move on. When a check starts catching an entry's mistake, delete the entry.

## Rules
- Releases follow SimVer; never use pre-release suffixes (`a1`, `rc1`) on new versions.

## Entry format
### YYYY-MM-DD — short title
- **What went wrong:**
- **Root cause:**
- **Rule next time:**
- **Files:**

## Entries

### 2026-12-29 — A new query's personal field missed SENSITIVE_KEYS
- **What went wrong:** Slice 7 added `ErrorByDate`, whose items carry `user_id` (the Account's id), and its fixture, but not to the redaction guards in `tests/test_models.py`. So `SENSITIVE_KEYS` lacked `user_id` and every check passed. The standards review caught it.
- **Root cause:** The guards list their fixtures and documents by hand, and adding a document did not prompt adding it there.
- **Rule next time:** CODING_STANDARDS.md §10.4: with each new GraphQL document, add its fixture and document to both redaction tests in `tests/test_models.py`, and watch them go red before extending `SENSITIVE_KEYS`.
- **Files:** `aiorinnai/models.py`, `tests/test_models.py`

### 2026-12-29 — Read blank Alert codes differently from the app
- **What went wrong:** Slice 7's first draft counted a blank `error_code` in Alert History as no code, so a warning beside it won. `ErrorHistoryAdapter` checks for null only, so in the app the blank error wins. It was documented, but a documented deviation still breaks rule 9, and both reviews flagged it.
- **Root cause:** Chose what looked more sensible over what the app does, on data no capture has shown.
- **Rule next time:** CODING_STANDARDS.md §5.2 rule 9: where the app's reading is known, follow it even when it looks odd. Raise a deviation with the maintainer instead of landing it.
- **Files:** `aiorinnai/models.py`, `tests/test_alert_models.py`

### 2026-12-29 — Read the Timer screen as the schedule screen
- **What went wrong:** Checking slice 6 against the APK, I first read `CreateTimerFragment` as the Recirculation Schedule screen. Its edit sends `active: false` and it saves all seven days, so it looked as if the library was wrong. The Schedule tab (`CreateScheduleFragment`) is the screen the feature follows, and the library matches it.
- **Root cause:** Took the first class whose save path sent the right mutation, without checking which tab opens it.
- **Rule next time:** CODING_STANDARDS.md §5.2 rule 9: confirm the screen is the feature's own before matching it.
- **Files:** `docs/reference/apk-5.1.1.md` §4.1, `CODING_STANDARDS.md` §5.2

### 2026-12-29 — The APK findings had a request order backwards
- **What went wrong:** apk-5.1.1.md §4.1 said the app PATCHes the shadow *after* creating a Recirculation Schedule, and the spec's Command payloads copied it. Decompiling `CreateScheduleFragment` showed the PATCH goes first, and the mutation is sent only on HTTP 200. The summary also left out the app-made id, the edit and toggle payloads, and the day order.
- **Root cause:** The findings summarised a multi-request flow in a sentence, without reading the callback chain that orders the requests.
- **Rule next time:** CODING_STANDARDS.md §5.2 rule 9: follow the screen's callbacks to each request, and cite the class.
- **Files:** `docs/reference/apk-5.1.1.md` §4.1, `docs/specs/0001-ground-up-rebuild.md`

### 2026-12-29 — Took pycognito, not the app, as the reference for SRP padding
- **What went wrong:** `srp.py` padded `SALT` as a string, keeping leading zeros, because pycognito does. Amplify, which the app uses, reads it as an integer, so a salt starting `00` and a digit below 8 would sign differently from the app. The spec review caught it; the known answers, also from pycognito, could not.
- **Root cause:** Used a third-party reimplementation as the source of truth for a protocol detail, against "the APK is the source of truth".
- **Rule next time:** Known answers from another library check the maths, not parity. The app's SRP is now recorded in docs/reference/apk-5.1.1.md §1.5; follow it, and test any point where another library differs.
- **Files:** `aiorinnai/srp.py`, `tests/test_srp.py`

### 2026-12-29 — A concurrency test that could not fail
- **What went wrong:** The single-refresh test started five `id_token()` calls on expiring tokens and asserted one refresh. It still passed with the recheck inside the lock removed: aioresponses answers without yielding, so the first task finished before the others reached the lock.
- **Root cause:** Wrote the test after the code and never saw it fail.
- **Rule next time:** CODING_STANDARDS.md §12.14: fake the response with `slow` from `tests/responses.py`, and watch the test go red with the guard removed.
- **Files:** `tests/test_auth.py`

### 2026-12-29 — Unanchored hatch include pattern pulled docs into the sdist
- **What went wrong:** `[tool.hatch.build.targets.sdist] include = [..., "README.md"]` also matched `docs/reference/README.md`; listing the built sdist showed it.
- **Root cause:** Hatch include patterns are gitignore-style, so a bare name matches at any depth.
- **Rule next time:** Anchor sdist/wheel include patterns with a leading `/`, and list the built archive's files before trusting a build config.
- **Files:** `pyproject.toml`

### 2026-12-29 — Claimed a lint rule covered a case it doesn't
- **What went wrong:** The retro said ruff `S110` already catches `except …: pass`. A test showed it ignores typed excepts (`except ValueError: pass`) unless `flake8-bandit.check-typed-exception = true` is set.
- **Root cause:** Stated a rule's coverage from its name without running it.
- **Rule next time:** Before claiming a check enforces something, run it on a small file that breaks the rule and confirm it fires.
- **Files:** `CODING_STANDARDS.md` §13

### 2026-12-28 — Library drifted from the official app (APK 5.1.1 build 358)
- **What went wrong:**
  - `CLIENT_ID = 5ghq3i6k4p9s7dfu34ckmec91` is the old React Native app's Cognito client; the current app uses `42iagb39nn9vukjmphb9tda8g8` with a client secret (SECRET_HASH required). The `aws-amplify/3.4.3 react-native` user agent is from the same old app.
  - Shadow commands go to `698suy4zs3.execute-api…/Prod/thing/{thing_name}/shadow`; the app uses `https://prod.iotapi-rinnai.us/old/thing/{thing_name}/shadow`, JSON body, ID token as Bearer, no form Content-Type.
  - `start_recirculation` sends `recirculation_duration` *with* `set_recirculation_enabled: true`; the app sets duration as its own command (`recirculation_duration` + `set_recirculation_enabled: false`) and starts with `set_recirculation_enabled: true` alone. `recirculation_duration` is sent as a string; the app sends a number.
  - Validation is wrong: duration allows any 1–60, but the app only offers 5/15/30/45/60 (RWM200 module) or 5/15/30/60/120/240/360 (others); temperature allows any 100–140, but the app offers 98–110 step 2 and 110–185 step 5, clipped to the shadow's min/max.
  - `GET_USER_QUERY` nests devices inside `getUserByEmail`; the app now fetches devices with the separate `DeviceByUser` query, and its documents select fields ours lack (`m03_combustion_hours_raw`, `m15`/`m17`/`m21`, `baton_info`, `set_recirculation_duration`, …).
  - `turn_on`/`turn_off` (`set_operation_enabled`) is not sent anywhere in the official app: unverified behaviour presented as a supported feature.
- **Root cause:** Constants and payloads were captured from an old app version and never re-checked against the current one.
- **Rule next time:** The APK is the source of truth. Re-check endpoints, client IDs and payloads against the latest APK before each feature, and record the APK version a fact came from.
- **Files:** `aiorinnai/const.py`, `aiorinnai/device.py`, `aiorinnai/types.py`
