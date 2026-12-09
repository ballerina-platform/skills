# Scan Rules

Read when `bal scan` reports issues, or before changing `Scan.toml` or adding a `@scan:Suppress` annotation.

- `bal scan` exits 0 even when it finds issues, unless the project sets a gate (`[gate]` in `Scan.toml`, or `--fail-on-severity`). Read the reported issues, not only the exit code. A non-zero exit with no issues listed means the scan did not run (a compile error, an analyzer that failed to download): read the error.
- Each issue names its rule (`ballerina:1`, `ballerina/http:2`), file and line. `bal scan --list-rules` lists the rules available to the package with their kind and severity.
- If it says the dependencies are not locked in `Dependencies.toml`, run `bal build` first. If the message stays after a build, report it to the user.
- Fix the issues in the files you changed. Report issues in code you didn't touch instead of fixing them, unless the user asks. If a gate fails only on those, say so and stop; don't fix or suppress them to pass it.
- Fix the code rather than silencing the rule. Suppress only a false positive, or a risk the user accepts, naming the rule and the reason: `@scan:Suppress {rules: ["ballerina/crypto:2"], reason: "Legacy hash kept for the migration window"}` (with `import ballerina/scan;`). It covers the findings inside the construct it is attached to, so put it on the smallest declaration that holds the finding: a local or module variable, function or resource method, parameter, field, listener. It can't go on a plain statement (`if`, a call, an assignment); assign the result to a local variable and annotate that. On a service or class it does not reach the members' findings.
- To get a clean scan, don't change `Scan.toml` (rule `include`/`exclude`, `excludeTests`, `[gate]`, analyzers, platforms) and don't pass `--exclude-rules`, `--exclude-tests` or `--ignore-suppressions`. Change those settings only when the user asks.
- Analyzers declared in `Scan.toml` are compiler plugins that `bal scan` downloads and runs. Add one only when the user asks, and treat it like adding a dependency.
- In a workspace, run `bal scan` from the root; with scan tool 1.1.0 or later it scans each package in dependency order. With an older tool (`bal tool list` shows the version), run it in each package directory.
