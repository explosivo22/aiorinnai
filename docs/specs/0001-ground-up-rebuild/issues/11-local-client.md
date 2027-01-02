# Slice 11: local client

Status: resolved

Spec: [0001](../../0001-ground-up-rebuild.md), Delivery item 11.

Stories: 86–90.

Read: the integration's `custom_components/rinnai/local.py`; CODING_STANDARDS.md §8.7 and §12.5.

Checked against app 5.1.1: apk-5.1.1.md §2.5 (2027-01-01). The app has no LAN control: its local API is the module's onboarding SoftAP, and nothing in it talks to TCP port 9798. The integration's `local.py` is the only reference, and it has every command story 88 lists. Its `start_recirculation` takes the duration, where the cloud's sets it with `set_recirculation_duration`; story 88's "same names" needs a shape for that, settled with the maintainer in the slice.

- **Decision (maintainer, 2027-01-01): Recirculation mirrors the cloud client.** The local client has `start_recirculation(status, *, duration=None)` and `set_recirculation_duration(status, *, duration)`. Setting the duration sends `set recirculation_duration N` then `set set_recirculation_enabled false`, as the cloud's payload sets both; a start with a duration sets it first, and starts nothing when that fails. Every reply is checked.
- **Decision (maintainer, 2027-01-01): the local read returns a snapshot that commands take.** `get_status()` returns a new frozen model, `LocalWaterHeater`, with `info` (`WaterHeaterInfo`) and `shadow` (`WaterHeaterShadow`) parsed from the same `list` reply, its `raw` properties, and `temperature_options` and `recirculation_duration_options` as `WaterHeater` has. Commands take it, with the cloud client's names and checks. The durations are the Control-R set: the console reports no Module model.
- **Decision (maintainer, 2027-01-01): Vacation Mode off sends both settings, as the cloud does.** `set schedule_holiday false`, then `set schedule_enabled true`. A real Module confirmed `schedule_enabled` (2027-01-02).
- **Decision (maintainer, 2027-01-01): system info is raw until a capture.** `get_system_info()` returns `LocalSystemInfo`, which holds the JSON object the console sends as `raw` and no guessed fields. Typed fields follow once a real capture shows the keys; story 87 is met for status and only partly for system info.
- **Decision (maintainer, 2027-01-01): the temperature sends priority status too, as the cloud does.** `set set_priority_status true`, then `set set_domestic_temperature N`. A real Module confirmed `set_priority_status` (2027-01-02).

- **Decision (maintainer, 2027-01-02): a `set` is confirmed only with the value sent.** `#? set '<name>' to <value>` must name the value the command sent, not only the property as `local.py` checked, so a clamped or rewritten value raises `RinnaiApiError`. The live test shows whether a real console writes values another way.
- **Decision (maintainer, 2027-01-02): a quoted value keeps its spaces.** `wifi_ssid: 'Home Net'` is `Home Net`; `local.py` kept the first word.
- **Decision (maintainer, 2027-01-02): one timeout for each console command.** `request_timeout` (10 s) covers connecting, the greeting and the reply, in place of `local.py`'s 10 s connect, 5 s first reply and 15 s cap; a reply not whole by then raises `RinnaiConnectionError` rather than being used half-read.
- **Decision (maintainer, 2027-01-02): `LocalWaterHeater.raw` holds text.** Each number stays as the console listed it (`"2412"`), with `true`, `false` and `null` read; `local.py` made numbers ints and floats. The integration converts the raw-only keys it uses.
- **Decision (maintainer, 2027-01-02): the `+` marker is dropped from every value.** The real console writes `name:+ value` for many properties; the `+` is dropped before any value, in `raw` too, where `local.py` dropped it only for `set_domestic_temperature` and `schedule_holiday` and read the rest as `"+"`.
- **Decision (maintainer, 2027-01-02): a known greeting ends at once, and closing waits at most 1 s.** The greeting ends at its `help for help` line, or after `local.py`'s 0.5 s of quiet for any other; closing the connection is bounded, as CODING_STANDARDS.md §8.3.2 asks, where `local.py` waited without limit.

*Landed.*
- Agent's notes on what landed:
  - `RinnaiLocalClient(host, *, port=9798, request_timeout=10.0)` in `aiorinnai/local.py`; a port outside 1–65535 raises `RinnaiValidationError`. The reply parsing (`list` properties, the `set` confirmation, the `sysinfo` object) is in `aiorinnai/console.py`, tested directly in `tests/test_console.py`. `LocalWaterHeater` and `LocalSystemInfo` are in `models.py`; `parse` now names who sent what it cannot read. GLOSSARY.md has **Console**; CODING_STANDARDS.md §5.2.1, §6.3.1 and §8.7 now cover the LAN client.
  - Methods: `get_status`, `get_system_info`, `check_connection`, `set_temperature`, `start_recirculation`, `stop_recirculation`, `set_recirculation_duration`, `set_vacation_mode`, `set_operation_enabled`, `request_maintenance_retrieval`. Every command takes the `LocalWaterHeater`, though only the temperature and duration checks read it, so a call is the cloud's with the other client. `set_timezone` has no local twin: story 88 does not list it, and `local.py` never sent it.
  - Reading follows `local.py` except where decided above: one connection a console command; chunks read until the console closes, goes quiet for 2 s, has confirmed the set anywhere in its reply, or has sent a whole `sysinfo` object; a reset after part of a reply keeps that part; `true`, `false` and `null` in any case; a leading `+` dropped (see *Landed with the real capture* for the change to every value). A last line without a newline counts. Lines that are the greeting, an echo of the command or blank are not the reply.
  - The data is read as strictly as the cloud's (story 47): a `null` set-point stays `None` with no fallback to the reading, and a reply that is not UTF-8 raises `RinnaiApiError`. A host that cannot be a host name is a connection error; messages name the Module's console, not its address (§10).
  - `SENSITIVE_KEYS` gains `serial-number` (the `sysinfo` object's serial, which the integration's diagnostics redact).
  - Pretty-printed `sysinfo` arrives a line at a time, so an object cut short at the end of the text is waited for rather than taken for the object inside it.
  - Not tested: that a socket's own `ETIMEDOUT` is a connection error rather than quiet; the public seam cannot produce one.
  - The README still describes 0.5.1; slice 12 rewrites it, local client included.
*Landed with the real capture* (the maintainer ran `scripts/capture_console.py` against their Module, 2027-01-02):
- The real `list` writes `name:+ value` for 6 properties (`set_domestic_temperature`, `schedule`, `schedule_enabled`, `schedule_holiday`, `timezone`, `module_log_level`), so each one parsed as `"+"` and `get_status` raised `RinnaiApiError`. The `+` is now dropped from every value (decision above).
- The real greeting is `# monitor` and `#   help for help`; the client matched it without the `#` and so waited the 0.5 s of quiet. It now ignores a leading `#`, and the greeting ends at its last line. `list` is not echoed.
- `tests/fixtures/console_list.txt` and `console_sysinfo.txt` are now the real replies, scrubbed: the Module's ids, addresses and Wi-Fi network are pseudonyms (`local_ip-3`, `serial-number-5`).
- `LocalSystemInfo` is typed from the real keys: `version`, `firmware_version`, `serial_number`, `ayla_dsn`, `mac_address`, `local_ip`, `boot_flag`, `boot_timestamp` and `boot_date`, each optional; `aws` is only in `raw`. A reply with no `sysinfo` object raises `RinnaiApiError`. `raw` is out of equality, as on the other models.
- `SENSITIVE_KEYS` gains `ayla-dsn`, `mac-address`, `local-ip` and `uuid` (in `sysinfo.aws`), and loses `serial_number`, which neither reply sends.
- The real `list` sends `heater_serial_number` and `model` as `null`, so `info.serial_number` and `info.model` are `None` on this Module; the serial is in `get_system_info().serial_number`.
- The capture script's scrub missed quoted values shorter than 4 characters (a short SSID) and the `sysinfo` keys above; it now replaces every sensitive value wherever it stands quoted.
- A `set` capture (`scripts/capture_console.py --set set_domestic_temperature`, sending the listed 130 back) answered `#? set 'set_domestic_temperature' to 130 (0x82)`: the value as sent, then its hex, as `local.py`'s tests had it. `console.acknowledges` reads it as confirmed; it is `tests/fixtures/console_set.txt`, and the fake console now answers in that form.
- A second capture (`--set schedule_enabled`, sending the listed `true` back) answered `#? set 'schedule_enabled' to true`: a flag has no hex. So the console accepts `schedule_enabled`, which `local.py` never sent; it is `tests/fixtures/console_set_flag.txt`.
- The maintainer ran `set_temperature(status, temperature=<the current set-point>)` against their Module (2027-01-02): it returned, so the console confirmed `set_priority_status true` and the set-point with the values sent. Nothing from slice 11 is left unverified on a real Module.
