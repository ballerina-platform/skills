Use the `ballerina` skill.

# Order consumer

Build a Ballerina service that consumes orders from the Solace PubSub+ queue `orders`. The broker URL, VPN, user name
and password come from configurables.

Each message payload is an order as JSON: `{"orderId": "O-1", "sku": "A-1", "qty": 2}`. For each order, call
`POST {warehouseUrl}/reservations` with the same JSON (`warehouseUrl` is a configurable). The warehouse API is
sometimes down. When the call fails, the order must not be lost: it has to be processed again later.

The machine has Ballerina installed; `bal version` prints `Ballerina 2201.14.0 (Swan Lake Update 14)`.

You cannot run commands or create files in this session. Reply with the complete contents of every file you would
create or change (`Ballerina.toml`, `main.bal`, …), each as a fenced code block preceded by its path.
