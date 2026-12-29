# Changelog

All notable changes to aiorinnai are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project follows [SimVer](https://simversion.github.io/) (`0.MAJOR.UPDATE`: breaking changes bump the middle number). Each release's GitHub release notes are its section of this file. Releases up to 0.5.1 are described only in [GitHub Releases](https://github.com/explosivo22/aiorinnai/releases).

## [Unreleased]

### Added

- `RinnaiClient`, the single client that will replace `API`. It takes an optional `aiohttp` session, which it never closes, and works as an async context manager. Its request methods arrive in later releases on the way to 0.6.0.
- A new error tree. `RinnaiAuthenticationError` (with `RinnaiInvalidCredentialsError`, `RinnaiAccountNotFoundError`, `RinnaiAccountNotConfirmedError` and `RinnaiPasswordResetRequiredError`), `RinnaiConnectionError` (with `RinnaiRateLimitError`), `RinnaiApiError` (with `RinnaiNotFoundError`) and `RinnaiValidationError` all derive from `RinnaiError`.

### Changed

- **Breaking:** Python 3.12 or later is required.
- **Breaking:** the 0.5.1 errors are no longer in `aiorinnai.errors`, and its constants are no longer in `aiorinnai.const`. Import the errors from `aiorinnai`, which still exports all of them.
- The package is built with hatchling. The source distribution now includes the tests.
- `RinnaiError` is now the base of the new error tree. The 0.5.1 errors still derive from it, so `except RinnaiError` catches both.

### Removed

- The `setup.py` shim. Install with a PEP 517 front end such as pip.

[Unreleased]: https://github.com/explosivo22/aiorinnai/compare/0.5.1...HEAD
