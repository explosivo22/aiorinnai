# Slice 12: docs, smoke script and agent guidance

Status: ready-for-agent

Spec: [0001](../../0001-ground-up-rebuild.md), Delivery item 12.

Stories: 101–104, 106, 108, 112.

Read: CODING_STANDARDS.md §6.3.2, §9.6 and §12.11; MIGRATION.md.

Left by slice 11 (local client), for stories 106 and 112:
- The `list` and `sysinfo` fixtures are real, scrubbed replies (from `scripts/capture_console.py HOST`); so are two `set` confirmations, a number (`console_set.txt`) and a flag (`console_set_flag.txt`). `scripts/capture_console.py HOST --set NAME` resends a listed value unchanged.
- The smoke script should check, on a real Module, that the console confirms `set_priority_status` with the value sent (slice 11's open item). The capture script cannot resend it: `list` shows it as `null`.
