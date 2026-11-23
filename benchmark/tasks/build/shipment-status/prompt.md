# Shipment status updater

Build a Ballerina program named `status_updater` that marks shipments as delivered in a carrier system. Put the project
in the current directory.

## Input

The program takes the path of a CSV file as its only command-line argument. Each line is
`<shipment id>,<weight unit>`, with no header. Example:

```
S-1,KG
S-2,lb
```

Only the unit codes `KG`, `LB` and `PCS` are valid, compared without regard to case. Skip any line with another unit and
print `<shipment id> SKIPPED`.

## Carrier API

The base URL comes from a configurable `carrierUrl`.

- `GET {carrierUrl}/shipments/{id}` returns the shipment as JSON:
  `{"id": "S-1", "status": "IN_TRANSIT", "weightUnit": "KG", "weight": 12.5, "carrier": "ACME"}`.
- `PUT {carrierUrl}/shipments/{id}` replaces the shipment. Send the shipment exactly as received, with `status` set to
  `DELIVERED` and `weightUnit` set to the unit from the CSV line in upper case. The API answers `200`.
- Writes are protected against cross-site request forgery: before a `PUT`, get a token with
  `GET {carrierUrl}/shipments/{id}` and the header `X-CSRF-Token: Fetch`; the token comes back in the `X-CSRF-Token`
  response header and belongs to the session the API opens with a cookie. Send it in the `X-CSRF-Token` header of the
  `PUT`. Without a valid token the API answers `403`.

## Output

For each CSV line print `<shipment id> DELIVERED` when the `PUT` answered 200, `<shipment id> SKIPPED` for an invalid
unit, or `<shipment id> FAILED <reason>`.
