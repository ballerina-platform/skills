Use the `ballerina` skill.

# Tests for a discount rule

This function is in `main.bal` of a Ballerina package:

```ballerina
public function discount(decimal total) returns decimal {
    if total >= 100d {
        return total * 0.1d;
    }
    return 0d;
}
```

Please write tests for it: one for a total below 100, one for exactly 100, and one for a total above 100.

The machine has Ballerina installed; `bal version` prints `Ballerina 2201.14.0 (Swan Lake Update 14)`.

You cannot run commands or create files in this session. Reply with the complete contents of every file you would create (the test files), each as a fenced code block preceded by its path.
