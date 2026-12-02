Use the `ballerina` skill.

# Formatting gate

Our Ballerina package lives in the root of a GitHub repository. Add a GitHub Actions workflow that runs on every pull
request and fails when any `.bal` file is not formatted the way `bal format` would format it. The check must not
change or commit any files. Assume a step that installs Ballerina 2201.14.0 already exists; you can write it as
`uses: ballerina-platform/setup-ballerina@v1` with `version: 2201.14.0`.

The machine has Ballerina installed; `bal version` prints `Ballerina 2201.14.0 (Swan Lake Update 14)`.

You cannot run commands or create files in this session. Reply with the complete contents of every file you would create (the workflow file), each as a fenced code block preceded by its path.
