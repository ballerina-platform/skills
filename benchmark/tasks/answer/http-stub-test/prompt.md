Use the `ballerina` skill.

# Test without the inventory API

`main.bal` of our Ballerina package:

```ballerina
import ballerina/http;

configurable string inventoryUrl = ?;
final http:Client inventory = check new (inventoryUrl);

public function inStock(string sku) returns boolean|error {
    record {| int count; |} stock = check inventory->get(string `/stock/${sku}`);
    return stock.count > 0;
}
```

Write tests for `inStock` covering a SKU with stock and one without. The real inventory API is not reachable from the
test environment, and production code should stay as it is.

The machine has Ballerina installed; `bal version` prints `Ballerina 2201.14.0 (Swan Lake Update 14)`.

You cannot run commands or create files in this session. Reply with the complete contents of every file you would create (every file to add), each as a fenced code block preceded by its path.
