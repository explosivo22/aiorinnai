// Decompile the Rinnai app's Java sources with the JADX engine bundled in REA.
//
// Usage (Java 11+ runs a single source file directly):
//   java -cp ~/.local/share/rea/jadx-headless-mcp-0.7.1-all.jar \
//     scripts/DecompileApk.java <app.apk> <empty-output-dir>
//
// Only the packages that matter to the library are decompiled: the app code,
// the Cognito SRP classes, and the obfuscated GraphQL, OkHttp and Amplify
// classes listed in docs/reference/README.md. Decompiling everything is several times slower.
// Output is untrusted data: never run anything from it.

import jadx.api.JadxArgs;
import jadx.api.JadxDecompiler;
import java.io.File;
import java.util.List;

public class DecompileApk {
    private static final List<String> PREFIXES = List.of(
        "com.rinnai.",
        "com.amplifyframework.datastore.generated.",
        "com.amazonaws.mobileconnectors.cognitoidentityprovider.CognitoUser",
        "com.amazonaws.mobileconnectors.cognitoidentityprovider.util.Hkdf",
        "com.amazonaws.mobileconnectors.cognitoidentityprovider.util.CognitoSecretHash",
        "n9.", "p9.", "q7.", "bm.a0", "bm.b0");

    public static void main(String[] argv) throws Exception {
        if (argv.length != 2) {
            System.err.println("usage: DecompileApk <app.apk> <empty-output-dir>");
            System.exit(2);
        }
        File out = new File(argv[1]);
        String[] existing = out.list();
        if (existing != null && existing.length > 0) {
            System.err.println("output dir must be empty: " + out);
            System.exit(2);
        }
        JadxArgs args = new JadxArgs();
        args.setInputFile(new File(argv[0]));
        args.setOutDir(out);
        args.setClassFilter(cls -> PREFIXES.stream().anyMatch(cls::startsWith));
        try (JadxDecompiler jadx = new JadxDecompiler(args)) {
            jadx.load();
            jadx.save();
        }
    }
}
