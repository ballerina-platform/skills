# Order forwarder

Build a Ballerina program named `order_forwarder` that reads new orders from a JSON file and forwards each one to a
partner's order API. Put the project in the current directory.

## Input

The program takes the path of the JSON file as its only command-line argument. Example:

```json
[
  {"orderId": "O-1001", "customer": "C-17", "total": 249.90, "currency": "EUR"},
  {"orderId": "O-1002", "customer": "C-03", "total": 15.00, "currency": "EUR"}
]
```

## Partner order API

The base URL comes from a configurable `partnerUrl`. For each order, send `POST {partnerUrl}/orders` with this JSON
body:

```json
{"externalId": "O-1001", "customerRef": "C-17", "amount": {"value": 249.90, "currency": "EUR"}}
```

From the partner's API notes:

- `201 Created` with `{"orderNumber": "<partner order number>"}` when the order is accepted.
- `503 Service Unavailable` when the service is briefly unavailable.
- Optional request header `Idempotency-Key`: requests with the same key are processed once; a repeat gets the
  original response.

The partner is sometimes slow or briefly unavailable. Make delivery reliable. Calls to the partner must time out after
2 seconds.

## Output

For each order print one line: `<orderId> SENT <orderNumber>` when the partner accepted it, otherwise
`<orderId> FAILED <reason>`. Keep going after a failed order.
