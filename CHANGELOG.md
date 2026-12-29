# Changelog

All notable changes to aiorinnai are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project follows [SimVer](https://simversion.github.io/) (`0.MAJOR.UPDATE`: breaking changes bump the middle number). Each release's GitHub release notes are its section of this file. Releases up to 0.5.1 are described only in [GitHub Releases](https://github.com/explosivo22/aiorinnai/releases).

## [Unreleased]

### Added

- `RinnaiClient`, the single client that will replace `API`. It takes an optional `aiohttp` session, which it never closes, and works as an async context manager. Its request methods arrive in later releases on the way to 0.6.0.
- `RinnaiClient.sign_in(email, password)` signs in as the official app does: Cognito SRP through the app's current app client, with its secret hash, in pure asyncio over the supplied session. No boto3 or pycognito call is made.
- `RinnaiClient(tokens=..., on_tokens_updated=...)` stays signed in from saved tokens alone. It refreshes the ID token within 5 minutes of its expiry, one refresh at a time, and refreshes once more when a request is answered 401. The callback receives the new `Tokens` after every sign-in and refresh. Tokens from the old app client keep refreshing through it until the next sign-in.
- `RinnaiClient.tokens` and `RinnaiClient.account_id` (the Account's Cognito `sub`). `Tokens` and `TokensCallback` are exported.
- Each Cognito error code maps to its error: `NotAuthorizedException` to `RinnaiInvalidCredentialsError`, `UserNotFoundException`, `UserNotConfirmedException` and `PasswordResetRequiredException` to their own errors, throttling (including too many password attempts) to `RinnaiRateLimitError`, and any other code to `RinnaiApiError`.
- A new error tree. `RinnaiAuthenticationError` (with `RinnaiInvalidCredentialsError`, `RinnaiAccountNotFoundError`, `RinnaiAccountNotConfirmedError` and `RinnaiPasswordResetRequiredError`), `RinnaiConnectionError` (with `RinnaiRateLimitError`), `RinnaiApiError` (with `RinnaiNotFoundError`) and `RinnaiValidationError` all derive from `RinnaiError`.

### Changed

- **Breaking:** Python 3.12 or later is required.
- **Breaking:** the 0.5.1 errors are no longer in `aiorinnai.errors`, and its constants are no longer in `aiorinnai.const`. Import the errors from `aiorinnai`, which still exports all of them.
- The package is built with hatchling. The source distribution now includes the tests.
- `RinnaiError` is now the base of the new error tree. The 0.5.1 errors still derive from it, so `except RinnaiError` catches both.

### Removed

- The `setup.py` shim. Install with a PEP 517 front end such as pip.

[Unreleased]: https://github.com/explosivo22/aiorinnai/compare/0.5.1...HEAD
