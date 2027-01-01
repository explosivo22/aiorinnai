# Triage Labels

The skills speak in terms of five canonical triage roles. This file maps those roles to the actual label strings used in this repo's issue tracker.

| Label in mattpocock/skills | Label in our tracker | Meaning                                  |
| -------------------------- | -------------------- | ---------------------------------------- |
| `needs-triage`             | `needs-triage`       | Maintainer needs to evaluate this issue  |
| `needs-info`               | `needs-info`         | Waiting on reporter for more information |
| `ready-for-agent`          | `ready-for-agent`    | Fully specified, ready for an AFK agent  |
| `ready-for-human`          | `ready-for-human`    | Requires human implementation            |
| `wontfix`                  | `wontfix`            | Will not be actioned                     |

When a skill mentions a role (e.g. "apply the AFK-ready triage label"), use the corresponding label string from this table. This repo tracks work locally, so "applying a label" means setting the `Status: <label>` line near the top of the spec or ticket file; never create GitHub labels.

A ticket whose stories describe Rinnai API behaviour gets `ready-for-agent` only after it is checked against the decompiled app (`CODING_STANDARDS.md` §5.2 rule 9): what the app does is written into `docs/reference/`, the ticket carries a `Checked against app <version>: <section>` line, and every place the stories and the app disagree is a question for the maintainer, answered in the ticket as a decision. Until then it stays `needs-triage`.

Edit the "Label in our tracker" column to match whatever vocabulary you actually use.
