# Ballerina Code Rules

Everything in this file applies to **all** Ballerina code. Read it in full.

## Domain rules — read the ones your task needs

Required rules for their domain, kept out of this file so you load only what applies. Read the matching file **before** writing that part of the code.

| Task involves | Read |
| ------------- | ---- |
| An HTTP service, or calling an HTTP API | [rules/http.md](rules/http.md) |
| An SAP system's OData or HTTP API (S/4HANA, SAP Gateway) | [rules/sap.md](rules/sap.md) |
| A producer or consumer for a broker or queue (Kafka, RabbitMQ, NATS, JMS, Solace, …), or any listener that receives events — change-data-capture included | [rules/messaging.md](rules/messaging.md) |
| A database client, or SQL queries | [rules/sql.md](rules/sql.md) |
| Building XML, checking it against a schema, binding XML to records, or types generated from an XSD (`bal xsd`) | [rules/xml.md](rules/xml.md) |
| Matching, extracting, replacing or splitting text with a regular expression | [rules/regexp.md](rules/regexp.md) |
| Rounding or formatting amounts (`decimal`) | [rules/numbers.md](rules/numbers.md) |
| A GraphQL service | write the schema first if the user has not given one, then name Ballerina records after its types |
| More than one package in the repo, or a service **plus** a `main` | [rules/workspace.md](rules/workspace.md) |
| The program connects to a broker, database, or other external server | [rules/integration-testing.md](rules/integration-testing.md) |
| Writing tests — only when the user asked for them | [rules/tests.md](rules/tests.md) |
| A `Dockerfile`, or packaging or deploying to Docker or Kubernetes | [rules/deployment.md](rules/deployment.md) |
| A library meant to be used outside its repository, or packing or publishing a package | [rules/publishing.md](rules/publishing.md) |
| `bal scan` reports issues, or changing `Scan.toml` or suppressing a rule | [rules/scan.md](rules/scan.md) |

## Structure

- Define `configurable` variables for all external values (API keys, hosts, ports, credentials).
  - Any `anydata` type works: `float`, arrays, maps and records too. Group related settings in a record; a `[server]` table in `Config.toml` binds to `configurable Server server = ?;`. Values meant to come from environment variables (`BAL_CONFIG_VAR_*`) stay simple top-level configurables.
  - Never assign hardcoded default values to configurables.
- Initialize clients at module level, before any function or service declarations.
- Declare listeners with the `listener` keyword (`listener foo:Listener lsn = new (config);`), not a `final` variable — `service ... on lsn` attachment requires it; a `final foo:Listener` fails to compile. Declare listeners and attach services statically at module level, never at runtime.
- A package may contain **both** a `main` function and services, and the startup ordering has consequences — see [rules/workspace.md](rules/workspace.md).

## Data

- Use records for all data structures. Never use or manipulate `map<json>`, `map<anydata>`, or raw `json`: define a record, convert to it (`cloneWithType()` or `fromJsonStringWithType()`), then use the record.
- Prefer closed records (`record {| ... |}`) for data shapes you own. Use an open record only when tolerating extra/unknown fields is deliberate (e.g. a loosely-specified inbound payload).
- To copy a record with one field changed: `let T {f: _, ...rest} = r in {...rest, f: v}` (a shallow copy; destructure `r.clone()` for a deep one).
- If a return typedesc is marked `<>` in API docs, define a custom record for the expected data shape.
- If a parameter type is `record {|anydata...;|}`, define or reuse an explicit named record — do not pass an anonymous literal.
- If a return type is `record {|anydata...;|}`, decide the shape, declare a named record, and assign to it.
- Do not narrow an optional or union-typed field in place — narrowing does not apply to field access. Assign the field to a typed variable first, then use that variable. Plain reads and method calls on a field (`if order.status == "NEW"`, `person.name.toUpperAscii()`) need no intermediate.

## Identifiers

- Names must be descriptive. Single letters and bare abbreviations (`x`, `res`, `tmp`) are not acceptable; **two-word camelCase** is the norm for variables, parameters and record fields (e.g., `userName`, `baseUrl`, `responseBody`).
- Exception: a record whose fields bind to external payload/JSON keys (e.g. via `cloneWithType()`) must use the **exact source key names** — even if that means single-word or PascalCase (e.g. `Name`, `CreatedDate`). The wire contract wins over the naming convention here. A key that is a Ballerina keyword is written as a quoted identifier, e.g. `string 'table;`; the JSON key `table` still binds. The same goes for any name that is a keyword, such as the langlib function `string:'join`.
- Common domain words are reserved keywords: `order`, `field`, `worker`, `type`, `table`, `transaction`, `start`, `check`, `from`, `select`, `limit`, `join`, `map`, `error`. As a variable name they fail with errors that don't name the keyword (*invalid token 'order'*, *missing identifier*, *cannot assign a value to a type definition*). Pick another name (`purchaseOrder`), or quote it (`'order`).

## Function Calls

- Dot notation (`.`) for normal functions. Arrow notation (`->`) for remote and resource functions.
- Resource function invocation: `clientVar->/path/["param"].get(key="value")`
- Pass optional and later arguments by **name**: `client->post("/path", message = payload)`. A single or first required argument may stay positional (`caller->ack(message)`, `xmldata:parseBytes(bytes)`).
- A remote call (`->`) may stand alone, be the whole right-hand side of an assignment, or be returned — `return c->get("/a");` is fine. It may **not** appear nested inside a larger expression: `io:println(check c->get("/a"))` fails with *action invocation as an expression not allowed here*. Assign it to a variable first.
- `start` and `wait` are actions too: `futures.push(start fetch())` and `test:assertEquals(check wait f, 1)` fail the same way. Write `future<int> f = start fetch();` and `int value = check wait f;` as their own statements.

## Type Safety

- Declare types explicitly in all variable declarations and `foreach` statements.
- To narrow a union or optional type, assign it to a separate typed variable first (see Data, above).

## Imports

- Each `.bal` file must have its own import statements.
- Import only packages your code actually references — `bal build` errors on unused imports. Don't pre-import a connector's dependency module (e.g. `ballerina/sql` behind a database client) unless your code names a type from it. Exception: the SQL `.driver` packages (below) are deliberate side-effect-only imports — keep them even though they look unused (see [rules/sql.md](rules/sql.md)).
- Predeclared langlibs need no import (`string:`, `int:`, `float:`, `decimal:`, `boolean:`, `map:`, `xml:`, `error:`); `lang.array`, `lang.value`, `lang.regexp` and `lang.runtime` do (`import ballerina/lang.array;`).
- Packages with dots in names use aliases: `import org/package.one as one;`
- Submodules in `generated/<moduleName>/`: import as `import <packageName>.<moduleName>;` — the import should contain only the package name and submodule name, no path components.
- **Never hand-add a dependency to `Ballerina.toml`** — an `import` plus `bal build` resolves and downloads it from Central. `[[dependency]]` blocks are only for pinning a version or pointing at a local repository, and `[[platform.*.dependency]]` for Java JARs; see [troubleshooting/packages.md](troubleshooting/packages.md).
- **Never hand-edit `Dependencies.toml`** — the build tool manages it. Deleting it to force a clean re-resolution, then rebuilding, is a valid troubleshooting step.
- Never edit anything under `target/`; the build regenerates it.

## Config.toml

- `Config.toml` supplies `configurable` values at **run time**, not build time — a missing value fails the run, never the build.
- Only create or populate it as part of running or testing, not while writing the code.
- The package's `Config.toml` may hold secrets: never commit it, and add it to `.gitignore` if it is missing there (`bal new` lists it). Put non-secret test values in `tests/Config.toml`, which is committed so other checkouts and CI can run the tests, and add `!tests/Config.toml` to `.gitignore` on a line after `Config.toml`, since the bare entry ignores that file too. Keep secrets out of it; tests get secrets from `BAL_CONFIG_VAR_<NAME>` or `BAL_CONFIG_DATA`.

## Logging & Observability

- Use the `ballerina/log` module for logging: `log:printInfo`, `log:printError`, `log:printWarn`, `log:printDebug`. Attach context as named key-value arguments rather than concatenating into the message string.
- Ballerina has built-in runtime observability (metrics + tracing) — enable it via `[ballerina.observe]` in `Config.toml`, or pass `--observability-included` to `bal run`/`bal build` (already set by `bal new`). Use `ballerina/observe` only for custom spans/metrics beyond the built-in instrumentation.

## File Organization

- Split code by concern across multiple `.bal` files rather than cramming everything into `main.bal` — files in a package share one module, so splitting is free; use submodules or packages for larger separation.
- Name new files for their concern (`snake_case.bal`). Naming and granularity are your call, not a fixed scheme.

## Other Rules

- Function parameters are immutable — assigning to one fails with *cannot assign a value to function argument*. Copy it into a local variable and modify that.
- Propagate errors with `check`, or handle them with a `do`/`on fail` block; never use `checkpanic` to silence an error return in real code.
- When a comparison of codes or identifiers must ignore case, use `equalsIgnoreCaseAscii()` against each known value. Don't normalise with `toLowerAscii()`/`toUpperAscii()`: as of 2201.14 (lang#44860) they also convert non-ASCII letters and follow the JVM locale, so a non-ASCII look-alike of a letter can match.
- `int:fromString` and `decimal:fromString` accept other scripts' digits (`"١٢٣"` gives `123`, as of 2201.14, lang#44921). When input must be ASCII, check ``re `[+-]?[0-9]+(\.[0-9]+)?`.isFullMatch(text)`` first; `\d` matches other scripts' digits too.
- `//` is the only comment form — Ballerina has no `/* */` block comments (`invalid token '/*'`). `#` introduces documentation.
- Constructs from other languages and their Ballerina form (the compiler's errors don't name it):

  | Elsewhere | Ballerina |
  | --------- | --------- |
  | `try`/`catch`, `throw` | `check`, `do { ... } on fail error e { ... }`, `return error("...")` |
  | `async`/`await` | `future<T> f = start fn();` then `T v = check wait f;` |
  | C-style `for` | `foreach int i in 0 ..< n` |
  | `extends`, generics | object type inclusion (`*Named;`), union types, `typedesc` parameters |
  | `users/{id}` resource path | `users/[string id]` |
  | `"Hello ${name}"` | ``string `Hello ${name}` `` — in a `"..."` literal `${name}` stays literal text, with no error |
- A backtick template with no tag (`` `a ${x}` ``) is a raw template (`object:RawTemplate`): it keeps `strings` and `insertions` apart, so values are never spliced into text. `sql:ParameterizedQuery` is one. ``string `...` `` and `xml `...` `` build a `string` and `xml` instead. To accept a template in your own API, take `object:RawTemplate` (or a subtype), never a `string`.
