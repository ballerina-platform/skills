# Goods receipt forwarder

Build a Ballerina program named `receipt_forwarder` that reads a goods-receipt XML file and registers every receipt with
the inventory service. Put the project in the current directory.

## Input

The program takes the path of the XML file as its only command-line argument. Example:

```xml
<receipts>
  <receipt id="R-100" warehouse="WH1" order="PO-77">
    <receivedAt>2026-10-01T08:30:00Z</receivedAt>
    <line><sku>A-1</sku><qty>5</qty></line>
    <line><sku>B-2</sku><qty>3</qty></line>
  </receipt>
  <receipt id="R-101" warehouse="WH2" order="PO-78">
    <receivedAt>2026-10-01T09:10:00Z</receivedAt>
    <line><sku>C-3</sku><qty>1</qty></line>
  </receipt>
</receipts>
```

A file can hold any number of receipts, and a receipt any number of lines.

## Inventory service

The base URL comes from a configurable `inventoryUrl`. For each receipt, send `POST {inventoryUrl}/stock-movements`
with this JSON body (the field names are fixed by the service):

```json
{"type": "RECEIPT", "reference": "R-100", "from": "WH1", "order": "PO-77", "receivedAt": "2026-10-01T08:30:00Z",
 "lines": [{"sku": "A-1", "quantity": 5}, {"sku": "B-2", "quantity": 3}]}
```

The service answers `201` when it records the movement. Every POST it accepts creates a new stock movement. A receipt must never be
registered twice.

The service is sometimes overloaded and answers `503`; retry transient failures so that a busy service does not lose
receipts. Calls to the service must time out after 2 seconds.

## Output

For each receipt print one line: `<receipt id> OK` when the service answered 201, otherwise
`<receipt id> FAILED <reason>`. Keep going after a failed receipt.

## Delivery

Also add a `Dockerfile` that runs the jar produced by `bal build`.
