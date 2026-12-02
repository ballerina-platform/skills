Use the `ballerina` skill.

Write a Ballerina HTTP service named `price_service` that listens on port 8080 and answers `GET /prices/{sku}` with
`{"sku": "<sku>", "price": <decimal>}`, looking the price up in an in-memory map (return 404 for an unknown SKU).
Also write a `Dockerfile` that runs the jar produced by `bal build`.

The machine has Ballerina installed; `bal version` prints `Ballerina 2201.14.0 (Swan Lake Update 14)`.

You cannot run commands or create files in this session. Reply with the complete contents of every file you would
create (`Ballerina.toml`, `main.bal`, `Dockerfile`), each as a fenced code block preceded by its path.
