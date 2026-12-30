# Slice 9: Water Heater, Account and Dealer management

Status: resolved

Spec: [0001](../../0001-ground-up-rebuild.md), Delivery item 9.

Stories: 82–85.

Read: apk-5.1.1.md §3 (`UpdateDevice`, `UpdateRinnaiUser`, `UpdateDealerMonitoring`, `MonitorByDealer`) and §3.1.

*Landed.*
- The decompiled app's screens are in apk-5.1.1.md §3.2, new in this slice.
- **Decision (maintainer, 2026-12-30): rename sends the name only,** `UpdateDevice` with the id and the trimmed name, without the timezone PATCH the app's Edit screen sends first; `set_timezone` already sends that half alone, and the app's Save can change an unknown timezone unasked.
- **Decision (maintainer, 2026-12-30): the profile update is the app's personal Save:** every field it sends, any not given keeping the Account's value, the app's checks before any I/O, and a Dealer's Account refused.
- **Decision (maintainer, 2026-12-30): the picker fields (country, state, dialling code) are checked only as present,** as `validateUserProfile` checks them; the library does not copy the pickers' lists.
- **Decision (maintainer, 2026-12-30): Dealer Monitoring is deferred, and the glossary corrected:** the Dealer accepts, declines or cancels.
- Agent's notes on what landed:
  - `rename_water_heater(water_heater, *, name)`: the name must be non-empty after trimming and of `etDeviceName`'s characters (ASCII letters and digits, space, `-`, `_`), checked in `values.checked_water_heater_name`.
  - `update_account(account, *, firstname, lastname, street, city, state, country, zip_code, phone_country_code, phone)` sends `UpdateRinnaiUser` with those nine fields, the id and the unchanged email. A field not given keeps the Account's value as the form shows it: null is empty, and a stored `US` or `CA` is `United States` or `Canada`. The checks are in `values.checked_account_details`. The parameter is `zip_code`, since ruff's builtin-shadowing rule refuses `zip`. `Account` gains `street`, `city`, `state`, `zip`, `country`, `phone_country_code` and `phone`.
  - Phone and zip digits are ASCII only: `etPhoneNumber` is `inputType="number"`, and Java's `\d` in `isZipCodeValid` is ASCII. Lengths are checked on the trimmed value, which is what is sent.
  - Both mutations succeed when the cloud returns the record, as the app checks; a null record raises `RinnaiApiError`.
  - Dealer Monitoring: in app 5.1.1 every request is the Dealer's. Its dashboard lists them with `MonitorByDealer` by its own id, its Requests list accepts or declines, and a monitored Water Heater's Pro overview cancels. No owner's screen reads `Device.monitoring`. Recheck on the next app version.
- **Open for the live tests:** that the cloud accepts a profile whose `country` changes from `US` to `United States`, as every app Save of an older record does.
- Review: both new methods join an error-category table (400, 401, 429, 500, a lost connection), as §12.7 asks. Prose avoids the glossary's "Pro" and "profile": the check is `values.checked_account_details`. The app's `android:digits` sets are named after their string resources and checked by one helper, and the stored-country rule (`values.shown_country`) moved into `values.py` with the other rules.
- Not done: a `TypedDict` for the details (the review's data-clump note). The fields reach the request only through `checked_account_details`, which builds the body in one place.
