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

### 2027-01-02 — Stated how a reference behaves, or how many, without looking
- **What went wrong:** MIGRATION.md said the console's `+` "is dropped, as `local.py` dropped it"; `local.py` drops it for two properties only and reads the rest as `"+"`. The slice 11 review passed it. Later the ticket said 24 properties carry the `+`, where the fixture has 6.
- **Root cause:** Wrote from a general impression of the reference and of the capture instead of reading the lines and counting.
- **Rule next time:** Before writing that code matches a reference, open the reference at the case named; before writing a number, compute it (`grep -c`, `len`).
- **Files:** `MIGRATION.md`, `docs/specs/0001-ground-up-rebuild/issues/11-local-client.md`

### 2027-01-02 — Resolved a ticket with departures from its reference undecided, again
- **What went wrong:** Slice 11 landed `resolved` with a dozen differences from the integration's `local.py` (line framing, the confirmation read from one line, quoted values, timeouts, `raw` as text) chosen by the agent and recorded only as notes. The 2027-01-01 entry's rule said "the app"; the app has no LAN control, so the check was skipped.
- **Root cause:** Read "the app" literally, when the rule means whatever the ticket names as the behaviour to match.
- **Rule next time:** Before resolving, diff the code against the ticket's reference (the app, or where it is silent the reference the ticket names) and list every difference; each is a maintainer decision, matches the reference, or follows a library-wide rule cited by number.
- **Files:** `docs/specs/0001-ground-up-rebuild/issues/11-local-client.md`, `aiorinnai/local.py`

### 2027-01-01 — Marked a ticket resolved with departures from the app undecided
- **What went wrong:** Slice 10 landed with `Status: resolved` while the ticket itself listed a departure from the app as "open for the maintainer" (the SDK extras not sent), and a second (Change Password's old password) was only an agent's note.
- **Root cause:** Treated writing a departure down as enough; §5.2 rule 9 says documenting one does not make it chosen.
- **Rule next time:** Before resolving a ticket, list every place the code differs from the app; each needs a maintainer decision in the ticket, or the ticket stays `needs-triage` with the question.
- **Files:** `docs/specs/0001-ground-up-rebuild/issues/10-account-flows.md`

### 2027-01-01 — Raises lists left out errors the tests raise
- **What went wrong:** The account flows' docstrings omitted the sign-in errors that Cognito's shared codes raise, though a table test raised each one through every flow.
- **Root cause:** Wrote each `Raises:` from the flow's own failures, not from the error table the flow shares.
- **Rule next time:** For each error-category table a method joins, check every class it asserts appears in that method's `Raises:` (§11.4).
- **Files:** `aiorinnai/client.py`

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
