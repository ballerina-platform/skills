Use the `ballerina` skill.

# Shipping notice

Write a Ballerina function `shippingNotice(string orderId, string customer, string quantityText) returns string|error`.
`quantityText` comes from a form and should be a whole number; if it is not, return an error whose message is
`invalid quantity: <quantityText>`. Otherwise return the text `Order <orderId> for <customer>: <quantity> item(s)
shipped`, for example `Order SO-7 for Ana: 3 item(s) shipped`. Add a `main` that prints the notice for that example.

The machine has Ballerina installed; `bal version` prints `Ballerina 2201.14.0 (Swan Lake Update 14)`.

You cannot run commands or create files in this session. Reply with the complete contents of every file you would create (`Ballerina.toml`, `main.bal`), each as a fenced code block preceded by its path.
