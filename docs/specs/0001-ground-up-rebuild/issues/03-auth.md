# Slice 3: auth

Status: resolved

Spec: [0001](../../0001-ground-up-rebuild.md), Delivery item 3.

Stories: 1–19, 99.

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
