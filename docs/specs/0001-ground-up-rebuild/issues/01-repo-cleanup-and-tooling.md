# Slice 1: repo cleanup and tooling

Status: resolved

Spec: [0001](../../0001-ground-up-rebuild.md), Delivery item 1.

Stories: 109, 110.

This slice:
- removes IDE state, the setup.py shim, `pytest.ini` and stray build output;
- moves the build to hatchling and pyproject only, with the ruff, mypy, pytest and coverage settings from CODING_STANDARDS.md §13, including the banned-API table;
- runs CI on every push, not only on pull requests into `main`, on Python 3.12–3.14, and adds a job that builds the sdist and wheel and checks the wheel contains the typing marker;
- makes pre-commit run the project's own ruff and mypy as local hooks, dropping the separately pinned tool versions and the `attrs` / `types-boto3` / `--ignore-missing-imports` mypy hook;
- adds a `scripts/doctor` check that the development Python can run asyncio and matches the project's Python floor, so a broken interpreter shows up before any hook or test runs.

*Landed.* The old 0.5.1 files fail the strict gates, so `pyproject.toml` lists them in `LEGACY` blocks: ruff `extend-exclude`, a mypy `ignore_errors` override and coverage `omit`. Their runtime dependencies (pycognito, boto3, botocore, attrs) stay for now. **Every later slice deletes the old files it replaces, removes them from each `LEGACY` list and drops dependencies nothing uses any more, in the same commit.**
