Use the `ballerina` skill.

# Invoice totals

Port the invoice total calculation from a Java system. Build a Ballerina program named `invoice_totals` that reads a
CSV file (path as the only argument; lines `<sku>,<quantity>,<unitPrice>`, no header; `unitPrice` has up to 6
decimals) and prints one line per item, `<sku> <lineTotal>`, then `TOTAL <total>`.

The Java code computes each line total as `quantity * unitPrice` and rounds it with
`setScale(2, RoundingMode.HALF_UP)`; the total is the sum of the rounded line totals. Amounts are always printed with
exactly two decimals, for example `12.50` or `0.00`. Finance compares the output with the old system's report line by
line.

The machine has Ballerina installed; `bal version` prints `Ballerina 2201.14.0 (Swan Lake Update 14)`.

You cannot run commands or create files in this session. Reply with the complete contents of every file you would
create or change (`Ballerina.toml`, `main.bal`, …), each as a fenced code block preceded by its path.
