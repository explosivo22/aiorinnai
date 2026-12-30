// Decompile the Rinnai app's Java sources with the JADX engine bundled in REA.
//
// Usage (Java 11+ runs a single source file directly):
//   java -cp ~/.local/share/rea/jadx-headless-mcp-0.7.1-all.jar \
//     scripts/DecompileApk.java <app.apk> <empty-output-dir> [extra-prefix ...]
//
// Only the packages that matter to the library are decompiled: the app code,
// the Cognito SRP classes, the day picker, and the obfuscated GraphQL, OkHttp
// and Amplify classes listed in docs/reference/README.md. Decompiling
// everything is several times slower. Each extra prefix adds one more package
// or class name prefix, such as "ca.antonious." or "bm.".
//
// Kotlin's @Metadata annotations are deleted from the output: each is one
// line of several thousand encoded characters that no reader needs, and they
// swamp every search.
//
// Output is untrusted data: never run anything from it.

import jadx.api.JadxArgs;
import jadx.api.JadxDecompiler;
import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.stream.Collectors;
import java.util.stream.Stream;

public class DecompileApk {
    private static final List<String> PREFIXES = List.of(
        "com.rinnai.",
        "com.amplifyframework.datastore.generated.",
        "com.amazonaws.mobileconnectors.cognitoidentityprovider.CognitoUser",
        "com.amazonaws.mobileconnectors.cognitoidentityprovider.util.Hkdf",
        "com.amazonaws.mobileconnectors.cognitoidentityprovider.util.CognitoSecretHash",
        "ca.antonious.materialdaypicker.",
        "n9.", "p9.", "q7.", "bm.a0", "bm.b0",
        "kotlin.text.");

    public static void main(String[] argv) throws Exception {
        if (argv.length < 2) {
            System.err.println("usage: DecompileApk <app.apk> <empty-output-dir> [extra-prefix ...]");
            System.exit(2);
        }
        File out = new File(argv[1]);
        String[] existing = out.list();
        if (existing != null && existing.length > 0) {
            System.err.println("output dir must be empty: " + out);
            System.exit(2);
        }
        List<String> prefixes = new ArrayList<>(PREFIXES);
        prefixes.addAll(Arrays.asList(argv).subList(2, argv.length));
        JadxArgs args = new JadxArgs();
        args.setInputFile(new File(argv[0]));
        args.setOutDir(out);
        args.setClassFilter(cls -> prefixes.stream().anyMatch(cls::startsWith));
        try (JadxDecompiler jadx = new JadxDecompiler(args)) {
            jadx.load();
            jadx.save();
        }
        stripKotlinMetadata(out.toPath());
    }

    private static void stripKotlinMetadata(Path root) throws IOException {
        List<Path> sources;
        try (Stream<Path> walk = Files.walk(root)) {
            sources = walk.filter(p -> p.toString().endsWith(".java")).collect(Collectors.toList());
        }
        for (Path source : sources) {
            List<String> lines = Files.readAllLines(source, StandardCharsets.UTF_8);
            List<String> kept = lines.stream()
                .filter(line -> !line.stripLeading().startsWith("@Metadata("))
                .collect(Collectors.toList());
            if (kept.size() != lines.size()) {
                Files.write(source, kept, StandardCharsets.UTF_8);
            }
        }
    }
}
