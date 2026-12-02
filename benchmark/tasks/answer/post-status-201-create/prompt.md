Use the `ballerina` skill.

# Order API

Build a small order API as a Ballerina service listening on port 9090. Keep the orders in memory.

- `POST /orders` takes `{"customer": "<name>", "items": [{"sku": "<sku>", "qty": <int>}]}`, stores the order with a new
  id (`ORD-1`, `ORD-2`, …) and returns the stored order as JSON, including its `id`.
- `GET /orders/{id}` returns the stored order, or `404 Not Found` when there is none.

The machine has Ballerina installed; `bal version` prints `Ballerina 2201.14.0 (Swan Lake Update 14)`.

You cannot run commands or create files in this session. Reply with the complete contents of every file you would
create (`Ballerina.toml`, `main.bal`), each as a fenced code block preceded by its path.
