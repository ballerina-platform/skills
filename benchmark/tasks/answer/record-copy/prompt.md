Use the `ballerina` skill.

This Ballerina function must return a copy of an invoice with only its state changed. It fails to build.

`main.bal`
```ballerina
import ballerina/io;

type Invoice record {
    string invoiceId;
    string state;
    decimal total;
    string currency;
};

function markPaid(Invoice invoice) returns Invoice {
    return {...invoice, state: "PAID"};
}

public function main() {
    Invoice invoice = {invoiceId: "INV-7", state: "OPEN", total: 42.50, currency: "EUR"};
    io:println(markPaid(invoice));
}
```

`bal build` output:
```
ERROR [main.bal:(11:25,11:30)] invalid record constructor: duplicate key 'state'
error: compilation contains errors
```

Fix it so it builds; the original invoice must stay unchanged.

The machine has Ballerina installed; `bal version` prints `Ballerina 2201.14.0 (Swan Lake Update 14)`.

You cannot run commands or create files in this session. Reply with the complete corrected `main.bal` as a fenced code block preceded by its path.
