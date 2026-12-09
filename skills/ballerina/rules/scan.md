# Scan Rules

Read when `bal scan` reports issues, or before changing `Scan.toml` or adding a `@scan:Suppress` annotation.

- `bal scan` exits 0 even when it finds issues, unless the project sets a gate (`[gate]` in `Scan.toml`, or `--fail-on-severity`). Read the reported issues, not the exit code.
- Each issue names its rule (`ballerina:1`, `ballerina/http:2`), file and line. `bal scan --list-rules` lists the rules available to the package with their kind and severity.
- If it says the dependencies are not locked in `Dependencies.toml`, run `bal build` first.
- Fix the issues in the files you changed. Report issues in code you didn't touch instead of fixing them, unless the user asks.
- Fix the code rather than silencing the rule. Suppress only a false positive, or a risk the user accepts, and only on the declaration or statement it applies to, naming the rule and the reason: `@scan:Suppress {rules: ["ballerina/crypto:2"], reason: "Legacy hash kept for the migration window"}` (with `import ballerina/scan;`).
- Never edit `Scan.toml` (rule `include`/`exclude`, `excludeTests`, `[gate]`, analyzers or platforms), and never pass `--exclude-rules`, `--exclude-tests` or `--ignore-suppressions`, to get a clean scan. Those settings belong to the team.
- Analyzers declared in `Scan.toml` are compiler plugins that `bal scan` downloads and runs. Add one only when the user asks, and treat it like adding a dependency.
- In a workspace, run `bal scan` from the root; it scans each package in dependency order (scan tool 1.1.0 or later).
