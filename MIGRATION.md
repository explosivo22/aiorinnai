# Migrating the Home Assistant integration from aiorinnai 0.5.1 to 0.6.0

0.6.0 is a clean break with no compatibility shims (spec 0001). This guide maps everything the integration uses to its replacement. It is updated in the same commit as each change on the `rebuild` branch, so it always matches the branch.

## Requirements

- **Python 3.12 or later.** 0.5.1 supported 3.11. Home Assistant already requires a newer Python, so the integration needs no change.

## API changes

The 0.5.1 `API` and its handlers still work and still raise the 0.5.1 errors. Each later slice replaces part of them; this guide follows.

### Client

`RinnaiClient` will replace `API`. So far it only takes its options; its methods arrive slice by slice.

| 0.5.1 | 0.6.0 |
|---|---|
| `API(session=None, timeout=30.0, retry_count=3, retry_delay=1.0, retry_multiplier=2.0, executor_timeout=30.0)` | `RinnaiClient(*, session=None, request_timeout=10.0, connection_retries=1)`; every argument is keyword-only |
| `executor_timeout` | gone: nothing runs in an executor |
| `timeout` applied only to a session the library created | `request_timeout` applies to every request, on Home Assistant's session too |
| `retry_count=3` attempts in all, with backoff (`retry_delay`, `retry_multiplier`), for connection errors | `connection_retries=1` immediate retry, for timeouts and connection errors only; HTTP errors are never retried |
| `await api.close()` | `await client.close()`, or `async with RinnaiClient() as client:`. Neither closes Home Assistant's session. |

### Errors

Import every error from `aiorinnai`, never from a submodule. Every new error derives from `RinnaiError`, and so do the 0.5.1 errors while they remain.

**Breaking now:** `aiorinnai.errors` holds only the new errors, and `aiorinnai.const` only the app's endpoints. The integration's `from aiorinnai.errors import RequestError, UnknownError, …` in `__init__.py`, `config_flow.py` and `device.py` fails. Import the same names from `aiorinnai` instead; every 0.5.1 error is still exported there. `from aiorinnai.api import Unauthenticated` still works but should move too.

| 0.5.1 | 0.6.0 | Raise in Home Assistant |
|---|---|---|
| `Unauthenticated` (wrong password) | `RinnaiInvalidCredentialsError` | `ConfigEntryAuthFailed` (reauth); in the config flow, show "invalid auth" |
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
