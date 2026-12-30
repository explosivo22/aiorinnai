# Slice 8: Firmware Update

Status: resolved

Spec: [0001](../../0001-ground-up-rebuild.md), Delivery item 8.

Stories: 78–81.

Read: apk-5.1.1.md §2.4, §2.2 (the `ota-update/latest` POST, which installs rather than reads; see below) and §1.4.

*Landed.*
- The decompiled app corrected apk-5.1.1.md §2.2 and §2.4. No user of app 5.1.1 can start the cloud Firmware Update (`POST /v1/device/{id}/firmware`) from a Water Heater's screen: `btnUpdateDeviceFirmware`, the only way to `ServiceHelper.updateOtaFirmware`, is `gone` in its layout and set GONE in every branch of `OverviewFragment`. The `ota-update/latest` POST that this slice's reading list called the latest-OTA read installs firmware rather than checking for it, and only onboarding sends it, when it has no serial for the Module; with one, onboarding uploads firmware over the Module's access point instead. For an onboarded Module, the app learns of an update from the Module read alone; only onboarding reads the newest version, from S3 with credentials the library does not use.
- **Decision (maintainer, 2026-12-29): status only.** `ModuleStatus.firmware_update_available` is True when an RWM200 reports `ota_upgrade`, as `OverviewFragment.checkFirmwareUpdateStatus` sets `doUpgrade`; it ignores `connected`, as the app does, and is False after a refused read. It stays True while an update installs, as the app polls until `ota_upgrade` clears. With `module.module_firmware_version` this covers story 78; story 79 needs nothing new, since every Water Heater read sends the Module read again. Stories 80 and 81 are deferred, with no method that installs firmware, because app 5.1.1 hides the button that starts one. Recheck the button on the next app version.
- Not offered: the latest version's number, which neither request returns.
