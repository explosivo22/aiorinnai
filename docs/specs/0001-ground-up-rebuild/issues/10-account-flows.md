# Slice 10: account flows

Status: resolved

Spec: [0001](../../0001-ground-up-rebuild.md), Delivery item 10.

Stories: 20–26.

Read: apk-5.1.1.md §1.2, §1.5, §1.6 and `CreateRinnaiUser` in §3; ADR 0001 (`docs/adr/0001-in-house-async-cognito-srp.md`).

Checked against app 5.1.1: apk-5.1.1.md §1.6 (2027-01-01). Every story has a flow in the app.

- **Decision (maintainer, 2027-01-01): sign-up creates the Account record as the app does.** `sign_up` takes the Account's details and sends Cognito's `SignUp` with the email as the only attribute, then `CreateRinnaiUser` with the trimmed details and `roles: [EndUser]`, before the code is confirmed. The details get the checks `checked_account_details` applies (slice 9).
- **Decision (maintainer, 2027-01-01): every flow checks the email and password as the app does, `sign_in` included.** Each email is trimmed and lowercased; each password must match `^(?=.*?[0-9]).{8,30}$` after trimming, or `RinnaiValidationError` is raised before any I/O. This changes slice 3's `sign_in`, so `MIGRATION.md` and the CHANGELOG say so.

*Landed.*
- **Decision (maintainer, 2027-01-01): a reset looks the Account up first, as the app does.** `ResetPasswordFragment` sends `GetUserByEmail(email, limit: 10)` before `resetPassword`, and stops with "user not exist" when it finds no record; `start_password_reset` raises `RinnaiAccountNotFoundError` then, and sends no `ForgotPassword`.
- **Decision (maintainer, 2027-01-01): a password is also checked against the characters the app lets anyone type.** Every password field has `ValidationHelper.inputFilter`: ASCII letters, digits and `!@#$%^&*()-_=+.:;,?~|[]{}/`. Any other character raises `RinnaiValidationError`, on `sign_in` too.
- apk-5.1.1.md §1.6 now records both, the code boxes, Change Password's checks, and the request each flow's SDK call sends. §1.1 and §1.5 no longer say the email is passed as typed.
- Agent's notes on what landed:
  - `sign_up(email, password, *, firstname, lastname, street, city, state, country, zip_code, phone_country_code, phone)`, `confirm_sign_up(email, *, code)`, `resend_confirmation_code(email)`, `start_password_reset(email)`, `finish_password_reset(email, *, code, new_password)` and `change_password(*, old_password, new_password)`. Each returns `None` and signs nothing in. The finish takes the email because Amplify keeps it from `resetPassword`, and the library keeps nothing between calls.
  - The checks are in `values`: `checked_email` (trimmed, lowercased, `Patterns.EMAIL_ADDRESS`), `checked_password` (trimmed, the rule and the characters) and `checked_confirmation_code` (six ASCII digits, trimmed). The trimmed password is what is sent, as every screen sends it. Sign-up's details go through `checked_account_details`. Change Password also refuses a new password equal to the old once trimmed (`isPasswordMatch`); the app's other check, the old password against the one saved at login, needs the stored password, which the library does not keep, so Cognito's `NotAuthorizedException` stands for it.
  - `ChangePassword` sends the access token, refreshing first within 5 minutes of expiry, as a request does; it carries no client or secret hash. Every other flow sends the current app client and the secret hash over the email, as `sign_in` does.
  - `ConfirmSignUp` sends `ForceAliasCreation: false`, as `AWSMobileClient._confirmSignUp` passes it.
  - Story 26: Cognito's codes map as for sign-in, through the same table. The flows' own codes (`CodeMismatchException`, `ExpiredCodeException`, `UsernameExistsException`, `InvalidPasswordException`) are `RinnaiApiError` naming the code, as the error tree has no category for them. Cognito answers an already confirmed Account's `ConfirmSignUp` with `NotAuthorizedException`, so that is `RinnaiInvalidCredentialsError`.
  - `CreateRinnaiUser` succeeds when it returns the record, as slice 9's mutations do. If it fails after `SignUp`, the Cognito Account exists without a record, as in the app.
- Review: every flow's `Raises:` names the sign-in errors Cognito's shared codes raise; each email flow has a test that a bad email sends nothing. The reset lookup decides on the first page, as the app does (`get_account` still reads every page, story 29), and `ForgotPassword`'s `InvalidParameterException` is `RinnaiAccountNotConfirmedError`, as `ResetPasswordFragment.resetPasswordObserve` reads it; other flows keep it an API error.
- **Decision (maintainer, 2027-01-01): the flows send none of the SDK's optional extras, as `sign_in` sends none.** `UserContextData` (advanced security), `AnalyticsMetadata` (Pinpoint), `ClientMetadata` and sign-up's `ValidationData` are left out. The live tests check that Cognito accepts the requests without them.
- **Decision (maintainer, 2027-01-01): Change Password sends the typed old password.** The app sends the password saved at login as `PreviousPassword`, and refuses without sending when the typed old password differs from it. The library keeps no password, so it sends the typed one, and Cognito's `NotAuthorizedException` (`RinnaiInvalidCredentialsError`) refuses a wrong one.
- **Open for the live tests:** that Cognito accepts each flow's request without `UserContextData`, and the codes it answers each failure with.
