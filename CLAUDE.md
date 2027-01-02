# aiorinnai

Async Python client for Rinnai Control-R water heaters: Cognito auth, AppSync GraphQL, the device shadow API, and local LAN control. Its main consumer is the Home Assistant integration in `../rinnaicontrolr-ha`.

## Read before working
- **Mistakes:** read `.github/mistakes.md` before any change. When the user or a review catches an avoidable mistake, add an entry and tell the user in one line; ruff, mypy, tests and hooks already guard what they report.
- **Rebuild in progress:** on branch `rebuild`, the code is being rewritten slice by slice to `docs/specs/0001-ground-up-rebuild.md`. Slice 5 removed the last 0.5.1 code; follow the spec, not 0.5.1 or its README. Each slice is a ticket in `docs/specs/0001-ground-up-rebuild/issues/`: read it first, record what landed there, and tick off its user stories in the spec.
- **Writing code:** ruff and mypy, configured in `pyproject.toml`, enforce the mechanical rules; read `CODING_STANDARDS.md` §5 (API shape), §7 (errors) and §8 (async).
- **Reviewing code:** apply all of `CODING_STANDARDS.md`.
- **Naming anything:** use the terms in `GLOSSARY.md`.
- **Why a design is the way it is:** see `docs/adr/`.
- **How the Rinnai API behaves:** match the decompiled app, when writing and when reviewing (`CODING_STANDARDS.md` §5.2 rule 9). Check `docs/reference/` (APK findings and the app's GraphQL operations) first; when it is silent, unsure or the app has changed, decompile as described there.
- **Changing anything the integration uses:** update `MIGRATION.md` in the same commit. `tests/test_integration_imports.py` goes red on any integration import you break.

## Rules no config file shows
- Run tools from the venv: `.venv/bin/python -m pytest` (or `-m ruff`, `-m mypy`); the project installs with pip, not uv.
- Versioning is SimVer (https://simversion.github.io/): `0.MAJOR.UPDATE`. Breaking changes bump the middle number; everything else bumps the last. No pre-release suffixes.
- Never edit `__version__` unless asked: the release workflow publishes whenever it changes.
- Read `aiorinnai.__version__` at call time: `__init__.py` sets it after its imports, so it is unset while submodules load, and package metadata can lag it. Recommend the bump instead.
- Never touch git tags.
- **Reaching the Module:** the live scripts read its address from `.local/module-host`. Run `scripts/capture_console.py`'s reads yourself; run `--set` or `scripts/try_local.py`, which send to the Water Heater, only when the user asks in that turn.
- Commits use Conventional Commits; see `.github/instructions/commits.instructions.md`.

## Agent skills

### Issue tracker

Local markdown under `docs/specs/`, committed to git; never GitHub Issues. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default roles, written as a `Status:` line in each spec or ticket file. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
