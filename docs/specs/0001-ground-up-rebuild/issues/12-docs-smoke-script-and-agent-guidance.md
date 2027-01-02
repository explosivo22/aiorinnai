# Slice 12: docs, smoke script and agent guidance

Status: ready-for-agent

Spec: [0001](../../0001-ground-up-rebuild.md), Delivery item 12.

Stories: 101–104, 106, 108, 112.

Read: CODING_STANDARDS.md §6.3.2, §9.6 and §12.11; MIGRATION.md.

Left by slice 11 (local client), for stories 106 and 112:
- The `list` and `sysinfo` fixtures are real, scrubbed replies (from `scripts/capture_console.py HOST`); so are two `set` confirmations, a number (`console_set.txt`) and a flag (`console_set_flag.txt`). `scripts/capture_console.py HOST --set NAME` resends a listed value unchanged.
- Every console command slice 11 sends has been confirmed on the maintainer's Module (2027-01-02). `scripts/try_local.py` repeats that check: it sends the listed set-point back with `set_temperature`, and sends nothing unless priority status is already on. Build the local part of the smoke script from it. Both live scripts read the Module's address from `.local/module-host` (`scripts/module_host.py`).
