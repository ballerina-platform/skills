# Workspace Rules

Read when a repo holds more than one package — a root `Ballerina.toml` with a `[workspace]` section.

A workspace is also how you keep a service and a companion `main` (mock producer, seeder, CLI) **separately runnable**. This is a packaging choice, not a language limit: a single package may hold both — module initialization runs, then `main` runs to completion, then the listeners start.

That ordering is why one package is usually the wrong home for a companion script:

- Starting the service also runs the `main`.
- Listeners do not start until `main` **returns**. A `main` that blocks — polling, sleeping, waiting on input — leaves the service unreachable for as long as it runs.
- A `main` that returns an error aborts the program, and the listeners never start at all.

Keep a `main` in the same package only when it is genuinely startup work that must finish before serving begins.

## Creating a new package

From the workspace root, run `bal new <dir>` (with `-t lib` or `-t service` as needed). It creates the package and adds it to the `packages` array of the root `Ballerina.toml`; don't add it to the array by hand. `bal new` sets the package's `org` to your OS user name; change it to the org the other packages use, since a workspace allows only one. Then check that the root `Ballerina.toml` has one `packages` key listing each package once: if the array was empty (`[]`) or had a trailing comma, `bal new` adds a second `packages` key, and it lists a package again if it was already there.

## Running commands

Run `bal build` and `bal test` from the workspace root to cover every package; to target one package, pass its directory, for example `bal test orders`. `bal scan` covers the workspace from the root with scan tool 0.13.0 or later (workspaces need Ballerina 2201.13.0 or later anyway); with an older one (`bal tool list` shows the version), run it in each package directory. Format only the files you changed (`bal format <file>`).

## Guidelines

- Always prefer modifying existing packages over creating new ones.
- The root workspace `Ballerina.toml` should only contain a `[workspace]` section.
- Do not modify existing package `Ballerina.toml` files for dependency management.
