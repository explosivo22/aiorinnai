# Slice 6: Recirculation Schedules

Status: resolved

Spec: [0001](../../0001-ground-up-rebuild.md), Delivery item 6.

Stories: 59–66, and 29 for schedule pages.

Read: apk-5.1.1.md §4.1, the schedule mutations in §3, and §3.1; the slice 2 open note on retrying a create.

*Landed.*
- The decompiled app corrected apk-5.1.1.md §4.1, which is rewritten. Create and edit PATCH the shadow **first** and send the mutation only once that is accepted, so the library does the same. Toggle and delete send their mutation alone. The app makes the schedule's id, a random UUID, and the library does too. An edit sends every field but `active`.
- `values.py` holds the encoding (`Weekday`, `TimeWindow`, `encode_days`/`decode_days`, `encode_window`/`decode_window`), the app's checks (`checked_schedule`) and its window test (`runs_at`). Days are written Sunday first, the picker's order on a US phone. Times are read in `HH:mm` and in the older `hh:mm a` the app still reads, and written in `HH:mm`. A day whose number does not match its abbreviation is refused, though the app reads only the abbreviation.
- `days` and `times` must each be a list of exactly one string, as the app writes and reads them. A schedule with more windows is one the app never made, so it raises `RinnaiApiError` rather than being guessed at.
- Schedules are a field of the snapshot, `WaterHeater.schedule` (the cloud's name), parsed strictly with the rest of the Water Heater. A schedule the library cannot read fails the whole read (story 47). `None` when the cloud sends a null connection.
- The client methods are `create_recirculation_schedule`, `update_recirculation_schedule`, `set_recirculation_schedule_active` and `delete_recirculation_schedule`. Create and update take `now`, the clock the window test and `schedule_date` use. It defaults to this machine's local time, as the app uses the phone's. MIGRATION.md tells the integration to pass Home Assistant's time.
- The window test works to the minute, with both ends included. The app compares instants whose seconds come from whenever its calendars were made, which cannot be reproduced.
- Fixed in passing: the command tests minted the expected ID token again for each check, so a second boundary between mint and check made them fail now and then. They now share one token set.
- **Open for the live tests:** that AppSync refuses a repeated create id, and that an edit without `active` keeps it.
- Review: the checks now match the app's screen. A name may hold only the characters its field allows (`valid_input_with_special_char`, one line). On an RWM200 the time pickers step by 15 minutes, so times must fall on a quarter hour there; `WaterHeater.recirculation_schedule_minute_step` publishes the step, following `module.model` as the duration options do. An update whose schedule names another Water Heater is a validation error, since it would move the schedule.
- Review: the app's edit screen checks "now inside the window" against the moment the screen opened rather than the stored start, unless the user picks the start again (`initView`), so an edit can start Recirculation before the window opens. The library checks the real window for edits too, as it does for creates. apk-5.1.1.md §4.1 records the difference.
- Review: create, update and set-active return the saved schedule; see **Methods take Water Heater snapshots**. CODING_STANDARDS.md §4.3.2, §6.4.2 and §7.3.1 now say so. Public parameters say `recirculation_schedule`, as the glossary avoids a bare "schedule"; `WaterHeater.schedule` keeps the cloud's name.
- Not done: `{}` days still read as none. The app's list shows such a schedule with no days rather than failing, so refusing it would fail a read the app manages.
