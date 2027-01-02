# Slice 12: docs, smoke script and agent guidance

Status: ready-for-agent

Spec: [0001](../../0001-ground-up-rebuild.md), Delivery item 12.

Stories: 101–104, 106, 108, 112.

Read: CODING_STANDARDS.md §6.3.2, §9.6 and §12.11; MIGRATION.md.

Left by slice 11 (local client), for stories 106 and 112:
- The `list` and `sysinfo` fixtures (`tests/fixtures/console_*.txt`) are hand-made. Replace them with real replies from `scripts/capture_console.py HOST`, run by the maintainer against a Module on the LAN and reviewed before copying; then type `LocalSystemInfo` from the keys the real `sysinfo` shows.
- The smoke script should check, on a real Module, that the console confirms `set_priority_status` and `schedule_enabled` with the value sent (slice 11's open items).
- Another source of a real `list` reply, only with the maintainer's permission: the Home Assistant integration's diagnostics, which include its local data, through the Home Assistant connection this workspace has.
