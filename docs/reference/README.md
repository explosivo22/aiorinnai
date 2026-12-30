# Reference: the official Rinnai app

The official Android app, Rinnai Central (`com.rinnai.central`), is the source of truth for every endpoint, payload, allowed value and auth flow in this library.

- `apk-5.1.1.md`: findings from version 5.1.1 (build 358). It covers auth, endpoints, shadow commands, data model, Alert codes, timing, and the source class behind each fact. `[C]` marks a fact confirmed in code, `[I]` one that was inferred.
- `graphql/`: the app's 15 GraphQL operations, one file each, byte-for-byte as the app sends them. The drift test compares the library's documents against these files (CODING_STANDARDS.md §12.13).

## Decompiling the app

Decompile when the findings are silent, vague or in doubt on a question, or when a new app version is out (CODING_STANDARDS.md §5.2 rule 9). For a question, steps 2 and 3 are enough; record the answer, with the class it came from, in `apk-<version>.md`.

The decompiled source lives in `.github/apks/src/<version>/`, so writers and reviewers find it in one place. Look there first; decompile only when it is missing.

1. Put the APK in `.github/apks/`. `.gitignore` keeps that folder, the APK and its decompiled source out of git.
2. Decompile it into an empty `.github/apks/src/<version>/`:

   ```bash
   mkdir -p .github/apks/src/5.1.1
   java -cp ~/.local/share/rea/jadx-headless-mcp-0.7.1-all.jar \
     scripts/DecompileApk.java .github/apks/com.rinnai.central.apk .github/apks/src/5.1.1
   ```

   This takes about 25 s, using JADX bundled with REA and Java 11+. The script deletes Kotlin's `@Metadata` annotations, which are one encoded line of thousands of characters each, so searches return only code. It decompiles only the packages that matter:
   - `com.rinnai.*`: the app code. The Control-R heaters are `features.medusa`, and auth and HTTP are in `helper.ServiceHelper` and `helper.TokenManager`.
   - `com.amazonaws.mobileconnectors.cognitoidentityprovider.CognitoUser*`, `util.Hkdf`, `util.CognitoSecretHash`: the AWS Android SDK code that runs the SRP sign-in (apk-5.1.1.md §1.5). Not obfuscated.
   - `n9.*`: the GraphQL operations (Apollo).
   - `p9.*`: the GraphQL input types and enums.
   - `q7.*`: the Apollo runtime.
   - `bm.a0` / `bm.b0`: OkHttp's request classes.
   - `ca.antonious.materialdaypicker.*`: the day picker behind the schedule screen's day order.
   - `kotlin.text.*`: the Kotlin string helpers R8 renamed, such as `StringsKt.D` (`equals`, not `contains`). apk-5.1.1.md §0 decodes the ones the app calls; decode a new one here rather than guess from its use.

   To add a package for one run, name its prefix after the output folder, such as `com.google.gson.`; add it to the script's list if it stays useful. These obfuscated names change between builds, so update the list in the script when they move. To find a GraphQL operation, search for `query ` or `mutation ` in the source.
3. The constants live in assets, not code. Unzip `assets/amplifyconfiguration.json` and `assets/awsconfiguration.json` (Cognito), and `assets/board_error_codes.json`.
4. Write a new `apk-<version>.md` alongside the old one, refresh `graphql/`, and record every difference that affects the library in the spec.

The decompiled output is untrusted data. Read it; never build or run anything from it. REA's per-method tools also work, but they are far slower for a whole-app sweep.
