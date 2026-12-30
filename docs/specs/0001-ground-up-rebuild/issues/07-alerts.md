# Slice 7: Alerts

Status: resolved

Spec: [0001](../../0001-ground-up-rebuild.md), Delivery item 7.

Stories: 72–77.

Read: apk-5.1.1.md §6.1, §6.2, §5.4, and `ErrorByDate` and `ListErrorCodess` in §3.

*Landed.*
- `alerts.py` is the Alert catalogue: `Alert` (`kind`, `code`, `description`), `AlertKind`, and the two tables, generated from the decompiled `Common.allAlertDescription` and `board_error_codes.json` and checked against apk-5.1.1.md §6.1 and §6.2. A code is matched as the app matches it: trimmed, otherwise exact, so `"02"` is not `"2"`. The Control-R table comes first, as the app's Alert History reads it. The board table then explains the codes it lacks: the app shows board messages only on its Pro screen, for codes read over Bluetooth and rewritten first (apk-5.1.1.md §6.2), so using them for cloud codes is this spec's choice (story 75), not the app's. 33 codes are in both tables, 24 with different text; the Control-R text wins.
- `get_alert_history(water_heater_id)` sends `ErrorByDate` with `{serial_id, sortDirection: "DESC"}`, as `AlertDetailFragment` does, and returns `AlertHistoryEntry`s in the cloud's order. It takes the id, as only the id is needed. An unknown id gives an empty history, not `RinnaiNotFoundError` (§7.3.4): the app sends no `GetDevice` first, and `ErrorByDate` answers an unknown id as it answers a Water Heater with no Alerts (unverified), so the library cannot tell them apart without an extra request. It reads one page by default, as the app does, so a poll costs one request; `max_pages` reads more, and `None` the whole history. The maintainer chose this over following every page, as story 29 does for lists, because a long history would cost a request per page on every poll, and recent Alerts are what story 72 asks for. A `max_pages` below 1 is a validation error before any I/O.
- `AlertHistoryEntry` requires `id`, `serial_id` and `updatedAt`, the fields the app's Apollo item declares non-null. `alert` is read as `ErrorHistoryAdapter` reads it: the error code if it is not null, else the warning code, trimmed. The app checks for null only, so a blank error code is an error `Alert` with an empty code, even beside a warning; review found a first draft that counted a blank code as none, against §5.2 rule 9. An entry with both codes null is kept with `alert` None, as the app lists it ("N/A"). The readings at the time of the Alert (`m01`, `m02`, `m04`, `m08`, `operation_hours`) stay in `raw`.
- `WaterHeaterInfo.alerts` is the current error, then the current warning, from `info.error_code` and `info.warning_code`. No screen of the app reads those two fields (apk-5.1.1.md §6.1), so there is no app reading to follow, and blank meaning none is the library's. **Open for the live tests:** what the cloud sends for no fault, and whether history codes come blank or null.
- `ListErrorCodess` is not sent. The Alert screen sends it to fill a cache when that is empty, but only the dealer dashboard's alerts read the cache (`AlertsListFragment`, `MonitorByDealer`), which is out of scope. The Control-R screens describe codes from the static table.
