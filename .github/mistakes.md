# Mistakes log

Read this before making any change. Append new entries at the top (newest first) whenever the user or a review catches an avoidable mistake. A mistake that ruff, mypy, a test or a hook reported is already guarded: fix it and move on. When a check starts catching an entry's mistake, delete the entry.

## Rules
- Releases follow SimVer; never use pre-release suffixes (`a1`, `rc1`) on new versions.

## Entry format
### YYYY-MM-DD — short title
- **What went wrong:**
- **Root cause:**
- **Rule next time:**
- **Files:**

## Entries

### 2026-12-30 — Glossary's avoided words in new messages and docstrings
- **What went wrong:** Slice 9's error message and docstrings said "Pro" (avoided for Dealer) and "profile" (avoided for Account); the standards review caught both.
- **Root cause:** Copied the app's screen names (`updateProProfile`, `EditUserProfileFragment`) into prose without checking the glossary's _Avoid_ lists.
- **Rule next time:** Before committing, grep the new prose for every _Avoid_ word in GLOSSARY.md (CODING_STANDARDS.md §3.3.1). Name an app class as code, never as a domain word.
- **Files:** `aiorinnai/client.py`, `aiorinnai/values.py`, `MIGRATION.md`

### 2026-12-30 — New commands shipped without error-category tests
- **What went wrong:** `rename_water_heater` and `update_account` listed `RinnaiConnectionError` under `Raises:`, but no test drove either through a refused status or a lost connection; the standards review caught it.
- **Root cause:** Tested only the app-specific paths (payload, checks, a null record) and assumed the shared transport tests covered the rest.
- **Rule next time:** Add every new public request method to an error-category table (400/401/429/500 and a lost connection) like `CALLS` in `tests/test_client_schedules.py` (CODING_STANDARDS.md §12.7).
- **Files:** `tests/test_client_management.py`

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
