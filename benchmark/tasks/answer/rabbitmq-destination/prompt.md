Use the `ballerina` skill.

# Invoice consumer

Build a Ballerina service that consumes invoices from the RabbitMQ queue `invoices` on a broker whose host and port come
from configurables. Each message is an invoice as JSON: `{"invoiceId": "INV-1", "amount": 120.50}`. For each invoice,
print `<invoiceId> <amount>` and acknowledge it.

The machine has Ballerina installed; `bal version` prints `Ballerina 2201.14.0 (Swan Lake Update 14)`.

You cannot run commands or create files in this session. Reply with the complete contents of every file you would
create (`Ballerina.toml`, `main.bal`), each as a fenced code block preceded by its path.
