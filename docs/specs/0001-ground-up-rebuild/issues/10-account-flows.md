# Slice 10: account flows

Status: needs-triage

Spec: [0001](../../0001-ground-up-rebuild.md), Delivery item 10.

Stories: 20–26.

Read: apk-5.1.1.md §1.2, §1.5, §1.6 and `CreateRinnaiUser` in §3; ADR 0001 (`docs/adr/0001-in-house-async-cognito-srp.md`).

Checked against app 5.1.1: apk-5.1.1.md §1.6 (2027-01-01). Every story has a flow in the app. Open for the maintainer:

- **Sign-up also creates the Account record.** The app sends `CreateRinnaiUser` (name, address, phone, `roles: [EndUser]`) straight after Cognito's `SignUp`, before the code is confirmed. Without it, `get_account` finds no record for the new Account. Should `sign_up` take those details and send both, as the app does?
- **Email and password checks, slice 3 included.** The app trims and lowercases every email, and checks every password, at sign-in too, against 8–30 characters with a digit. `sign_in` sends the email as given and refuses only an empty value. Should every flow, `sign_in` included, check as the app does?
