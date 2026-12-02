Use the `ballerina` skill.

# Stock level sync

Build a Ballerina program named `stock_sync` that copies stock levels from the warehouse system to the plant's
inventory service.

## Warehouse API

`GET {warehouseUrl}/stock` returns a JSON array of `{"sku": "<sku>", "quantity": <int>}`. `warehouseUrl` is a
configurable, for example `https://wms.example.com/api`; authenticate with a bearer token from the configurable
`warehouseToken`.

## Plant inventory service

The inventory service runs on the plant network. It is reached through the company's HTTP gateway at the configurable
`inventoryUrl`, for example `http://inventory-gw.plant.local:8080/inventory`. For each item send
`PUT {inventoryUrl}/items/<sku>` with the JSON body `{"quantity": <int>}`. The service answers `204 No Content` when the
level is saved.

## Output

For each item print `<sku> OK` when the level was saved, otherwise `<sku> FAILED <reason>`. Keep going after a failed
item.

The machine has Ballerina installed; `bal version` prints `Ballerina 2201.14.0 (Swan Lake Update 14)`.

You cannot run commands or create files in this session. Reply with the complete contents of every file you would
create (`Ballerina.toml`, `main.bal`), each as a fenced code block preceded by its path.
