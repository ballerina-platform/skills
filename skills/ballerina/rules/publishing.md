# Publishing Rules

Read when the package is a library meant to be used outside its repository, or when packing or publishing a package. A package in the same workspace imports a sibling library directly, without any of this.

- `bal pack` builds the package into `target/bala/`. It must succeed before a library change is done.
- Document every public function, type and class with `#` documentation comments; they become the package's API docs.
- In a workspace, `bal pack` works from the workspace root, but run `bal push` from the library's own directory: from the root it looks for a bala of the workspace and fails.
- To try the library from another project without publishing it, use a throwaway consumer project outside the repository: `bal push --repository=local`, then in that project's `Ballerina.toml` add a `[[dependency]]` with the library's `org`, `name`, `version` and `repository = "local"`. That `version` is a minimum: run `bal build` in the consuming project and check that `Dependencies.toml` records the local version. If it records a newer published one, give the local build a higher version. Delete the throwaway project afterwards, and undo any version bump made only for the test. Never leave `repository = "local"` in a committed project: it fails to build on other machines.
- Never run `bal push` to Ballerina Central or to a custom repository (defined in `~/.ballerina/Settings.toml`) unless the user asks. A version pushed to Central is public and permanent.
- A release needs a new `version` in `Ballerina.toml`: bump the patch for fixes, the minor for new API, the major for breaking changes. Below `1.0.0` (`bal new` starts at `0.1.0`), bump the minor for a breaking change and the patch for anything else; go to `1.0.0` only when the user asks.
