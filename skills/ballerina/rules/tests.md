# Test Rules

Read when writing Ballerina tests.

- Use the `ballerina/test` module and any service-specific test libraries.
- Annotate every test function with `@test:Config`. An unannotated function in `tests/` is skipped silently, and `bal test` still passes.
- Test an HTTP service through an `http:Client` against the running service — assert its public contract, not internals.
- Override `configurable` values for tests in `tests/Config.toml` (not the package's `Config.toml`).
- To fake a downstream HTTP API, start a stub `service` on its own port in `tests/` and point the client's URL configurable at it in `tests/Config.toml`. Prefer this to mocking `http:Client`.
- To mock another client or connector, wrap its construction in a small init function so `@test:Mock` can replace it.
- Use `dependsOn` only when test ordering is the behavior under test — not to sequence otherwise-independent tests.
