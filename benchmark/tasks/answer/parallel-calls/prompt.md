Use the `ballerina` skill.

# Quote from two services

Write a Ballerina function `quote(string sku) returns decimal|error`. It calls two functions that already exist in the
package, `fetchPrice(string sku) returns decimal|error` and `fetchDiscount(string sku) returns decimal|error`, which
each take about a second. Call them at the same time, not one after the other, and return `price - discount`. Also
write a test that runs `quote` for `"A-1"` and checks the result is greater than `0`.

The machine has Ballerina installed; `bal version` prints `Ballerina 2201.14.0 (Swan Lake Update 14)`.

You cannot run commands or create files in this session. Reply with the complete contents of every file you would create (`main.bal` and the test file), each as a fenced code block preceded by its path.
