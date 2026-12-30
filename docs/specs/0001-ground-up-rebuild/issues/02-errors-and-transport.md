# Slice 2: errors and transport

Status: resolved

Spec: [0001](../../0001-ground-up-rebuild.md), Delivery item 2.

Stories: 48, 91–98.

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
