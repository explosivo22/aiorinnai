# Slice 10: account flows

Status: ready-for-agent

Spec: [0001](../../0001-ground-up-rebuild.md), Delivery item 10.

Stories: 20–26.

Read: apk-5.1.1.md §1.2, §1.5, §1.6 and `CreateRinnaiUser` in §3; ADR 0001 (`docs/adr/0001-in-house-async-cognito-srp.md`).

Checked against app 5.1.1: apk-5.1.1.md §1.6 (2027-01-01). Every story has a flow in the app.

- **Decision (maintainer, 2027-01-01): sign-up creates the Account record as the app does.** `sign_up` takes the Account's details and sends Cognito's `SignUp` with the email as the only attribute, then `CreateRinnaiUser` with the trimmed details and `roles: [EndUser]`, before the code is confirmed. The details get the checks `checked_account_details` applies (slice 9).
- **Decision (maintainer, 2027-01-01): every flow checks the email and password as the app does, `sign_in` included.** Each email is trimmed and lowercased; each password must match `^(?=.*?[0-9]).{8,30}$` after trimming, or `RinnaiValidationError` is raised before any I/O. This changes slice 3's `sign_in`, so `MIGRATION.md` and the CHANGELOG say so.
