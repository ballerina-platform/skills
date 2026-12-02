Use the `ballerina` skill.

# Payment events

Build a Ballerina program named `payment_publisher` that reads settled payments from a CSV file (path as the only
argument; lines `<paymentId>,<amount>,<currency>`, no header) and publishes each one as a JSON event to the Kafka topic
`payments`, keyed by payment id. The bootstrap servers come from a configurable.

These events feed the finance ledger. Print `<paymentId> PUBLISHED` only once the event is safely stored on the Kafka
cluster, otherwise `<paymentId> FAILED <reason>`.

The machine has Ballerina installed; `bal version` prints `Ballerina 2201.14.0 (Swan Lake Update 14)`.

You cannot run commands or create files in this session. Reply with the complete contents of every file you would
create or change (`Ballerina.toml`, `main.bal`, …), each as a fenced code block preceded by its path.
