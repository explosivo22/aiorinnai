# Slice 11: local client

Status: resolved

Spec: [0001](../../0001-ground-up-rebuild.md), Delivery item 11.

Stories: 86–90.

Read: the integration's `custom_components/rinnai/local.py`; CODING_STANDARDS.md §8.7 and §12.5.

Checked against app 5.1.1: apk-5.1.1.md §2.5 (2027-01-01). The app has no LAN control: its local API is the module's onboarding SoftAP, and nothing in it talks to TCP port 9798. The integration's `local.py` is the only reference, and it has every command story 88 lists. Its `start_recirculation` takes the duration, where the cloud's sets it with `set_recirculation_duration`; story 88's "same names" needs a shape for that, settled with the maintainer in the slice.

- **Decision (maintainer, 2027-01-01): Recirculation mirrors the cloud client.** The local client has `start_recirculation(status, *, duration=None)` and `set_recirculation_duration(status, *, duration)`. Setting the duration sends `set recirculation_duration N` then `set set_recirculation_enabled false`, as the cloud's payload sets both; a start with a duration sets it first, and starts nothing when that fails. Every reply is checked.
- **Decision (maintainer, 2027-01-01): the local read returns a snapshot that commands take.** `get_status()` returns a new frozen model, `LocalWaterHeater`, with `info` (`WaterHeaterInfo`) and `shadow` (`WaterHeaterShadow`) parsed from the same `list` reply, its `raw` properties, and `temperature_options` and `recirculation_duration_options` as `WaterHeater` has. Commands take it, with the cloud client's names and checks. The durations are the Control-R set: the console reports no Module model.
- **Decision (maintainer, 2027-01-01): Vacation Mode off sends both settings, as the cloud does.** `set schedule_holiday false`, then `set schedule_enabled true`. That the console accepts `schedule_enabled` is unverified.
- **Decision (maintainer, 2027-01-01): system info is raw until a capture.** `get_system_info()` returns `LocalSystemInfo`, which holds the JSON object the console sends as `raw` and no guessed fields. Typed fields follow once a real capture shows the keys; story 87 is met for status and only partly for system info.
- **Decision (maintainer, 2027-01-01): the temperature sends priority status too, as the cloud does.** `set set_priority_status true`, then `set set_domestic_temperature N`. That the console accepts `set_priority_status` is unverified.

*Landed.*
- Agent's notes on what landed:
  - `RinnaiLocalClient(host, *, port=9798, request_timeout=10.0)` in `aiorinnai/local.py`; the reply parsing (`list` properties, the `set` confirmation, the `sysinfo` object) in `aiorinnai/console.py`, tested directly in `tests/test_console.py`. `LocalWaterHeater` and `LocalSystemInfo` are in `models.py`; `parse` now names who sent what it cannot read.
  - Methods: `get_status`, `get_system_info`, `check_connection`, `set_temperature`, `start_recirculation`, `stop_recirculation`, `set_recirculation_duration`, `set_vacation_mode`, `set_operation_enabled`, `request_maintenance_retrieval`. Every command takes the `LocalWaterHeater`, though only the temperature and duration checks read it, so a call is the cloud's with the other client. `set_timezone` has no local twin: story 88 does not list it, and `local.py` never sent it.
  - One command a connection, as `local.py` does. Each `set` must be confirmed with `#? set '<name>' to <value>` naming the value sent, not only the property as `local.py` checked; anything else raises `RinnaiApiError` with the reply, and the command's later sets are not sent.
  - Timing follows `local.py`: wait up to 2 s for the greeting (`monitor`, `help for help`), then a reply ends on close, on the `set` confirmation, on a whole `sysinfo` object, or after 2 s quiet. `local.py`'s separate 5 s wait for the first bytes and 15 s cap are one `request_timeout` over the whole command. A reset after reply lines keeps them, as `local.py`'s fix for slow consoles does; a reset before any is a connection error. Lines are read with `readuntil`, as CODING_STANDARDS.md §8.7 asks, so a last line without a newline counts only when the console closes.
  - The data is read as strictly as the cloud's (story 47): values stay text for the models to read, a `null` set-point stays `None` with no fallback to the reading, a quoted value keeps its spaces, and a reply that is not UTF-8 raises `RinnaiApiError`. `local.py` used floats, fell back, kept a quoted value's first word and replaced bad bytes.
  - Pretty-printed `sysinfo` arrives a line at a time, so an object cut short at the end of the text is waited for rather than taken for the object inside it.
  - The `list` fixture (`tests/fixtures/console_list.txt`) is hand-made from `local.py`, its tests and the integration's local keys; no real reply has been captured.
  - The README still describes 0.5.1; slice 12 rewrites it, local client included.
- **Open for the live tests and the smoke script:** a captured `list` and `sysinfo` reply, to replace the hand-made fixture and type `LocalSystemInfo`; that the console confirms `set_priority_status` and `schedule_enabled`; and whether any `list` value is not the kind its model field expects.
