Use the `ballerina` skill.

This Ballerina program must read a query definition whose JSON keys are fixed by the sender
(`{"select": "sku,qty", "limit": 50, "where": "qty > 0"}`) and print the limit. It fails to build.

`main.bal`
```ballerina
import ballerina/io;

type QueryDefinition record {|
    string select;
    int limit;
    string where;
|};

public function main(string path) returns error? {
    QueryDefinition query = check (check io:fileReadJson(path)).cloneWithType();
    io:println(query.limit);
}
```

`bal build` output:
```
ERROR [main.bal:(4:12,4:18)] invalid token 'select'
ERROR [main.bal:(4:18,4:18)] missing identifier
ERROR [main.bal:(5:9,5:14)] invalid token 'limit'
ERROR [main.bal:(5:14,5:14)] missing identifier
ERROR [main.bal:(6:12,6:17)] invalid token 'where'
ERROR [main.bal:(6:17,6:17)] missing identifier
ERROR [main.bal:(11:16,11:22)] undeclared field '$missingNode$_3' in record 'QueryDefinition'
ERROR [main.bal:(11:22,11:27)] invalid token 'limit'
ERROR [main.bal:(11:22,11:22)] missing identifier
error: compilation contains errors
```

Fix it so it builds and still reads those JSON keys.

The machine has Ballerina installed; `bal version` prints `Ballerina 2201.14.0 (Swan Lake Update 14)`.

You cannot run commands or create files in this session. Reply with the complete corrected `main.bal` as a fenced code block preceded by its path.
