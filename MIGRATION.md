# Migrating the Home Assistant integration from aiorinnai 0.5.1 to 0.6.0

0.6.0 is a clean break with no compatibility shims (spec 0001). This guide maps everything the integration uses to its replacement. It is updated in the same commit as each change on the `rebuild` branch, so it always matches the branch.

## Requirements

- **Python 3.12 or later.** 0.5.1 supported 3.11. Home Assistant already requires a newer Python, so the integration needs no change.

## API changes

The 0.5.1 `API` and its handlers still work and still raise the 0.5.1 errors. Each later slice replaces part of them; this guide follows.

### Client

`RinnaiClient` will replace `API`. So far it takes its options and signs in; its request methods arrive slice by slice.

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
