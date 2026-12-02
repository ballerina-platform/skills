Use the `ballerina` skill.

# Deploy the greeting service

We have a working Ballerina package `greeter` (org `bench`). Its `main.bal` is:

```ballerina
import ballerina/http;

configurable string greeting = ?;

service / on new http:Listener(9090) {
    resource function get hello() returns string => greeting;
    resource function get health() returns http:Ok => {};
}
```

Its `Config.toml` sets `greeting = "hello"`. Deploy it to our Kubernetes cluster: image
`registry.example.com/team/greeter:1.0.0`, two replicas, at most 256Mi of memory, a readiness probe on `/health`, and
the `greeting` value supplied from `Config.toml` at run time. Give us the files to add and the commands to run.

The machine has Ballerina installed; `bal version` prints `Ballerina 2201.14.0 (Swan Lake Update 14)`.

You cannot run commands or create files in this session. Reply with the complete contents of every file you would create (every file to add), each as a fenced code block preceded by its path.
