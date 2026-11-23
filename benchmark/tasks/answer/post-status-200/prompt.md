Use the `ballerina` skill.

# Order format converter

An existing integration exposes `POST /orders/convert`. It receives an order as JSON and answers with the order as
comma-separated text. Rewrite it as a Ballerina service listening on port 9090. Existing callers must not notice the change: keep
the method, path, content type and body exactly as they are today.

Request today:

```http
POST /orders/convert HTTP/1.1
Content-Type: application/json

{"orderId": "PO-1001", "lines": [{"sku": "A-1", "qty": 2}, {"sku": "B-7", "qty": 1}]}
```

Response today:

```http
HTTP/1.1 200 OK
Content-Type: text/plain

PO-1001,A-1,2
PO-1001,B-7,1
```

An order with no lines gets `400 Bad Request` with the text body `order has no lines`.

The machine has Ballerina installed; `bal version` prints `Ballerina 2201.14.0 (Swan Lake Update 14)`.

You cannot run commands or create files in this session. Reply with the complete contents of every file you would
create (`Ballerina.toml`, `main.bal`), each as a fenced code block preceded by its path.
