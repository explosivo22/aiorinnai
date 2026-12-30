# Issue tracker: Local Markdown

Specs and tickets for this repo live as markdown files under `docs/specs/`, committed to git. Never use GitHub Issues for this repo.

## Conventions

- One spec per effort: `docs/specs/NNNN-<slug>.md`, numbered from `0001` (e.g. `docs/specs/0001-ground-up-rebuild.md`)
- Implementation tickets are one file per ticket at `docs/specs/NNNN-<slug>/issues/NN-<slug>.md`, numbered from `01`, never a single combined tickets file
- Triage state is recorded as a `Status:` line near the top of each spec or ticket file (see `triage-labels.md` for the role strings)
- Comments and conversation history append to the bottom of the file under a `## Comments` heading
- A maintainer's decision is recorded as **Decision (maintainer, date):** with only the option and grounds they chose; reasoning of your own follows it, marked as yours.
- A user story is ticked off by appending ` ✅ slice N` to its line when that slice lands, with any caveat in brackets after it: `… so that X. ✅ slice 3 (except Y)`

## When a skill says "publish to the issue tracker"

Create the next numbered file under `docs/specs/` (a new spec) or `docs/specs/NNNN-<slug>/issues/` (a ticket), creating the directory if needed, and commit it.

## When a skill says "fetch the relevant ticket"

Read the file at the referenced path. The user will normally pass the path or the spec/ticket number directly.

## Wayfinding operations

Used by `/wayfinder`. The **map** is a file with one **child** file per ticket.

- **Map**: `docs/specs/NNNN-<effort>/map.md` (the Notes / Decisions-so-far / Fog body).
- **Child ticket**: `docs/specs/NNNN-<effort>/issues/NN-<slug>.md`, numbered from `01`, with the question in the body. A `Type:` line records the ticket type (`research`/`prototype`/`grilling`/`task`); a `Status:` line records `claimed`/`resolved`.
- **Blocking**: a `Blocked by: NN, NN` line near the top. A ticket is unblocked when every file it lists is `resolved`.
- **Frontier**: scan `docs/specs/NNNN-<effort>/issues/` for files that are open, unblocked, and unclaimed; first by number wins.
- **Claim**: set `Status: claimed` and save before any work.
- **Resolve**: append the answer under an `## Answer` heading, set `Status: resolved`, then add a context pointer (gist + link) under the `## Decisions so far` heading in `map.md`.
