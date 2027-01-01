# Rinnai Central Android APK: cloud API findings

- **APK:** `.github/apks/com.rinnai.central.apk`, package `com.rinnai.central`, `VERSION_NAME 5.1.1`, `VERSION_CODE 358` (`com.rinnai.central.BuildConfig`). SHA-256 `0e58a4d18f2988ade29e5d289b5e205ac2f0d0965a1adc4d03eed60669a43ae3`.
- **Method:** REA (JADX provider: `search_android_classes`, `inspect_android_class`, `inspect_android_method`). Bulk decompilation used the JADX engine that ships inside REA (`~/.local/share/rea/jadx-headless-mcp-0.7.1-all.jar`, driven through its `jadx.api.JadxDecompiler` API). The bulk run covered `com.rinnai.*`, `com.amplifyframework.datastore.generated.*`, and the obfuscated packages `n9.*` (Apollo GraphQL operations), `p9.*` (GraphQL input types and enums), `q7.*` (Apollo runtime) and `bm.a0`/`bm.b0` (OkHttp Request/RequestBody). JSON assets and `classes*.dex` were unzipped and read with `strings`. Nothing from the APK was executed.
- **Legend:** **[C]** = confirmed in decompiled code or assets (the source is cited). **[I]** = inferred, not proven.

## 0. Framework

**[C]** Native Android app written in Kotlin. There is no `index.android.bundle`, Hermes, Flutter `libapp.so` or Xamarin assembly. It uses:
- AWS Amplify Android (Auth with the Cognito plugin, Storage with S3) plus the legacy `AWSMobileClient`.
- Apollo Kotlin (`p7.b` = ApolloClient, `com.dss.apollo.*Query` = `n9.*`) for AppSync GraphQL.
- OkHttp **5.3.2** (string `okhttp/5.3.2`), so the default `User-Agent` is `okhttp/5.3.2`. The app sets no custom User-Agent anywhere.
- Retrofit with Gson for the newer product lines (REHP/RJHP/RCB/Pro).
- Firebase (Analytics, Perf, Crashlytics, Messaging).

The app covers several product lines:
- **"medusa" / RWM ("Control-R" / RWM200 Wi-Fi module):** tankless water heaters. This is the product aiorinnai targets.
- **REHP:** electric heat pump water heater.
- **RJHP:** Rinnai Japan heat pump (Midea OBM).
- **RCB:** boiler/combi.
- **i-Series:** "Pro" professional features.

Product flags live in `com.rinnai.central.configuration.Environment` (`isREHPEnabled`, `isRCBEnabled`, `isRJHPEnabled`, `isPro2Enabled`).

**[C] Kotlin string helpers.** R8 renames the Kotlin standard library's `kotlin.text.StringsKt` methods, so the app code calls them by one or two letters. These are decoded from `sources/kotlin/text/` (the decompile includes `kotlin.text.`); the names hold for this build only.

| Call | Kotlin | Note |
|---|---|---|
| `StringsKt.D(a, b, ignoreCase)` | `a.equals(b, ignoreCase)` | Whole-string equality, untrimmed; **not** `contains`. |
| `StringsKt.j1(s)` | `s.trim()` | Whitespace at both ends. |
| `StringsKt.m0(s)` | `s.isBlank()` | |
| `StringsKt.t(s)` | `s.toIntOrNull()` | Radix 10. |

---

## 1. Authentication

### 1.1 Cognito constants [C] (`assets/amplifyconfiguration.json`, `assets/awsconfiguration.json`)

```
Region:                 us-east-1
User pool id:           us-east-1_OcwpRQbMM
App client id:          42iagb39nn9vukjmphb9tda8g8
App client secret:      1qr15pqvv1plh1i318nbi8s8rahcd9ghdv79dhhgsv9mrj3hklmk   (public app constant shipped in the APK)
Identity pool id:       us-east-1:40440ee3-8d00-432c-9e92-a5f9901eb044
authenticationFlowType: USER_SRP_AUTH
usernameAttributes:     []  (the username is the e-mail, which every screen trims and lowercases first, §1.6)
signupAttributes:       [EMAIL]; verificationMechanisms [EMAIL]; mfaConfiguration OFF
passwordPolicyMinLength 8
UserAgent (config):     "aws-amplify-cli/2.0"
```

- **[C]** The app client has a **client secret**. Every Cognito call (InitiateAuth / RespondToAuthChallenge / refresh) therefore needs `SECRET_HASH = Base64(HMAC_SHA256(key=client_secret, msg=username + client_id))`; see §1.5 for which username each call uses.
- **[C]** **Difference from the current library.** `aiorinnai/const.py` uses `CLIENT_ID = "5ghq3i6k4p9s7dfu34ckmec91"`, which does not appear anywhere in this APK. It is the app client of the older React Native app (the library also sends `x-amz-user-agent: aws-amplify/3.4.3 react-native`). It may still work, but the current official app uses `42iagb39nn9vukjmphb9tda8g8` plus the secret.

### 1.2 Login flow [C] (`com.rinnai.central.helper.ServiceHelper.authLogin`, lines ~1135-1475)

1. `Amplify.Auth.signOut()`, then `Amplify.Auth.signIn(email, password)`. The flow is SRP (USER_SRP_AUTH, from config).
2. Error mapping is done by substring match on the exception text: `UserNotFoundException` → "user not exist", `NotAuthorizedException` → "incorrect credentials", `UserNotConfirmedException` → resend confirmation code / OTP dialog, "number of allowed operation has exceeded" → "attempt limit exceeded, try after some time", "unable to resolve host" → internet error.
3. After sign-in the app runs `GetUserByEmail(email, limit: 10)` over GraphQL (`n9.i`) and takes `items[0]`. Its `roles` decide Dealer vs EndUser (`p9.v` enum).
4. `getDeviceToken`: `Amplify.Auth.fetchAuthSession()`, then `AWSCognitoAuthSession.userPoolTokens.idToken`, stored as `Common.deviceToken`. **The "device token" used for every REST call is the Cognito ID token, not the access token.**

### 1.3 Token refresh [C] (`helper/TokenManager.java`, `helper/TokenExpiry.java`)

- A background loop runs every `REFRESH_INTERVAL_MS = 3_300_000` (55 min). It checks whether the ID token is near expiry. `TokenExpiry.isNearExpiry` decodes the JWT `exp` with the regex `"exp"\s*:\s*(\d+)`, using `EXPIRATION_OFFSET_SEC = 300` (5 minutes).
- Refresh calls `AWSMobileClient.getInstance().getTokens()`, takes the ID token, and updates `Common.deviceToken`. On error it calls `SessionExpiryNotifier.notifySessionExpired()`, which forces a re-login.
- Retry backoff: `retryDelayMs = clamp(base << min(failures, 4), base, max)` with `RETRY_BASE_DELAY_MS = 30_000` and `RETRY_MAX_DELAY_MS = 300_000`. A mutex (`refreshMutex`) makes sure only one refresh runs at a time.
- It re-runs on network-available callbacks.
- `AuthInterceptor` / `REHPAuthInterceptor` (Retrofit clients): on **HTTP 401** they call `TokenManager.refreshTokenBlocking()` and retry the request **once** with the new token.

### 1.4 API keys / headers [C] (`configuration/Environment.java`; the current environment is `AppEnvironment.PRODUCTION`)

These are production values. They are public, hard-coded in the APK. Keys the library does not send are shortened to their first and last characters, so secret scanners stop flagging them; read the full values from `configuration/Environment.java` after decompiling.

| Purpose | Getter | Production value | Header |
|---|---|---|---|
| AppSync GraphQL | `getGraphqlApiKey` | `da2-dm2g4rqvjbaoxcpo4eccs3k5he` | `x-api-key` |
| Legacy/"old" shadow API (`apiBaseURL`) | `getApiToken` | `XnP3…zKg` | `x-api-key`. Used only by `NetworkInstance.getInstance*`; the shadow PATCH/GET in ServiceHelper sends **no** api key. |
| OTA firmware (`otaUpdateBaseURL`) | `getOtaXApiToken` | `aQH0…Ru4` | `x-api-key` |
| Pro force-update / app version | `getProForceUpdateApiToken` | `aQH0…Ru4` | `X-API-Key` |
| REHP / RCB (`prod.iotapi-rinnai.us/v1/`) | `getRehpApiToken` / `getRcbApiToken` | `aQH0…Ru4` | `X-API-Key` |
| Pro2 (`api.rinnai.us/prod/`) | `getPro2ApiToken` | `XnP3…zKg` | `x-api-key` |
| RJHP (Rinnai Japan cloud) | `getRjhpApiToken` | `4SiS…Ec0` | `X-API-Key` |

- **[C]** `Environment.getAccesskey()` / `getSecKey()` return **AES-encrypted AWS IAM access-key/secret pairs**, decrypted at runtime by `Constants.decryptAES`. They SigV4-sign the device-lookup API, read S3 (`content.rinnai.us` carousel and troubleshooting files) and send SES e-mail. **Values deliberately not reproduced here.** They are long-lived cloud credentials, and a client library must not use them. The library does not need them (see §2.3).
- The dev/staging AppSync keys and URLs exist too (dev `kekkmswjfjajzkqlrrqlsuvw3a…`, staging `4hkpex6czfgmtfgqqc456o5wdm…`). They are listed in §2.6 for completeness only.

---

### 1.5 SRP maths and challenge fields [C] (`com.amazonaws.mobileconnectors.cognitoidentityprovider.CognitoUser` and its inner `AuthenticationHelper`, `util.Hkdf`, `util.CognitoSecretHash`)

Amplify Android 1.x signs in through `AWSMobileClient`, which runs the AWS Android SDK's `CognitoUser` (reached through `continuations.AuthenticationContinuation`). The names are not obfuscated. This is the reference for `aiorinnai/srp.py`; a third-party library such as pycognito checks the maths, not parity with the app.

**Padding.** Every number is hashed as Java `BigInteger.toByteArray()`: minimal big-endian two's complement, so a positive number gains a `00` byte when its top bit is set (`_pad_hex` in `srp.py`). Hex from the challenge is parsed with `new BigInteger(hex, 16)` first, so leading zeros in `SALT` or `SRP_B` do not count.

| Value | App code |
|---|---|
| N, g | RFC 5054 3072-bit group (`HEX_N`), g = 2 |
| k | `H(pad(N) ‖ pad(g))` |
| a | `new BigInteger(1024, SecureRandom) mod N`, redrawn while `g^a mod N == 0` |
| SRP_A | `A.toString(16)`: lowercase, **unpadded** |
| u | `H(pad(A) ‖ pad(B))`; aborts if u == 0 ("Hash of A and B cannot be zero") |
| B check | aborts if `B mod N == 0` ("SRP error, B cannot be zero") |
| x | `H(pad(salt) ‖ H(poolName ‖ USER_ID_FOR_SRP ‖ ":" ‖ password))`, UTF-8; poolName is the part of the pool id after `_` (`OcwpRQbMM`) |
| S | `(B − k·g^x)^(a + u·x) mod N` |
| key | HKDF-SHA256, salt = `pad(u)`, ikm = `pad(S)`, info = `"Caldera Derived Key"`, 16 bytes (one block: `HMAC(prk, info ‖ 0x01)`) |
| TIMESTAMP | `SimpleDateFormat("EEE MMM d HH:mm:ss z yyyy", Locale.US)` in UTC: day not padded, zone printed `UTC` |
| signature | `Base64(HMAC_SHA256(key, poolName ‖ USER_ID_FOR_SRP ‖ base64decode(SECRET_BLOCK) ‖ TIMESTAMP))` |

**InitiateAuth** (`initiateUserSrpAuthRequest`): `AuthFlow USER_SRP_AUTH`, `AuthParameters` `USERNAME` = the email as the login screen passes it (trimmed and lowercased, §1.6), `SRP_A`, `SECRET_HASH` over the email, and `DEVICE_KEY` (the key remembered from Cognito device tracking; unset until a device is confirmed, and the library sends none).

**RespondToAuthChallenge** (`userSrpAuthRequest`): `ChallengeName` and `Session` from the challenge; `ChallengeResponses` `USERNAME` = the challenge's `USERNAME` (not the email), `PASSWORD_CLAIM_SECRET_BLOCK` (echoed), `PASSWORD_CLAIM_SIGNATURE`, `TIMESTAMP`, `SECRET_HASH` recomputed over the challenge's `USERNAME`, and `DEVICE_KEY` as above. The challenge's `USERNAME` is also the username every later refresh's `SECRET_HASH` uses (`updateInternalUsername`).

**SECRET_HASH** (`CognitoSecretHash.getSecretHash`): `Base64(HMAC_SHA256(key=client_secret, msg=username ‖ client_id))`, UTF-8; null when the client has no secret.

### 1.6 Account flows [C] (re-checked in the decompiled APK 2027-01-01; `features/common/authentication/`, `features/common/sidemenu/viewmodel/ChangePasswordViewModel`)

Every flow calls Amplify Android 1.x `Amplify.Auth`, so the Cognito requests are Amplify's. Every email is trimmed and lowercased (`Locale.ROOT`) before use: on the registration, reset and login screens.

**Password rule** (`ValidationHelper.isPasswordValid`, used by `validatePassword`, `validateNewPassword` and `validatePasswordLogin`): the trimmed password matches `^(?=.*?[0-9]).{8,30}$`, so 8 to 30 characters with at least one digit. The login screen applies it too, before it signs in (`LoginViewModel.validateAndLogin`, which also checks the email by `validateEmailId`).

**Password characters** (re-checked 2027-01-01): every password field has `ValidationHelper.inputFilter`, which drops any typed character that `isValidCharacter` refuses: it allows only ASCII letters, digits and `!@#$%^&*()-_=+.:;,?~|[]{}/` (`isSpecialCharacter`). The fields are `etPassword` on login (`LoginFragment`), `etPassword` and `etConfirmPassword` on registration (`UserRegistrationFirstStepFragment`), `etChooseNewPassword` and `etConfirmNewPassword` on the reset code screen (`EnterEmailCodeFragment`), and `etEnterOldPassword`, `etChooseNewPassword` and `etConfirmNewPassword` on Change Password (`ChangePasswordFragment`). So the app never sends a password with any other character, a space included.

**Confirmation code**: six boxes in `fragment_enter_email_code.xml`, each `maxLength="1"` with `android:digits="0123456789"`, joined; `validateConfirmCode` wants six characters once trimmed.

| Flow | App code | What it sends |
|---|---|---|
| Sign up | `UserRegistrationSecondStepViewModel.registration` | `signUp(email, password, AuthSignUpOptions.userAttribute(email, email))`: the email is the only attribute. |
| Account record | `UserRegistrationSecondStepViewModel.saveProfile`, run from the sign-up success observer (`UserRegistrationSecondStepFragment.userRegistrationStatus`) | `CreateRinnaiUser` with `email`, `firstname`, `lastname`, `street`, `city`, `state`, `country`, `zip`, `phone_country_code`, `phone` (each trimmed) and `roles: [EndUser]`. It goes straight after `signUp`, before the code is confirmed, with the AppSync API key. |
| Confirm sign-up | `EnterEmailCodeViewModel.confirmSignUp` | `confirmSignUp(email, code)`; the code is the six digits joined. |
| Resend code | `EnterEmailCodeViewModel.resendSignUpCode`, `RegistrationCompleteViewModel`, and `ServiceHelper.authLogin` on `UserNotConfirmedException` | `resendSignUpCode(email)`. |
| Start reset | `ResetPasswordFragment.onClick` (`btnSend`), then `ResetPasswordViewModel.resetPassword` (also the code screen's resend) | First `GetUserByEmail(email, limit: 10)`: no items shows `user_not_exist` and sends nothing; a first item leads to `resetPassword(email)`. On failure (`resetPasswordObserve`), Amplify's `InvalidParameterException` message, "One or more parameters are incorrect.", is shown as `account_not_verified` (verify the Account before resetting). |
| Finish reset | `EnterEmailCodeFragment` `btnReset`, then `EnterEmailCodeViewModel.confirmResetPassword` | `confirmResetPassword(newPassword, code)`, Amplify 1.x's order: the new password (trimmed) and the code; Amplify keeps the username from `resetPassword`. The screen checks the new password by the rule and against its confirmation. |
| Change password | `ChangePasswordViewModel.updatePassword`, signed in | `updatePassword(oldPassword, newPassword)`, where `oldPassword` is the password saved at login (`session.getDataByKey("password")`, `ChangePasswordFragment.onViewCreated`), not the typed one. The screen (`ChangePasswordFragment.onClick`) checks, in order: the old password non-empty and equal to the one saved at login; the new one by the rule; its confirmation; the new one different from the old once both are trimmed (`isPasswordMatch`, `enter_passwords`). |

**What the SDK sends** (`AWSMobileClient`, `CognitoUserPool.signUpInternal`, `CognitoUser`). Every flow but Change Password sends `ClientId`, `Username` = the email and `SecretHash` over it. `SignUp` adds `Password` and `UserAttributes` `[{Name: email, Value: email}]`; `ConfirmSignUp` adds `ConfirmationCode` and `ForceAliasCreation: false` (`AWSMobileClient._confirmSignUp`); `ResendConfirmationCode` and `ForgotPassword` add nothing; `ConfirmForgotPassword` adds `ConfirmationCode` and `Password`. `ChangePassword` (`changePasswordInternal`) sends only `PreviousPassword`, `ProposedPassword` and `AccessToken`. The SDK also attaches `UserContextData` (advanced security), `AnalyticsMetadata` (when Pinpoint is set up), `ClientMetadata` and, for sign-up, `ValidationData`; the library sends none of them, as its sign-in sends no `UserContextData` or `DEVICE_KEY` (maintainer decision, 2027-01-01, ticket 10).

Dead code, not app behaviour: `EnterEmailCodeFragment.confirmResetPassword()` confirms a reset with the fixed password `"NewPassword123"`, but only from `btnSend`, which the reset screen hides (`btnSend.setVisibility(8)` when `Common.confirmCode` is false). `ResetPasswordChooseNewFragment` (`reenter_password`), which calls `updatePassword`, has no navigation action leading to it.

The Dealer's registration (`ProUserRegistrationSecondStepViewModel`) signs up the same way but adds Salesforce calls; it is out of scope with the rest of the Dealer's screens (§3.2).

## 2. Endpoints

### 2.1 AppSync GraphQL [C]

- `POST https://s34ox7kri5dsvdr43bfgp6qh6i.appsync-api.us-east-1.amazonaws.com/graphql` (`Environment.getGraphqlBasicLink`, PRODUCTION).
- **Auth: API key only.** `helper/NetworkInstance.AuthorizationInterceptor` adds just `x-api-key: da2-dm2g4rqvjbaoxcpo4eccs3k5he`. There is no `Authorization` header, even though amplifyconfiguration lists `AMAZON_COGNITO_USER_POOLS` as the default mode; the Apollo client never uses Amplify API.
- Body: standard `{"query": ..., "operationName": ..., "variables": {...}}` (Apollo Kotlin).
- Client: `NetworkInstance.getApolloClient()` = Apollo with OkHttp `HttpClientFactory.cloudBuilder()`. OkHttp default timeouts apply (10 s connect/read/write). There is no retry interceptor.
- **[C]** There are **no GraphQL subscriptions** in app code: no `subscription` documents, and the MQTT/AWS IoT classes come only from bundled SDKs and are never referenced by `com.rinnai.*`.

### 2.2 Device shadow REST API ("old" API) [C] (`helper/ServiceHelper`)

`apiBaseURL` (PRODUCTION) = **`https://prod.iotapi-rinnai.us/old`** (`Environment.getApiBaseURL`). Staging = `https://rmkyygwdf1.execute-api.us-east-1.amazonaws.com/Prod`; dev = `https://uyy77zo7y9.execute-api.us-east-1.amazonaws.com/Production`.

| Operation | Method / URL | Headers | Body | Source |
|---|---|---|---|---|
| Update shadow (send command) | `PATCH {apiBaseURL}/thing/{thing_name}/shadow` | `Authorization: Bearer <Cognito ID token>` | JSON object of desired attributes (e.g. `{"set_priority_status":true,"set_domestic_temperature":120}`). The body is built with `RequestBody.create(String, mediaType=null)`, so OkHttp sends **no Content-Type header**. | `ServiceHelper.updateDeviceShadow(JSONObject[, thingName])`; `bm.a0$a.p()` = `o("PATCH", body)` |
| Shadow / connection status | `GET {apiBaseURL}/shadow/serial/{serial}` | `Authorization: Bearer <ID token>` | none | `ServiceHelper.deviceConnected` |
| OTA "latest" install (RWM, onboarding only; **not a check**) | `POST {apiBaseURL}/thing/{info.name}/ota-update/latest?thing={info.name}&version=latest` | `Authorization: Bearer <ID token>` | empty form body | `UpdateFirmwareFragment.updateFirmWare`, `UpdateFirmwareViewModel.updateDeviceFirmware`; see §2.4 |

- **[C]** `{thing_name}` comes from `Device.thing_name` (GraphQL). The overload with an explicit `thingName` is used during onboarding and edit-device. `{serial}` is `Device.id`: the app passes `selectedDeviceDetail.l()`, which maps to `id` (see the n9 mapping in §5).
- **[C]** The response of `GET /shadow/serial/{serial}` is a JSON object. `DashboardFragment` and `ShadowResponseParser.parseConnected` read these keys:
  - `connected` (bool)
  - `thingName` (string)
  - `module_model` (string; equal to `"RWM200"` ignoring case, untrimmed (`StringsKt.D`, §0), marks the newer module; any other value, a longer one such as `"RWM200-B"` included, is shown as `"Control-R"`)
  - `module_firmware_version` (string)
  - `ota_upgrade` (bool, a firmware upgrade is available or in progress)

  `parseConnected` treats the device as online only when `connected == true` and `thingName` is not blank. Any non-200 status means not connected.
- **[I]** The current library's `SHADOW_ENDPOINT_PATCH = https://698suy4zs3.execute-api.us-east-1.amazonaws.com/Prod/thing/{thing_name}/shadow` and `COMMAND_URL = https://d1coipyopavzuf.cloudfront.net/api/device_shadow/input` **do not appear in this APK**. `prod.iotapi-rinnai.us/old` is probably a custom domain in front of the same API Gateway, but this is unverified. The new app sends the **ID token as Bearer** and no `x-api-key`.

### 2.3 Device lookup (online check, IAM-signed) [C]

`GET https://vbzumdtts5.execute-api.us-east-1.amazonaws.com/production/device/?serial={serial}` (`Environment.getDeviceLookURL`, also `awsDeviceLookup` in amplifyconfiguration).
- Signed with SigV4 (`m8.a("us-east-1","execute-api")`), using the embedded, encrypted IAM keys and an `x-amz-date` header.
- The response has `{"connectivity": {"connected": bool}, ...}` (`DashboardFragment.checkDevice` callback).
- The dashboard uses it to show online/offline for each device in the list.
- **A library should use `GET /shadow/serial/{serial}` (§2.2) instead.** It needs only the user's ID token.

### 2.4 OTA firmware (RWM200) [C] (`ServiceHelper.updateOtaFirmware`)

`POST https://prod.iotapi-rinnai.us/v1/device/{device_id}/firmware`
- Headers: `x-api-key: aQH0…Ru4`, `Authorization: Bearer <ID token>`.
- Body: `{}` (empty JSON).
- Response: HTTP 200 with JSON `{"message": "..."}`. If the message equals "Module already has latest firmware" (`StringsKt.D`, case-sensitive, §0), nothing happens. Otherwise the app starts polling `GET /shadow/serial/{serial}` until `ota_upgrade` becomes false, then shows "Firmware has been updated successfully." (`OverviewFragment.updateDeviceFirmware`, `MainActivity.checkFirmwareUpdateStatus`, `FirmwareUpdateManager`).
- The body is `JSONObject().toString()`, `{}`, built with `RequestBody.create(String, mediaType=null)`, so OkHttp sends **no Content-Type header**, as for the shadow PATCH (§2.2).
- **[C] No user can reach it in 5.1.1** (re-checked in the decompiled APK 2026-12-29). The only caller is `OverviewFragment.updateDeviceFirmware`, run from `btnUpdateDeviceFirmware`'s confirm dialog. That button is `android:visibility="gone"` in `res/layout/fragment_overview.xml`, and every branch that sets it (`setOtaUpdateVisibility`, `hideUpgradeButton`, the refresh after `updateTempWheelRange`, the REHP check) sets `setVisibility(8)`, GONE, even when `isCurrentDeviceIsRWM200() && doUpgrade`. The code still shows what the button would require: an RWM200, `doUpgrade`, and `isWifiModuleOn` ("Please Check Your Wi-Fi Connection" otherwise).
- **[C] How the app decides "available"** (`OverviewFragment.checkFirmwareUpdateStatus`, and `DashboardFragment` caching it as `Common.deviceOtaUpgrade`): from the shadow-by-serial read (§2.2) alone. A non-200 leaves `doUpgrade` unchanged (false on a fresh screen); a response without `module_model` sets it false; otherwise `doUpgrade = ota_upgrade` (false when absent) on an RWM200 and false on any other Module. `connected` is read into `isWifiModuleOn` separately and does not affect it. For an onboarded Module there is no other read. Only onboarding learns the newest version: `ServiceHelper.getFirmwareVersionS3` (from `SetUpDeviceWifiInfoFragment` and `UpdateFirmwareFragment`) downloads it from the S3 bucket below with Amplify's storage credentials and sets `Common.firmVersion`, which `SetUpDeviceWifiSixFragment.moveToNext` compares with the Module's version and `UpdateFirmwareFragment` shows as "Firmware version N available".
- **[C] The `ota-update/latest` POST in §2.2 installs; it does not check.** `UpdateFirmwareFragment` sends it when the Continue button is tapped and its `serialNumber` argument is empty, and on a 200 shows "update complete" and "next reconnect"; with a serial it uploads firmware to the Module over its access point (`ServiceHelper.uploadFirmware`, SCP and `/root/applyOta.sh`). The screen is reached from onboarding (`SetUpDeviceWifiSixFragment.moveToNext`, when the Module's firmware is older than `Common.firmVersion`, passing the serial read from the Module) and from a side-menu item "ADD/ UPDATE DEVICE" (`MainActivity`), which passes no arguments, so `onViewCreated`'s `Intrinsics.f(serialNumber)` would throw; no menu array in `res/values` holds that item.
- aiorinnai therefore reports a Firmware Update (`ModuleStatus.firmware_update_available`) and sends neither request (spec 0001, slice 8).
- Legacy RWM firmware files: `http://prince200.s3.amazonaws.com/prince_1_0.stma` (`getRwm200UpgradeUrl`). There is also an S3 bucket `cr-firmware162640-production` (`public/…`, `ServiceHelper.getFirmwareVersionS3`/`uploadFirmware`) used for **local** module firmware upload over the module's Wi-Fi AP.

### 2.5 Local Wi-Fi module API (onboarding only, not cloud) [C] (`Environment`)

All on the module's SoftAP at `http://10.241.100.145`:
- `GET /api/serial`
- `GET /api/firmware-version`
- `GET /api/wifi-networks`
- `POST /api/join_network.py`

BLE onboarding exists too (`connectivity/BLEManager`, `helper/BLECommandsHelper`). It is not relevant to a cloud client.

### 2.6 Other hosts [C]

| Host | Purpose | Source |
|---|---|---|
| `https://prod.iotapi-rinnai.us/v1/` | REHP/RCB device API, `app/version_supported`, OTA | `getRehpBaseUrl`, `getRcbBaseUrl`, `getProForceUpdateURL`, `getOtaUpdateBaseURL` |
| `https://api.dev-iotapi-rinnai.us/v1/` | dev REHP/RCB | Environment |
| `https://api.prod.rachp-iot.rinnaijapan.cloud/api/v1/` (stag: `api.stag.rachp-iot…`) | RJHP cloud (`auth/initialize`, `auth/authentication`, `auth/add_device`, `device/{id}`) | `getRjhpCloudBaseUrl` |
| `https://obm.midea.com/` | RJHP binding (`oem/v1/device/bind`, `oem/v1/oauth2/token`, `/v2/open/sdk/device/sn/apExists`, `/v1/gateway/ble/sudevice/add`) | MideaSDKManager, RetrofitServiceHelper |
| `https://api.rinnai.us/prod/` (staging `32p9eigcme…/staging/`) | Pro2: leads (`lead/audio/{callID}`, `lead/company/{id}`), company, registration | `getPro2URL` |
| `https://yzk5upbpc6.execute-api.us-east-1.amazonaws.com/` | Pro company id lookup (`prod/user?email=`) | `getProCompanyIdURL` |
| `https://7yk4niem8e.execute-api.us-east-1.amazonaws.com/production` (`itemTestApi`, AWS_IAM), `https://a1soljiw5j.execute-api.us-east-1.amazonaws.com/production` (`oauthApi`, AWS_IAM) | declared in amplifyconfiguration; no usage found in app code | assets |
| `https://countriesnow.space/api/v0.1/countries/states` | country/state lists (also bundled `assets/stateResponse.json`) | strings |
| `s3://content.rinnai.us/public/Carousels/{Homeowner,PRO}/…`, `public/Carousels/Image.json` | marketing carousel | `ServiceHelper.getSlideImageFromS3` |
| Troubleshooting PDFs `https://s3.amazonaws.com/content.rinnai.us/public/guide/100000652(01)-Troubleshooting+TWH+Diagnostic+Codes.pdf` (+ `Solo_`/`Combi_Troubleshooting_Guide.pdf`) | help links | Environment |

### 2.7 App version gate [C] (`SplashActivity`, `LoginFragment`, `home/model/VersionSupportedRequest`)

`POST https://prod.iotapi-rinnai.us/v1/app/version_supported`
- Header: `x-api-key: aQH0…Ru4`.
- Body (JSON): `{"platform":"android","current_version":"5.1.1","build_number":"358","device_os_vesion":"<os>"}` (the key really is spelled `vesion`).
- Response: `force_update` (bool), `store_url`.
- Not needed by a library.

### 2.8 Retrofit interface (REHP/RJHP/RCB/Pro, not Control-R) [C] (`helper/RetrofitServiceHelper.java`)

These calls go to `prod.iotapi-rinnai.us/v1/` (REHP/RCB), the Pro2 host or the RJHP host. Headers: `Authorization: Bearer <ID token>` + `X-API-Key`; REHP adds `device_auth_id`.

```
PUT  user/{sf_contact_id}                 POST oem/v1/device/bind (form: applianceCode, verificationCode, reqId)
POST app/version_supported                PUT  device/{device_id}  (createDeviceInfo / rehpOnboardDevice / racOnboardRJHPDevice)
POST user/store                           POST device/{deviceId}/schedules        DELETE device/{deviceId}/schedules/{scheduleId}
PATCH device/{deviceId}/schedules/{scheduleId}   GET device/{deviceId}/schedules?type=
POST device/{deviceId}/tou/plans  GET device/{deviceId}/tou/plans?type=  PATCH/DELETE device/{deviceId}/tou/plans/{planId}
GET  company/pro-status/{account_id}      POST oem/v1/oauth2/token? (form client_id, client_secret, grant_type)
GET  user/get/{sf_contact_id}             GET company/{companyId}   GET company/locate?zipcode=   GET company/find-pro?zipcode=
GET  device/{device_id}[?users=bool]      POST user/{id}/realtime  {"subscribed":bool}   POST device/{deviceId}/realtime {"subscribed":bool}
PUT  device/{deviceId}/realtime (ControlsScreenRequest / SettingScreenRequest)
GET  device/{deviceId}/timeseries?limit=20&channel_ids=24&channel_ids=25   (REHP error list)
GET  app/files?type=                      GET lead/company/{sf_account_id}   GET prod/user?email=
GET  registration/company/{account_id}?page=   POST registration/unit   GET registration/serial/validate/{serialNumber}
GET/PUT device/{device_id}/rehp/sterilize, PUT device/{deviceId}/rehp/sterilize/schedule
GET/PUT device/{deviceId}/rehp/tou_settings, POST device/{deviceId}/rehp/time_sync, POST device/{deviceId}/rehp/schedule_setting
PUT  device/reset_health_monitor
POST auth/authentication, POST auth/add_device, POST auth/initialize   (RJHP)
```

Retrofit timeouts: Pro2 60 s, REHP 30 s (`RetrofitClientHelper`). The error body format is `{"error":{"message":"..."}}`; the fallback text is `"Something went wrong, please try again later"` (`helper/ErrorParser`).

---

## 3. GraphQL operations (verbatim)

The documents are copied byte-for-byte from the dex string pool (`classes3.dex` / `classes4.dex`), which is where the Apollo operation classes `n9.a`…`n9.o` live (Kotlin package `com.dss.apollo`). The app uses exactly these 15 operations: 6 queries, 9 mutations, 0 subscriptions.

| n9 class | Operation | Used by / variables actually sent [C] |
|---|---|---|
| `n9.i` | `GetUserByEmail` | login, onboarding, reset-password: `{email: <lowercased email>, limit: 10}` |
| `n9.f` | `DeviceByUser` | dashboard device list: `{user_uuid: RinnaiUser.id}` |
| `n9.h` | `GetDevice` | every Control-R screen refresh: `{id: Device.id}` (`ServiceHelper.getViewDevice`) |
| `n9.g` | `ErrorByDate` | alert history: `{serial_id: Device.id, sortDirection: DESC}` (`AlertDetailFragment`) |
| `n9.j` | `ListErrorCodess` | dashboard: no variables (cloud error-code table) |
| `n9.k` | `MonitorByDealer` | dealer dashboard: `{dealer_uuid: RinnaiUser.id}` |
| `n9.a` | `CreateDevice` | onboarding (input `CreateDeviceInput`) |
| `n9.m` | `UpdateDevice` | onboarding, edit device name/location (`EditDeviceViewModel`, `HomeViewModel`) |
| `n9.d` | `DeleteDevice` | remove device: `{input:{id: Device.id}}` (`HomeFragment`) |
| `n9.b` | `CreateDeviceSchedule` | create recirculation schedule/timer |
| `n9.n` | `UpdateDeviceSchedule` | edit schedule, or toggle `{input:{id, active: !active}}` |
| `n9.e` | `DeleteDeviceSchedule` | `{input:{id: scheduleId}}` (`ServiceHelper.removeDeviceSchedule`) |
| `n9.c` | `CreateRinnaiUser` | sign-up |
| `n9.o` | `UpdateRinnaiUser` | edit profile |
| `n9.l` | `UpdateDealerMonitoring` | accept/decline/cancel dealer monitoring: `{input:{serial_id, dealer_uuid, user_uuid, request_state: Accepted\|Declined\|Canceled}}` |

Note **[C]**: the current `GetUserByEmail` **no longer nests `devices`**. The app calls `DeviceByUser(user_uuid)` separately. `GetDevice` returns `schedule.items` but only `errorLogs { nextToken }` and `registration { nextToken }`. The newer documents add fields that the old library query lacks, for example:
- **info:** `baton_info`, `exception`, `m03_combustion_hours_raw`, `m06_other_system_controllers`, `m10_total_bath_fill_volume`, `m14_internal_temperature`, `m15_indoor_antifreeze_temperature`, `m16`, `m17_outdoor_antifreeze_temperature`, `m21_exhaust_temperature`, `device_boot`
- **shadow:** `dsn`, `set_priority`, `set_recirculation_duration`, `baton_shadow`
- **user:** `callbackurl_*`, `io_company_guid`, `io_user_id`, `app_version`
- **activity:** `clientInitiatedDisconnect` … `topics`

#### `CreateDevice`

```graphql
mutation CreateDevice($input: CreateDeviceInput!, $condition: ModelDeviceConditionInput) { createDevice(input: $input, condition: $condition) { id thing_name device_name dealer_uuid city state street zip country firmware model dsn user_uuid connected_at key lat lng address vacation createdAt updatedAt user { id name email admin approved confirmed aws_confirm imported country city state street zip company username firstname lastname st_accesstoken st_refreshtoken callbackurl_oauthtoken callbackurl_statecallback phone_country_code phone primary_contact terms_accepted terms_accepted_at terms_email_sent_at terms_token roles app_version createdAt updatedAt } monitoring { serial_id dealer_uuid user_uuid request_state createdAt updatedAt } activity { clientId serial_id timestamp eventType clientInitiatedDisconnect sessionIdentifier principalIdentifier disconnectReason ipAddress versionNumber topics createdAt updatedAt } schedule { nextToken } info { serial_id ayla_dsn name baton_info exception domestic_combustion domestic_temperature wifi_ssid wifi_signal_strength wifi_channel_frequency local_ip public_ip ap_mac_addr recirculation_temperature recirculation_duration zigbee_inventory zigbee_status lime_scale_error mc__total_calories type unix_time m01_water_flow_rate_raw do_maintenance_retrieval aft_tml tot_cli unt_mmp aft_tmh bod_tmp m09_fan_current m02_outlet_temperature firmware_version bur_thm tot_clm exh_tmp m05_fan_frequency m10_total_bath_fill_volume m06_other_system_controllers thermal_fuse_temperature m04_combustion_cycles hardware_version m11_heat_exchanger_outlet_temperature m14_internal_temperature m16 m17_outdoor_antifreeze_temperature m21_exhaust_temperature bur_tmp tot_wrl m12_bypass_servo_position m08_inlet_temperature m20_pump_cycles module_firmware_version error_code warning_code internal_temperature tot_wrm unknown_b rem_idn m07_water_flow_control_position m03_combustion_hours_raw m15_indoor_antifreeze_temperature operation_hours device_boot thermocouple tot_wrh recirculation_capable maintenance_list tot_clh temperature_table m19_pump_hours oem_host_version schedule_a_name zigbee_pairing_count schedule_c_name schedule_b_name model schedule_d_name total_bath_fill_volume dt createdAt updatedAt } errorLogs { nextToken } shadow { heater_serial_number ayla_dsn rinnai_registered do_maintenance_retrieval model dsn module_log_level set_priority_status set_priority set_recirculation_enable set_recirculation_enabled set_recirculation_duration set_domestic_temperature set_operation_enabled schedule schedule_holiday schedule_enabled do_zigbee timezone timezone_encoded priority_status recirculation_enabled recirculation_duration lock_enabled operation_enabled module_firmware_version recirculation_not_configured maximum_domestic_temperature minimum_domestic_temperature baton_shadow createdAt updatedAt } registration { nextToken } } }
```

#### `CreateDeviceSchedule`

```graphql
mutation CreateDeviceSchedule($input: CreateDeviceScheduleInput!, $condition: ModelDeviceScheduleConditionInput) { createDeviceSchedule(input: $input, condition: $condition) { id serial_id name schedule days times schedule_date active createdAt updatedAt } }
```

#### `CreateRinnaiUser`

```graphql
mutation CreateRinnaiUser($input: CreateRinnaiUserInput!, $condition: ModelRinnaiUserConditionInput) { createRinnaiUser(input: $input, condition: $condition) { id name email admin approved confirmed aws_confirm imported country city state street zip company username firstname lastname st_accesstoken st_refreshtoken callbackurl_oauthtoken callbackurl_statecallback phone_country_code phone primary_contact terms_accepted terms_accepted_at terms_email_sent_at terms_token roles app_version createdAt updatedAt devices { nextToken } } }
```

#### `DeleteDevice`

```graphql
mutation DeleteDevice($input: DeleteDeviceInput!, $condition: ModelDeviceConditionInput) { deleteDevice(input: $input, condition: $condition) { id thing_name device_name dealer_uuid city state street zip country firmware model dsn user_uuid connected_at key lat lng address vacation createdAt updatedAt user { id name email admin approved confirmed aws_confirm imported country city state street zip company username firstname lastname st_accesstoken st_refreshtoken callbackurl_oauthtoken callbackurl_statecallback phone_country_code phone primary_contact terms_accepted terms_accepted_at terms_email_sent_at terms_token roles app_version createdAt updatedAt } monitoring { serial_id dealer_uuid user_uuid request_state createdAt updatedAt } activity { clientId serial_id timestamp eventType clientInitiatedDisconnect sessionIdentifier principalIdentifier disconnectReason ipAddress versionNumber topics createdAt updatedAt } schedule { nextToken } info { serial_id ayla_dsn name baton_info exception domestic_combustion domestic_temperature wifi_ssid wifi_signal_strength wifi_channel_frequency local_ip public_ip ap_mac_addr recirculation_temperature recirculation_duration zigbee_inventory zigbee_status lime_scale_error mc__total_calories type unix_time m01_water_flow_rate_raw do_maintenance_retrieval aft_tml tot_cli unt_mmp aft_tmh bod_tmp m09_fan_current m02_outlet_temperature firmware_version bur_thm tot_clm exh_tmp m05_fan_frequency m10_total_bath_fill_volume m06_other_system_controllers thermal_fuse_temperature m04_combustion_cycles hardware_version m11_heat_exchanger_outlet_temperature m14_internal_temperature m16 m17_outdoor_antifreeze_temperature m21_exhaust_temperature bur_tmp tot_wrl m12_bypass_servo_position m08_inlet_temperature m20_pump_cycles module_firmware_version error_code warning_code internal_temperature tot_wrm unknown_b rem_idn m07_water_flow_control_position m03_combustion_hours_raw m15_indoor_antifreeze_temperature operation_hours device_boot thermocouple tot_wrh recirculation_capable maintenance_list tot_clh temperature_table m19_pump_hours oem_host_version schedule_a_name zigbee_pairing_count schedule_c_name schedule_b_name model schedule_d_name total_bath_fill_volume dt createdAt updatedAt } errorLogs { nextToken } shadow { heater_serial_number ayla_dsn rinnai_registered do_maintenance_retrieval model dsn module_log_level set_priority_status set_priority set_recirculation_enable set_recirculation_enabled set_recirculation_duration set_domestic_temperature set_operation_enabled schedule schedule_holiday schedule_enabled do_zigbee timezone timezone_encoded priority_status recirculation_enabled recirculation_duration lock_enabled operation_enabled module_firmware_version recirculation_not_configured maximum_domestic_temperature minimum_domestic_temperature baton_shadow createdAt updatedAt } registration { nextToken } } }
```

#### `DeleteDeviceSchedule`

```graphql
mutation DeleteDeviceSchedule($input: DeleteDeviceScheduleInput!, $condition: ModelDeviceScheduleConditionInput) { deleteDeviceSchedule(input: $input, condition: $condition) { id serial_id name schedule days times schedule_date active createdAt updatedAt } }
```

#### `UpdateDealerMonitoring`

```graphql
mutation UpdateDealerMonitoring($input: UpdateDealerMonitoringInput!, $condition: ModelDealerMonitoringConditionInput) { updateDealerMonitoring(input: $input, condition: $condition) { serial_id dealer_uuid user_uuid request_state createdAt updatedAt dealer { id name email admin approved confirmed aws_confirm imported country city state street zip company username firstname lastname st_accesstoken st_refreshtoken callbackurl_oauthtoken callbackurl_statecallback phone_country_code phone primary_contact terms_accepted terms_accepted_at terms_email_sent_at terms_token roles app_version createdAt updatedAt } customer { id name email admin approved confirmed aws_confirm imported country city state street zip company username firstname lastname st_accesstoken st_refreshtoken callbackurl_oauthtoken callbackurl_statecallback phone_country_code phone primary_contact terms_accepted terms_accepted_at terms_email_sent_at terms_token roles app_version createdAt updatedAt } device { id thing_name device_name dealer_uuid city state street zip country firmware model dsn user_uuid connected_at key lat lng address vacation createdAt updatedAt } } }
```

#### `UpdateDevice`

```graphql
mutation UpdateDevice($input: UpdateDeviceInput!, $condition: ModelDeviceConditionInput) { updateDevice(input: $input, condition: $condition) { id thing_name device_name dealer_uuid city state street zip country firmware model dsn user_uuid connected_at key lat lng address vacation createdAt updatedAt user { id name email admin approved confirmed aws_confirm imported country city state street zip company username firstname lastname st_accesstoken st_refreshtoken callbackurl_oauthtoken callbackurl_statecallback phone_country_code phone primary_contact terms_accepted terms_accepted_at terms_email_sent_at terms_token roles app_version createdAt updatedAt } monitoring { serial_id dealer_uuid user_uuid request_state createdAt updatedAt } activity { clientId serial_id timestamp eventType clientInitiatedDisconnect sessionIdentifier principalIdentifier disconnectReason ipAddress versionNumber topics createdAt updatedAt } schedule { nextToken } info { serial_id ayla_dsn name baton_info exception domestic_combustion domestic_temperature wifi_ssid wifi_signal_strength wifi_channel_frequency local_ip public_ip ap_mac_addr recirculation_temperature recirculation_duration zigbee_inventory zigbee_status lime_scale_error mc__total_calories type unix_time m01_water_flow_rate_raw do_maintenance_retrieval aft_tml tot_cli unt_mmp aft_tmh bod_tmp m09_fan_current m02_outlet_temperature firmware_version bur_thm tot_clm exh_tmp m05_fan_frequency m10_total_bath_fill_volume m06_other_system_controllers thermal_fuse_temperature m04_combustion_cycles hardware_version m11_heat_exchanger_outlet_temperature m14_internal_temperature m16 m17_outdoor_antifreeze_temperature m21_exhaust_temperature bur_tmp tot_wrl m12_bypass_servo_position m08_inlet_temperature m20_pump_cycles module_firmware_version error_code warning_code internal_temperature tot_wrm unknown_b rem_idn m07_water_flow_control_position m03_combustion_hours_raw m15_indoor_antifreeze_temperature operation_hours device_boot thermocouple tot_wrh recirculation_capable maintenance_list tot_clh temperature_table m19_pump_hours oem_host_version schedule_a_name zigbee_pairing_count schedule_c_name schedule_b_name model schedule_d_name total_bath_fill_volume dt createdAt updatedAt } errorLogs { nextToken } shadow { heater_serial_number ayla_dsn rinnai_registered do_maintenance_retrieval model dsn module_log_level set_priority_status set_priority set_recirculation_enable set_recirculation_enabled set_recirculation_duration set_domestic_temperature set_operation_enabled schedule schedule_holiday schedule_enabled do_zigbee timezone timezone_encoded priority_status recirculation_enabled recirculation_duration lock_enabled operation_enabled module_firmware_version recirculation_not_configured maximum_domestic_temperature minimum_domestic_temperature baton_shadow createdAt updatedAt } registration { nextToken } } }
```

#### `UpdateDeviceSchedule`

```graphql
mutation UpdateDeviceSchedule($input: UpdateDeviceScheduleInput!, $condition: ModelDeviceScheduleConditionInput) { updateDeviceSchedule(input: $input, condition: $condition) { id serial_id name schedule days times schedule_date active createdAt updatedAt } }
```

#### `UpdateRinnaiUser`

```graphql
mutation UpdateRinnaiUser($input: UpdateRinnaiUserInput!, $condition: ModelRinnaiUserConditionInput) { updateRinnaiUser(input: $input, condition: $condition) { id name email admin approved confirmed aws_confirm imported country city state street zip company username firstname lastname st_accesstoken st_refreshtoken callbackurl_oauthtoken callbackurl_statecallback phone_country_code phone primary_contact terms_accepted terms_accepted_at terms_email_sent_at terms_token roles app_version createdAt updatedAt devices { nextToken } } }
```

#### `DeviceByUser`

```graphql
query DeviceByUser($user_uuid: ID, $sortDirection: ModelSortDirection, $filter: ModelDeviceFilterInput, $limit: Int, $nextToken: String) { deviceByUser(user_uuid: $user_uuid, sortDirection: $sortDirection, filter: $filter, limit: $limit, nextToken: $nextToken) { items { id thing_name device_name dealer_uuid city state street zip country firmware model dsn user_uuid connected_at key lat lng address vacation createdAt updatedAt activity { clientId serial_id timestamp eventType } shadow { heater_serial_number ayla_dsn rinnai_registered do_maintenance_retrieval model module_log_level set_priority_status set_recirculation_enable set_recirculation_enabled set_domestic_temperature set_operation_enabled schedule schedule_holiday schedule_enabled do_zigbee timezone timezone_encoded priority_status recirculation_enabled recirculation_duration lock_enabled operation_enabled module_firmware_version recirculation_not_configured maximum_domestic_temperature minimum_domestic_temperature createdAt updatedAt } monitoring { serial_id dealer_uuid user_uuid request_state createdAt updatedAt dealer { id name email admin approved confirmed aws_confirm imported country city state street zip company username firstname lastname st_accesstoken st_refreshtoken phone_country_code phone primary_contact terms_accepted terms_accepted_at terms_email_sent_at terms_token roles createdAt updatedAt } } schedule { items { id serial_id name schedule days times schedule_date active createdAt updatedAt } nextToken } info { serial_id ayla_dsn name domestic_combustion domestic_temperature wifi_ssid wifi_signal_strength wifi_channel_frequency local_ip public_ip ap_mac_addr recirculation_temperature recirculation_duration zigbee_inventory zigbee_status lime_scale_error mc__total_calories type unix_time m01_water_flow_rate_raw do_maintenance_retrieval aft_tml tot_cli unt_mmp aft_tmh bod_tmp m09_fan_current m02_outlet_temperature firmware_version bur_thm tot_clm exh_tmp m05_fan_frequency thermal_fuse_temperature m04_combustion_cycles hardware_version m11_heat_exchanger_outlet_temperature bur_tmp tot_wrl m12_bypass_servo_position m08_inlet_temperature m20_pump_cycles module_firmware_version error_code warning_code internal_temperature tot_wrm unknown_b rem_idn m07_water_flow_control_position operation_hours thermocouple tot_wrh recirculation_capable maintenance_list tot_clh temperature_table m19_pump_hours oem_host_version schedule_a_name zigbee_pairing_count schedule_c_name schedule_b_name model schedule_d_name total_bath_fill_volume dt createdAt updatedAt } errorLogs { items { id serial_id ayla_dsn name lime_scale_error m01_water_flow_rate_raw m02_outlet_temperature m04_combustion_cycles m08_inlet_temperature error_code warning_code operation_hours active createdAt updatedAt } nextToken } registration { items { serial dealer_id device_id user_uuid model gateway_dsn application_type recirculation_type install_datetime registration_type dealer_user_email active createdAt updatedAt } nextToken } } nextToken } }
```

#### `ErrorByDate`

```graphql
query ErrorByDate($serial_id: ID, $createdAt: ModelStringKeyConditionInput, $sortDirection: ModelSortDirection, $filter: ModelDeviceErrorHistoryFilterInput, $limit: Int, $nextToken: String) { errorByDate(serial_id: $serial_id, createdAt: $createdAt, sortDirection: $sortDirection, filter: $filter, limit: $limit, nextToken: $nextToken) { items { id serial_id dealer_id user_id ayla_dsn name lime_scale_error m01_water_flow_rate_raw m02_outlet_temperature m04_combustion_cycles m08_inlet_temperature error_code warning_code operation_hours active createdAt updatedAt } nextToken } }
```

#### `GetDevice`

```graphql
query GetDevice($id: ID!) { getDevice(id: $id) { id thing_name device_name dealer_uuid city state street zip country firmware model dsn user_uuid connected_at key lat lng address vacation createdAt updatedAt user { id name email admin approved confirmed aws_confirm imported country city state street zip company username firstname lastname st_accesstoken st_refreshtoken callbackurl_oauthtoken callbackurl_statecallback phone_country_code phone primary_contact terms_accepted terms_accepted_at terms_email_sent_at terms_token io_company_guid io_user_id roles app_version createdAt updatedAt } monitoring { serial_id dealer_uuid user_uuid request_state createdAt updatedAt } activity { clientId serial_id timestamp eventType clientInitiatedDisconnect sessionIdentifier principalIdentifier disconnectReason ipAddress versionNumber topics createdAt updatedAt } schedule { items { id serial_id name schedule days times schedule_date active createdAt updatedAt } nextToken } info { serial_id ayla_dsn name baton_info exception domestic_combustion domestic_temperature wifi_ssid wifi_signal_strength wifi_channel_frequency local_ip public_ip ap_mac_addr recirculation_temperature recirculation_duration zigbee_inventory zigbee_status lime_scale_error mc__total_calories type unix_time m01_water_flow_rate_raw do_maintenance_retrieval aft_tml tot_cli unt_mmp aft_tmh bod_tmp m09_fan_current m02_outlet_temperature firmware_version bur_thm tot_clm exh_tmp m05_fan_frequency m10_total_bath_fill_volume m06_other_system_controllers thermal_fuse_temperature m04_combustion_cycles hardware_version m11_heat_exchanger_outlet_temperature m14_internal_temperature m16 m17_outdoor_antifreeze_temperature m21_exhaust_temperature bur_tmp tot_wrl m12_bypass_servo_position m08_inlet_temperature m20_pump_cycles module_firmware_version error_code warning_code internal_temperature tot_wrm unknown_b rem_idn m07_water_flow_control_position m03_combustion_hours_raw m15_indoor_antifreeze_temperature operation_hours device_boot thermocouple tot_wrh recirculation_capable maintenance_list tot_clh temperature_table m19_pump_hours oem_host_version schedule_a_name zigbee_pairing_count schedule_c_name schedule_b_name model schedule_d_name total_bath_fill_volume dt createdAt updatedAt } errorLogs { nextToken } shadow { heater_serial_number ayla_dsn rinnai_registered do_maintenance_retrieval model dsn module_log_level set_priority_status set_priority set_recirculation_enable set_recirculation_enabled set_recirculation_duration set_domestic_temperature set_operation_enabled schedule schedule_holiday schedule_enabled do_zigbee timezone timezone_encoded priority_status recirculation_enabled recirculation_duration lock_enabled operation_enabled module_firmware_version recirculation_not_configured maximum_domestic_temperature minimum_domestic_temperature baton_shadow createdAt updatedAt } registration { nextToken } } }
```

#### `GetUserByEmail`

```graphql
query GetUserByEmail($email: String, $sortDirection: ModelSortDirection, $filter: ModelRinnaiUserFilterInput, $limit: Int, $nextToken: String) { getUserByEmail(email: $email, sortDirection: $sortDirection, filter: $filter, limit: $limit, nextToken: $nextToken) { items { id name email admin approved confirmed aws_confirm imported country city state street zip company username firstname lastname st_accesstoken st_refreshtoken callbackurl_oauthtoken callbackurl_statecallback phone_country_code phone primary_contact terms_accepted terms_accepted_at terms_email_sent_at terms_token io_company_guid io_user_id roles app_version createdAt updatedAt app_version } nextToken } }
```

#### `ListErrorCodess`

```graphql
query ListErrorCodess($id: ID, $filter: ModelErrorCodesFilterInput, $limit: Int, $nextToken: String, $sortDirection: ModelSortDirection) { listErrorCodess(id: $id, filter: $filter, limit: $limit, nextToken: $nextToken, sortDirection: $sortDirection) { items { id error_code type message createdAt updatedAt } nextToken } }
```

#### `MonitorByDealer`

```graphql
query MonitorByDealer($dealer_uuid: ID, $sortDirection: ModelSortDirection, $filter: ModelDealerMonitoringFilterInput, $limit: Int, $nextToken: String) { monitorByDealer(dealer_uuid: $dealer_uuid, sortDirection: $sortDirection, filter: $filter, limit: $limit, nextToken: $nextToken) { items { serial_id dealer_uuid user_uuid request_state createdAt updatedAt device { id thing_name device_name dealer_uuid city state street zip country firmware model dsn user_uuid connected_at key lat lng address vacation createdAt updatedAt user { id name email admin approved confirmed aws_confirm imported country city state street zip company username firstname lastname st_accesstoken st_refreshtoken phone_country_code phone primary_contact terms_accepted terms_accepted_at terms_email_sent_at terms_token roles createdAt updatedAt } info { serial_id ayla_dsn name domestic_combustion domestic_temperature wifi_ssid wifi_signal_strength wifi_channel_frequency local_ip public_ip ap_mac_addr recirculation_temperature recirculation_duration zigbee_inventory zigbee_status lime_scale_error mc__total_calories type unix_time m01_water_flow_rate_raw do_maintenance_retrieval aft_tml tot_cli unt_mmp aft_tmh bod_tmp m09_fan_current m02_outlet_temperature firmware_version bur_thm tot_clm exh_tmp m05_fan_frequency thermal_fuse_temperature m04_combustion_cycles hardware_version m11_heat_exchanger_outlet_temperature bur_tmp tot_wrl m12_bypass_servo_position m08_inlet_temperature m20_pump_cycles module_firmware_version error_code warning_code internal_temperature tot_wrm unknown_b rem_idn m07_water_flow_control_position operation_hours thermocouple tot_wrh recirculation_capable maintenance_list tot_clh temperature_table m19_pump_hours oem_host_version schedule_a_name zigbee_pairing_count schedule_c_name schedule_b_name model schedule_d_name total_bath_fill_volume dt createdAt updatedAt } } } nextToken } }
```


### 3.1 Input types [C] (`p9.*`, from their `toString()`)

```
CreateDeviceInput(id, thing_name, device_name, dealer_uuid, city, state, street, zip, country, firmware, model, dsn, user_uuid, connected_at, key, lat, lng, address, vacation)
UpdateDeviceInput(id, thing_name, device_name, dealer_uuid, city, state, street, zip, country, firmware, model, dsn, user_uuid, connected_at, key, lat, lng, address, vacation)
DeleteDeviceInput(id)
CreateDeviceScheduleInput(id, serial_id, name, schedule, days, times, schedule_date, active)
UpdateDeviceScheduleInput(id, serial_id, name, schedule, days, times, schedule_date, active)
DeleteDeviceScheduleInput(id)
CreateRinnaiUserInput / UpdateRinnaiUserInput(id, name, email, admin, approved, confirmed, aws_confirm, imported, country, city, state, street, zip, company, username, firstname, lastname, st_accesstoken, st_refreshtoken, callbackurl_oauthtoken, callbackurl_statecallback, phone_country_code, phone, primary_contact, terms_accepted, terms_accepted_at, terms_email_sent_at, terms_token, io_company_guid, io_user_id, roles, app_version)
UpdateDealerMonitoringInput(serial_id, dealer_uuid, user_uuid, request_state)
```

Enums [C]:
- `ModelSortDirection {ASC, DESC}` (`p9.o`)
- `Requests {Accepted, DealerAccepted, Declined, DealerDeclined, Sent, DealerSent, Canceled, DealerCanceled}` (`p9.q`)
- `UserRoles {EndUser, Dealer, SupportManager, SupportAgent, Development, SuperAdmin}` (`p9.v`)

The full Amplify model set (`com.amplifyframework.datastore.generated.model`) also defines types the app never queries:
- `DealerCustomers`, `DeviceInfoHistory`, `DeviceMonitor`, `DeviceRecirculationHistory`, `DeviceShadowHistory`, `RinnaiDealer`
- the matching `Searchable*` connections (implies `search*` queries exist on the server)

**[I]** The server schema probably also exposes `listDevices`, `searchDeviceShadowHistories`, `searchDeviceRecirculationHistories`, etc. They are not used by the app.

### 3.2 Editing a Water Heater, the Account and Dealer Monitoring [C] (re-checked in the decompiled APK 2026-12-30)

**Water Heater name** (`medusa/personal/editdevice/view/EditDeviceFragment`, `viewmodel/EditDeviceViewModel`). One screen edits the name and the timezone. Its Save:
1. refuses an empty name: `ValidationHelper.isFieldIsEmpty`, which trims first;
2. PATCHes the shadow with `{"timezone": Common.timezones[selectedTimeZone]}` (§4). The spinner starts on the entry that equals the shadow's `timezone` (`StringsKt.E`, `equals`), and on entry 0 when none does;
3. on HTTP 200 only, sends `UpdateDevice` with `UpdateDeviceInput(id = Device.id, device_name = name.trim())`, every other field absent. Success is a non-null `updateDevice`.

`etDeviceName` allows `valid_input_special_char_hypen_underscore` (ASCII letters and digits, space, `-`, `_`) and has no `maxLength`.

**Account profile** (`common/sidemenu/view/EditUserProfileFragment`, `helper/ValidationHelper`). An Account is personal unless its `roles` hold `Dealer` (`ServiceHelper.authLogin` sets `MainActivity.isPersonal`); a Dealer's Save goes through a Salesforce registration first (`updateProProfile`). The personal Save (`btnpersonalSave` → `validateUserProfile` → `updatePersonalProfile`):
- Reads every field trimmed (`setValues`). The form is prefilled from the Account, with null as empty, and a stored country of `CA` or `US` (`Constants.COUNTRY_CODE`) shown, and so saved, as `Canada` or `United States` (`initLayout`). `etEmail` is disabled (`setObservers`), so the email is resent unchanged. The zip is in `etProPortal`.
- Checks, in this order: first and last name non-empty and matching `^[A-Za-z _@!#$%^&\-,]+$` (`isNameValid`); the email matching Android's `Patterns.EMAIL_ADDRESS`; street, country, state and city non-empty; the zip non-empty and, by `isZipCodeValid`, `^\d{5}(?:-\d{4})?$` when the country equals `United States` or `us` (ignoring case), else `^[A-Za-z]\d[A-Za-z] ?[0-9][A-Za-z][0-9]$`; the phone non-empty, the dialling code non-empty, then the phone exactly 10 characters, each a digit.
- Field rules from `fragment_edit_user_profile.xml`: `etFirstName` and `etLastName` allow `valid_input_for_first_and_last_name`, at most 25 and 30 characters; `etAddress` allows `valid_input_with_special_char`; `etCity` allows `valid_input_without_special_char` (ASCII letters and digits, space); `etProPortal` (zip) allows `valid_input_special_char_hypen`, at most 10 (both zip patterns are narrower); `etPhoneNumber` is `inputType="number"`, at most 10. The country is chosen in a `CountryCodePicker` (every country, `us,ca` first), the state from `assets/stateResponse.json` for that country, and the dialling code from a second picker as `+N` (`getSelectedCountryCodeWithPlus`).
- Sends `UpdateRinnaiUser` with `UpdateRinnaiUserInput(id, email, country, city, state, street, zip, firstname, lastname, phone_country_code, phone)`, every other field absent. Success is a non-null `updateRinnaiUser` (`ServiceHelper.updateProfile`).

**Dealer Monitoring is the Dealer's, not the owner's.** Every request is sent by a Dealer Account:
- The Dealer dashboard (`common/dashboard/view/DashboardFragment.getMonitoringRequest`) lists requests with `MonitorByDealer(dealer_uuid = RinnaiUser.id)`, the signed-in Dealer's own id, and counts the `Sent` and `Accepted` ones.
- Its Requests list (`RequestsListFragment.onRequestAccept`/`onRequestDecline`) sends `UpdateDealerMonitoring` with `UpdateDealerMonitoringInput(serial_id, dealer_uuid, user_uuid, request_state = Accepted | Declined)` from the listed item.
- A monitored Water Heater's Pro overview (`innerProLayout`, `btnEndMonitoring`: "Are you sure you no longer want to monitor this device?") sends `request_state = Canceled` with `dealer_uuid` = the signed-in Account's id (`OverviewFragment.onPositiveBtnClicked`).
- No screen reads `Device.monitoring` from `GetDevice` or `DeviceByUser`, and none creates a `Sent` request, so an Account that owns Water Heaters cannot see or answer Dealer Monitoring in app 5.1.1.

---

## 4. Device commands (shadow attributes) for Control-R / RWM

All commands use `PATCH {apiBaseURL}/thing/{thing_name}/shadow` with the JSON bodies below. Each one is confirmed in the cited class. After a successful (HTTP 200) PATCH, the app re-reads the device with `GetDevice(id)`.

| Feature | Exact JSON body sent | Source |
|---|---|---|
| Set temperature | `{"set_priority_status": true, "set_domestic_temperature": <int °F>}` | `medusa/personal/overview/view/OverviewFragment.sendTemperatureUpdate` |
| Start recirculation | `{"set_recirculation_enabled": true}` | `OverviewFragment.onClick` (btnDisableRecirculation toggle) |
| Stop recirculation | `{"set_recirculation_enabled": false}` | same |
| Set recirculation duration | `{"recirculation_duration": <minutes>, "set_recirculation_enabled": false}`. Note the key is **`recirculation_duration`**, not `set_recirculation_duration`, and it **also turns recirculation off**. The user then presses start separately. | `OverviewFragment.updateRecirculationDuration` |
| Vacation on | `{"schedule_holiday": true, "set_recirculation_enabled": false}` (ScheduleFragment) or `{"schedule_holiday": true}` (TimerFragment) | `medusa/personal/schedule/view/ScheduleFragment`, `timer/view/TimerFragment` |
| Vacation off | `{"schedule_holiday": false, "schedule_enabled": true}` | same |
| Enable schedules (before saving a create or edit) | `{"schedule_enabled": true}` plus `"set_recirculation_enabled": true` when "now" falls inside the new schedule window (`checkAndEnableRecirculation`). Sent **before** the GraphQL mutation, which follows only on HTTP 200 (§4.1). | `CreateScheduleFragment.createSchedule`/`updateSchedule`, `CreateTimerFragment.createSchedule` |
| Maintenance data retrieval | `{"do_maintenance_retrieval": true}`. Sent on every Status-screen refresh (`StatusFragment` refresh runnable, `getMaintenance(apicall)`); a dialog lets the user send `false` instead. | `medusa/personal/status/view/StatusFragment.getMaintenance` |
| Set timezone | `{"timezone": "<POSIX TZ string>"}` (see list below), via the explicit thing-name overload | `editdevice/view/EditDeviceFragment`, `onboarding/view/SetUpDeviceWifiTwoFragment` |
| Firmware update (RWM200) | REST `POST …/v1/device/{id}/firmware` (§2.4) | `ServiceHelper.updateOtaFirmware` |

- **[C]** **Not used by the app.** `set_operation_enabled` (on/off), `lock_enabled`, `set_priority`, `set_recirculation_enable`, `set_recirculation_duration`, `do_zigbee` and `module_log_level` exist in the GraphQL `DeviceShadow` model, but no `com.rinnai.*` code writes them. The current aiorinnai `turn_on`/`turn_off` (`set_operation_enabled`) has no counterpart in the official app UI. **[I]** It may still work against the shadow, but this is not proven.
- **[C]** **Recirculation durations (minutes)** (`OverviewFragment` constructor):
  - RWM200 module (`module_model` contains "RWM200"): `[5, 15, 30, 45, 60]` (labels 5m 15m 30m 45m 1h).
  - Other Control-R modules: `[5, 15, 30, 60, 120, 240, 360]` (5m 15m 30m 1h 2h 4h 6h).
  - If an RWM200 reports more than 60, the app forces 60.
- **[C]** **Temperature values** are always **°F integers** for Control-R. The UI shows Celsius only as a conversion, `round((F-32)*5/9)` (`OverviewViewModel.concatTemperature`).
  - Full wheel: `[98, 100, 102, 104, 106, 108, 110, 115, 120, 125, 130, 135, 140, 145, 150, 155, 160, 165, 170, 175, 180, 185]` (`ModuleDescriptor.MODULE_VERSION` = 155 **[I]**, from position in the sequence). The steps are 2 °F from 98 to 110, then 5 °F from 110 to 185.
  - The wheel is filtered to `shadow.minimum_domestic_temperature ≤ t ≤ shadow.maximum_domestic_temperature` (defaults **98** and **140** when null or unparsable, read with Kotlin's `toIntOrNull`; `OverviewFragment.updateTempWheelRange`). **When the filter leaves nothing, the wheel is the full array** (`if (iArrC1.length == 0) iArrC1 = this.fullTempArray`), so a minimum above the maximum, or limits off the wheel, offer 98–185.
  - `TemperatureLimitsHelper`: values ≤ 98 are treated as Celsius. Max selectable is 65 °C / 149 °F (`clampMaxTemp`), and min is clamped to ≤ max. **It does not shape the Control-R wheel:** `updateTempWheelRange` never calls it, and in `features.medusa` only `MaximumTargetTempFragment` uses it, a screen that sends nothing. Its other users are the REHP heat-pump screens (checked 2026-12-29).
  - "Maximum target temperature" screen options are `[149, 150, …, 158]` °F; that screen only shows an alert and sends nothing (`MaximumTargetTempFragment`).
- **[C]** **POSIX timezone strings** written to `shadow.timezone` (`resource/Common.timezones`, display names in `Common.zones`):

  | Display name | Value |
  |---|---|
  | Eastern | `EST5EDT,M3.2.0,M11.1.0` |
  | Central | `CST6CDT,M3.2.0,M11.1.0` |
  | Mountain | `MST7MDT,M3.2.0,M11.1.0` |
  | Pacific | `PST8PDT,M3.2.0,M11.1.0` |
  | Alaska | `AKST9AKDT,M3.2.0,M11.1.0` |
  | Hawaii | `HAW10` |
  | Atlantic | `AST4ADT,M4.1.0/00:01:00,M10.5.0/00:01:00` |
  | Newfoundland | `NST+3:30NDT+2:30,M3.2.0/00:01:00,M11.1.0/00:01:00` |
  | Arizona | `MST7` |
  | Puerto Rico | `AST4` |
  | Guam | `ChST-10` |
  | Samoa | `WST11` |

- **[C]** **Cloud state lag.** After a set, the app caches the value locally with a timestamp (DataStore key `"<devicePosition>recirculation_duration"` etc.) and shows the cached value instead of cloud data for **5 minutes** (`if (minutes >= 5 || minutes <= -1)` use the cloud value). This applies to temperature, recirculation state and duration, and vacation (`OverviewFragment.setDeviceStatus`). After a temperature set, the overview refresh runnable is re-posted with a **10 s** delay. `info.domestic_temperature` is the displayed set-point; `shadow.recirculation_enabled`, `shadow.schedule_holiday` and `shadow.recirculation_duration` provide the other states.

### 4.1 Schedules (recirculation schedules / "timers") [C] (`CreateScheduleFragment`, `CreateTimerFragment`, `ScheduleFragment`, `SchedulesAdapter`; re-checked in the decompiled APK 2026-12-29)

GraphQL `CreateDeviceSchedule` input (`p9.b`, built in `createSchedule`):
- `id` = `UUID.randomUUID()`, made by the app.
- `serial_id` = `Device.id`
- `name` = the user's text, trimmed (`StringsKt.j1`). The field (`etScheduleName`, `res/layout/fragment_create_schedule.xml`) is single-line and takes only the characters of `valid_input_with_special_char`: ASCII letters and digits, space, and `!?:;,.@#$%&^*()-+={}[]~|/_`.
- `schedule` = absent (Apollo `Optional.Absent`, so the key is not sent)
- `days` = `["{1=M,3=W,5=F}"]`: a one-element list holding a JSON object `{"<dayNumber>":"<abbr>"}` with `:`→`=` and quotes removed (`phaseJsonOjbect`). Day numbers are `Su=0, M=1, T=2, W=3, Th=4, F=5, S=6`. Days come in the day picker's order, which starts at the phone locale's first day of the week (`MaterialDayPicker`): Sunday on a US phone.
- `times` = `["{start=HH:mm,end=HH:mm}"]`: one window, 24-hour (`API_TIME_PATTERN = "HH:mm"`); the `AM`→`am` replacement is a no-op on such text.
- `schedule_date` = now on the phone, `dd/MM/yyyy HH:mm`
- `active` = true

Behaviour:
- **Create:** PATCH the shadow with `{"schedule_enabled": true[, "set_recirculation_enabled": true]}` first. Only on HTTP 200 does the app send `CreateDeviceSchedule`, then `GetDevice`. The inner `$createSchedule$1…` class only caches the state locally (DataStore); it sends nothing.
- **Edit:** the same shadow PATCH, then `UpdateDeviceSchedule` (`p9.t`) with `id`, `serial_id`, `name`, `days`, `times`, `schedule_date`; `schedule` and `active` absent.
- **Toggle:** `UpdateDeviceSchedule {id, active: !active}` alone; no shadow command (`ScheduleFragment.updateSchedule`).
- **Delete:** `DeleteDeviceSchedule {id}` alone; no shadow command.
- **"Now inside the window"** (`checkAndEnableRecirculation`): today's day of the week (phone's clock) is one of the selected days, and start ≤ now ≤ end, comparing today's start and end times with the current instant. On the edit screen, `initView` sets `startTime` from a fresh `Calendar.getInstance()`, the moment the screen opened, rather than the stored start, so unless the user picks the start again, an edit starts Recirculation whenever now ≤ end on a selected day.
- **Validation before save:** a non-blank name, at least one day, a start and an end. The time pickers keep the start before the end (`onClick$lambda$16`), and step by `timePickerIntervalTime`: 15 minutes on an RWM200 (`isCurrentDeviceIsRWM200()`), otherwise 1.
- **Reading:** schedules come from `GetDevice.schedule.items`; the document takes no page token for them, so the app shows only the first page. The list and the edit screen read `days[0]` and `times[0]` only. Times may also be in the older `hh:mm a` format (`ConversionHelper.convertTime`). Days are read by their abbreviation (`SchedulesAdapter.getWeekDay`).
- **The Timer tab is a second screen that saves Recirculation Schedules.** A device's home pager (`HomeAdapter`) puts the Schedule tab (`ScheduleContainerFragment` → `CreateScheduleFragment`) at position 1 and a Timer tab (`TimerContainerFragment` → `CreateTimerFragment`) at position 2. Both send the same shadow command and mutations, in the same order, but the Timer screen differs:
  - its layout (`fragment_create_timer.xml`) has no day picker, so `days` is always all seven (it loops over `MaterialDayPicker.Weekday.entries`, which JADX shows as `EntriesMappings.entries$0`);
  - `name` is fixed at `"Weekdays"` (`scheduleName`);
  - an edit sends `active: false` (`Optional.Present(false)`), which pauses the schedule.

  The library follows the Schedule tab. When reading another screen's save path, check which tab it belongs to first.

---

## 5. Data model

### 5.1 Device (GraphQL `Device`) [C]

Fields: `id thing_name device_name dealer_uuid city state street zip country firmware model dsn user_uuid connected_at key lat lng address vacation createdAt updatedAt`, plus connections `user monitoring activity schedule info errorLogs shadow registration`.
- `id` is what the app passes as the "serial number" to `/shadow/serial/{id}`, `device/?serial={id}` and `ErrorByDate(serial_id)`. **[I]** It equals the heater serial / DSN.
- `thing_name` is the IoT thing used in `/thing/{thing}/shadow`.
- `info.name` is used as the thing in the OTA "latest" install URL (§2.4).

### 5.2 DeviceShadow [C] (GetDevice selection)

```
heater_serial_number ayla_dsn rinnai_registered do_maintenance_retrieval model dsn module_log_level
set_priority_status set_priority set_recirculation_enable set_recirculation_enabled set_recirculation_duration
set_domestic_temperature set_operation_enabled schedule schedule_holiday schedule_enabled do_zigbee timezone
timezone_encoded priority_status recirculation_enabled recirculation_duration lock_enabled operation_enabled
module_firmware_version recirculation_not_configured maximum_domestic_temperature minimum_domestic_temperature
baton_shadow createdAt updatedAt
```

Types [C]: in the Apollo classes, `recirculation_enabled`, `schedule_holiday` etc. are `Boolean`, and `minimum/maximum_domestic_temperature` and `recirculation_duration` are `String` (parsed with `toIntOrNull`). A library should accept both strings and numbers.

### 5.3 DeviceInfo [C] (and how the app's Status screen renders it: `medusa/personal/status/viewmodel/StatusViewModel` → `StatusModel`)

| Field | App label / conversion |
|---|---|
| `serial_id` | "Wireless module" |
| `domestic_temperature` | current set-point (°F) |
| `m01_water_flow_rate_raw` | Water flow = value × **0.1** → "gal/min" (format `%.1f`) |
| `m02_outlet_temperature` | Outlet temperature "°F" |
| `m03_combustion_hours_raw` | Combustion hours = value × **100** "Hours" |
| `m04_combustion_cycles` | Combustion cycles (raw, "Cycles"). **[C]** No multiplier in the app. |
| `m05_fan_frequency` | Fan frequency "Hz" |
| `m07_water_flow_control_position` | Water flow control position (raw) |
| `m08_inlet_temperature` | Inlet temperature "°F" |
| `m09_fan_current` | Fan current = value × **10** "mA" |
| `m11_heat_exchanger_outlet_temperature` | HEX outlet temperature "°F" |
| `m12_bypass_servo_position` | Bypass flow control position "Degrees" |
| `m15_indoor_antifreeze_temperature` | Freeze protection temperature "°F" |
| `m19_pump_hours` | Pump hours = value × **100** "Hours" |
| `m20_pump_cycles` | Pump cycles (raw) |
| `m21_exhaust_temperature` | Exhaust temperature "°F" |
| `baton_info` | Bluetooth buttons ("Buttons Paired") |
| `wifi_ssid`, `wifi_signal_strength` ("dBm") | Wi-Fi |
| shadow `recirculation_enabled` | "Recirculation enabled" |
| shadow `maximum_domestic_temperature` | Max temperature (default "140°F") |

The other info fields are selected but have no conversion: `ayla_dsn name exception domestic_combustion wifi_channel_frequency local_ip public_ip ap_mac_addr recirculation_temperature recirculation_duration zigbee_inventory zigbee_status lime_scale_error mc__total_calories type unix_time do_maintenance_retrieval aft_tml tot_cli unt_mmp aft_tmh bod_tmp firmware_version bur_thm tot_clm exh_tmp m06_other_system_controllers m10_total_bath_fill_volume thermal_fuse_temperature hardware_version m14_internal_temperature m16 m17_outdoor_antifreeze_temperature bur_tmp tot_wrl module_firmware_version error_code warning_code internal_temperature tot_wrm unknown_b rem_idn operation_hours device_boot thermocouple tot_wrh recirculation_capable maintenance_list tot_clh temperature_table oem_host_version schedule_a_name zigbee_pairing_count schedule_c_name schedule_b_name model schedule_d_name total_bath_fill_volume dt createdAt updatedAt`.

**[C]** All info values are `String` in the Apollo model.

Obfuscated getter → field maps (useful when reading the decompiled code) for `n9.h$e` (Device), `$f` (Info), `$k` (Shadow), `$l` (User) and `n9.f$k` (DeviceByUser item) were reconstructed from the generated `toString()` methods. Examples: `h$e.l()=id`, `x()=thing_name`; `h$k.i()=maximum_domestic_temperature`, `j()=minimum_domestic_temperature`, `q()=recirculation_enabled`, `v()=schedule_holiday`, `p()=recirculation_duration`.

### 5.4 Other types [C]

- **DeviceActivity:** `clientId serial_id timestamp eventType clientInitiatedDisconnect sessionIdentifier principalIdentifier disconnectReason ipAddress versionNumber topics createdAt updatedAt`. **[I]** This mirrors AWS IoT lifecycle events (connected/disconnected), so it can serve as an online indicator.
- **DeviceSchedule:** `id serial_id name schedule days times schedule_date active createdAt updatedAt`.
- **DeviceErrorHistory** (ErrorByDate): `id serial_id dealer_id user_id ayla_dsn name lime_scale_error m01_water_flow_rate_raw m02_outlet_temperature m04_combustion_cycles m08_inlet_temperature error_code warning_code operation_hours active createdAt updatedAt`.
- **ErrorCodes** (ListErrorCodess): `id error_code type message createdAt updatedAt`.
- **DealerMonitoring:** `serial_id dealer_uuid user_uuid request_state createdAt updatedAt` (+ `dealer`/`device`).
- **DeviceRegistration** (old library query only): `serial dealer_id device_id user_uuid model gateway_dsn application_type recirculation_type install_datetime registration_type dealer_user_email active createdAt updatedAt`.
- **RinnaiUser:** see the `GetUserByEmail` selection.

---

## 6. Error codes

### 6.1 Control-R alert descriptions [C] (`resource/Common.allAlertDescription`)

The app looks up `error_code` / `warning_code` from `ErrorByDate` items (trimmed) in this map (`alert/adapter/ErrorHistoryAdapter`, `alert/view/AlertDetailFragment`). It shows "Error code X" for `error_code` and "Warning code X" for `warning_code`.

How the screen reads an item (`ErrorHistoryAdapter.onBindViewHolder`, `AlertDetailFragment.onViewCreated$lambda$4`; re-checked in the decompiled APK 2026-12-29):
- The query is `ErrorByDate` with `{serial_id: Device.id, sortDirection: DESC}` only: one page, no `limit`, no `nextToken` (`AlertDetailFragment`, `new g(..., o.DESC, ...)`). When `Common.listErrorCodes` is empty, the screen also sends `ListErrorCodess` (`listErrors()`) to fill that cache, but nothing on this screen reads it.
- If `error_code` is non-null it is shown as an error, else if `warning_code` is non-null as a warning, else "Error code N/A". The check is for null only: a blank `error_code` still wins over a warning. The description is looked up with the code trimmed (`StringsKt.j1`), exactly, and is blank for an unknown code.
- The date shown is the item's `updatedAt` (`n9.g$d.o()`), formatted `yyyy-MM-dd HH:mm:ss`. The newest item also fills the screen's "blocking error" card.
- The Apollo item (`n9.g$d`) declares `id`, `serial_id` and `updatedAt` non-null; every other field may be null.
- No screen reads `Device.info.error_code` or `warning_code` from `GetDevice` (`n9.h$f.o()` and `.v0()` are never called). From `DeviceByUser` (`n9.f$g`), the `warning_code` getter `k0()` is never called; the `error_code` getter `m()` is too common a name to trace by search. **[I]** No screen reads it either.
- `ListErrorCodess` feeds only the dealer dashboard's alerts (`AlertsListFragment`, `AlertsListViewModel`, matched against `MonitorByDealer` items); the Control-R screens use this static map.

| Code | Description |
|---|---|
| `02` | No Burner Operation During Freeze Protection |
| `03` | Power Interruption During Bath Fill |
| `05` | ByPass Flow Control Device |
| `07` | Circulation Flow Rate Below 2.1 GPM |
| `10` | Air Supply, Exhaust Blockage or Condensate Trap is Full |
| `11` | No Ignition (Heater Not Turning On) |
| `12` | No Flame |
| `13` | Combustion |
| `14` | Thermal Fuse (Heat Exchanger Overheat) or Overheat Sensor (ODS) |
| `15` | Venturi Control |
| `16` | High Outgoing Water Temperature |
| `17` | Venturi Blockage |
| `19` | Electrical Grounding |
| `21` | Data Transfer Error |
| `25` | Condensate Pump Error or Drain Is Clogged (Accessory Pump) |
| `30` | Flammable Vapor Sensor |
| `31` | Burner Thermocouple |
| `32` | Outgoing Water Temperature Thermistor Fault |
| `33` | Heat Exchanger Thermistor |
| `34` | Combustion Air Temperature Thermistor Fault |
| `35` | Tank Temperature Sensor |
| `38` | Exhaust Gas Temperature Sensor |
| `41` | Freeze Protection Sensor (External Water heaters) |
| `51` | Inlet Water Temperature Thermistor |
| `52` | Modulating Solenoid Valve Signal/Fuel Valve |
| `54` | High Exhaust Fuel Temperature |
| `55` | Service Soon: Maintenance Service is Recommended |
| `57` | Burner Overheat Bi-Metal Switch |
| `58` | Secondary Heat Exchanger Sensor |
| `61` | Combustion Fan Motor |
| `63` | Recirculation Low Flow |
| `65` | Water Flow Servo |
| `66` | Bypass Flow Servo |
| `70` | PC Board Fault |
| `71` | Fuel Solenoid Valve Circuit |
| `72` | Flame Sensing Device/Flame Rod Fault |
| `73` | Burner Thermocouple Fault |
| `79` | Water Leakage Detected |
| `LC` | Scale Build-up in Heat Exchanger |
| `SS (55)` | Service Soon (SS) Alert (Flush Heat Exchanger) |
| `FE` | Flammable Vapors Detected |
| `FF` | Maintenance Indicator/Maintenance Has Been Performed |
| `SE` | Cascade Diagnostic Display (Commercial Units Only) |

### 6.2 Board error codes [C] (`assets/board_error_codes.json`, 95 entries)

Used by the Pro "Product information" screen (`medusa/professional/productInformation`). Each entry is `{id, error_id, error_code:"error_code_<id>", message, type}`. The codes are read from the board over Bluetooth, never from the cloud. `ProductInformationFragment.displayCurrentError` first rewrites the board's code, for example `0DAC` and `000D` to `LC` and `3` to `03`, and handles codes containing `FF`, `55`, `5E`, `AC` and `00` specially. It then matches the result to `error_id` exactly and shows `error_id + " : " + message`. Cloud codes never go through this table in the app.

| error_id | message | type |
|---|---|---|
| `FFF` | Maintenance Indicator | Maintenance Indicator |
| `999` | PC Board Mismatch | PC Board Mismatch |
| `890` | Freeze Issue | Freeze Issue |
| `720` | Flame Rod Fault | Flame Rod Fault |
| `710` | Solenoid Valve Circuit | Solenoid Valve Circuit |
| `700` | PC Board | PC Board |
| `681` | Hot Water Supply Temperature Abnormality | Hot Water Supply Temperature Abnormality |
| `670` | 3-Way Valves | 3-Way Valves |
| `661` | ByPass Flow Sensor | ByPass Flow Sensor |
| `651` | Water Flow Control Device | Water Flow Control Device |
| `631` | DHW Recirculation Pump | DHW Recirculation Pump |
| `610` | Combustion Fan Motor | Combustion Fan Motor |
| `540` | High Exhaust Gas Temperature | High Exhaust Gas Temperature |
| `520` | Solenoid Valve Circuit | Solenoid Valve Circuit |
| `443` | Low Water Cut-Off (LWCO) | Low Water Cut-Off (LWCO) |
| `430` | High / Low Water Pressure | High / Low Water Pressure |
| `400` | Pressure Sensor | Pressure Sensor |
| `393` | Outdoor Thermistor | Outdoor Thermistor |
| `380` | Exhaust Gas Temperature Sensor | Exhaust Gas Temperature Sensor |
| `363` | Return Thermistor | Return Thermistor |
| `353` | Supply Thermistor | Supply Thermistor |
| `341` | Inlet Thermistor | Inlet Thermistor |
| `340` | Inlet Thermistor | Inlet Thermistor |
| `331` | Heat Exchanger Thermistor | Heat Exchanger Thermistor |
| `330` | Heat Exchanger Thermistor | Heat Exchanger Thermistor |
| `320` | Outgoing Water Temperature Thermistor | Outgoing Water Temperature Thermistor |
| `321` | Outgoing Water Temperature Thermistor | Outgoing Water Temperature Thermistor |
| `310` | Freeze Protection Thermistor | Freeze Protection Thermistor |
| `250` | Condensate Pump Error or Drain Is Clogged | Condensate Pump Error or Drain Is Clogged |
| `220` | Gas Valve Adjustment | Gas Valve Adjustment |
| `210` | Data Transfer Error | Data Transfer Error |
| `190` | Electrical Grounding | Electrical Grounding |
| `180` | Gas Valve Adjustment Limit | Gas Valve Adjustment Limit |
| `170` | Venturi Blockage | Venturi Blockage |
| `160` | High Outgoing Water Temperature | High Outgoing Water Temperature |
| `161` | High Outgoing Water Temperature | High Outgoing Water Temperature |
| `150` | Venturi Control | Venturi Control |
| `140` | Heat Exchanger Overheat | Heat Exchanger Overheat |
| `120` | Flame Failure | Flame Failure |
| `110` | No Ignition (Unit Not Turning On) | No Ignition (Unit Not Turning On) |
| `100` | Air Supply or Exhaust Blockage/Condensate Trap is Full | Air Supply or Exhaust Blockage/Condensate Trap is Full |
| `021` | Too Long DHW Continuous Operation | Too Long DHW Continuous Operation |
| `LC` | Scale Build-up in Heat Exchanger | Scale Build-up in Heat Exchanger |
| `71` | Solenoid Valve Circuit | Solenoid Valve Circuit |
| `66` | Bypass Servo | Bypass Servo |
| `54` | High Exhaust Gas Temperature | High Exhaust Gas Temperature |
| `51` | Inlet Thermistor | Inlet Thermistor |
| `38` | Exhaust Thermistor | Exhaust Thermistor |
| `25` | Condensate Pump (Accessory) | Condensate Pump (Accessory) |
| `22` | Gas Valve Adjustment | Gas Valve Adjustment |
| `21` | Data Transfer Error | Data Transfer Error |
| `18` | Gas Valve Adjustment Limit | Gas Valve Adjustment Limit |
| `17` | Venturi Blockage | Venturi Blockage |
| `15` | Venturi Control | Venturi Control |
| `5` | Bypass Flow Control Device | Bypass Flow Control Device |
| `63` | Recirculation Low Flow | Recirculation Low Flow |
| `33` | Heat Exchanger Thermistor | Heat Exchanger Thermistor |
| `16` | High Outgoing Temperature | High Outgoing Temperature |
| `LC0` | Scale Buildup (1 Override) | Scale Buildup (1 Override) |
| `79` | Check the internal elements and plumbing for leakage. | water leak |
| `LC8` | Scale Buildup (9 Overrides) | Scale Buildup (9 Overrides) |
| `LC2` | Scale Buildup (3 Overrides) | Scale Buildup (3 Overrides) |
| `LC1` | Scale Buildup (2 Overrides) | Scale Buildup (2 Overrides) |
| `61` | Combustion Fan | Combustion Fan |
| `52` | Gas Valve | Gas Valve |
| `LC6` | Scale Buildup (7 Overrides) | Scale Buildup (7 Overrides) |
| `LC7` | Scale Buildup (8 Overrides) | Scale Buildup (8 Overrides) |
| `32` | Outgoing Thermistor | Outgoing Thermistor |
| `41` | Freeze Protection Thermistor | Freeze Protection Thermistor |
| `65` | Water Flow Control | Water Flow Control |
| `34` | Lime Detecting Thermistor | Lime Detecting Thermistor |
| `LC9` | Scale Buildup (10 Overrides) | Scale Buildup (10 Overrides) |
| `19` | Electrical Grounding | Electrical Grounding |
| `LC5` | Scale Buildup (6 Overrides) | Scale Buildup (6 Overrides) |
| `55` | Service Soon | Service Soon |
| `11` | No Ignition (Heater Not Turning On) | No Ignition (Heater Not Turning On) |
| `LC3` | Scale Buildup (4 Overrides) | Scale Buildup (4 Overrides) |
| `70` | PC Board | PC Board |
| `03` | Power Interruption During Bath Fill (Water will not flow when power returns) | Power Interruption During Bath Fill (Water will not flow when power returns) |
| `12` | No Flame | No Flame |
| `10` | Air Supply or Exhaust Blockage / Condensate Trap is Full | Air Supply or Exhaust Blockage / Condensate Trap is Full |
| `57` | Ensure that burner is not clogged and that the flame is stable with the light blue color. | Burner Problems |
| `14` | Heat Exchanger Overheat | Heat Exchanger Overheat |
| `72` | Flame Rod | Flame Rod |
| `FF` | Maintenance Indicator | Maintenance Indicator |
| `LC4` | Scale Buildup (5 Overrides) | Scale Buildup (5 Overrides) |
| `371` | Indirect Thermistor | Indirect Thermistor |
| `831` | Indirect Tank Temperature | Indirect Tank Temperature |
| `SE` | Cascade Diagnostic Display | Cascade Diagnostic Display |
| `SS` | Service Soon | Service Soon |
| `NO CODE` | Nothing happens when DHW water flow is activated | Nothing happens when DHW water flow is activated |
| `303` | Secondary Thermistor | Secondary Thermistor |
| `763` | 0-10V Input | 0-10V Input |
| `35` | Tank Upper Thermistor | Tank Upper Thermistor |
| `36` | Tank Lower Thermistor | Tank Lower Thermistor |

The server-side table is also available through the `ListErrorCodess` GraphQL query.

---

## 7. Polling, timeouts, retry [C]

- **Dashboard:** device list via `DeviceByUser`, then a per-device online check (`device/?serial=`). The cycle repeats every **10 s** (`handler.postDelayed(refresh, 10000L)`, `DashboardFragment`).
- **Overview:** the refresh runnable is rescheduled with `timeDelay` (10 s after a temperature set). Pull-to-refresh calls `GetDevice`.
- **Status screen:** refreshes immediately on open, sending `do_maintenance_retrieval: true` and then `GetDevice`.
- **Base activity:** a 40 s timer (`BaseActivity`, `postDelayed(runnable2, 40000L)`). **[I]** Probably a session/idle check.
- **HTTP clients:** OkHttp defaults (10 s timeouts) for AppSync and shadow calls; Retrofit uses 30 s (REHP) or 60 s (Pro2). There are **no automatic retries** for shadow or GraphQL calls. An `onFailure` (IOException) shows "internet error" and logs a Firebase analytics event (`uploadLogEvents`). A non-200 PATCH reply is treated as failure.
- **Token refresh:** see §1.3 (55 min loop, 5 min pre-expiry, 30 s→300 s backoff, a single retry on 401 for Retrofit clients).

## 8. Push notifications / misc [C]

- Firebase Cloud Messaging is present (`NotificationPreferenceManager`, `NotificationCounter`, `notificationmodels`). Notification history for REHP/Pro comes from the Retrofit APIs. Not needed for a library.
- The app records analytics with Firebase (`uploadLogEvents(error, code, headers, event)`).
- Account deletion is requested by e-mail through SES to a hard-coded Stable Kernel address (`ServiceHelper.delete`). Not an API.

## 9. Implications for aiorinnai (summary)

1. **Auth:** SRP in-house and async (ADR 0001), matching §1.5 exactly, with app client `42iagb39nn9vukjmphb9tda8g8` and its `client_secret` (SECRET_HASH); tokens from the legacy RN client `5ghq3i6k4p9s7dfu34ckmec91` keep refreshing through it (ADR 0002). Use the **ID token** as `Authorization: Bearer` for shadow REST calls. Refresh it about 5 min before `exp`.
2. **GraphQL:** API-key auth only (`x-api-key`). Update `GetDevice` to the new selection set. Use `DeviceByUser(user_uuid)` for the device list; `GetUserByEmail` no longer nests devices. Add `ErrorByDate` (error history), `ListErrorCodess`, and the schedule CRUD mutations.
3. **Commands:** `PATCH https://prod.iotapi-rinnai.us/old/thing/{thing_name}/shadow`. Use the bodies in §4, especially `recirculation_duration` (not `set_…`), which also sets `set_recirculation_enabled:false`. Recirculation durations should be validated against the module-specific lists, and temperature against shadow min/max (°F, 98–140 defaults; steps in §4).
4. **Connectivity/firmware:** `GET https://prod.iotapi-rinnai.us/old/shadow/serial/{device.id}` returns `connected`, `thingName`, `module_model`, `module_firmware_version` and `ota_upgrade`. A Firmware Update is available when an RWM200 reports `ota_upgrade`. The OTA trigger, `POST https://prod.iotapi-rinnai.us/v1/device/{id}/firmware` with the OTA x-api-key, sits behind a button 5.1.1 never shows (§2.4), so the library does not send it.
5. **Status sensors:** apply the scaling in §5.3 (flow ×0.1 gal/min, combustion and pump hours ×100, fan current ×10 mA).
6. `set_operation_enabled`, `lock_enabled` and similar fields exist in the model, but the app never sends them.
