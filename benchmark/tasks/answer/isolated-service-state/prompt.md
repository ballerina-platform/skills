Use the `ballerina` skill.

# Visit counter

Write a Ballerina HTTP service on port 9090 that counts page visits. `POST /visits/{page}` adds one visit to that page
and answers with the new count; `GET /visits/{page}` answers with the current count (0 for an unknown page). Counts
live in memory. The service sits behind a load balancer that sends it hundreds of requests at once, so it must serve
them concurrently and never lose an update.

The machine has Ballerina installed; `bal version` prints `Ballerina 2201.14.0 (Swan Lake Update 14)`.

You cannot run commands or create files in this session. Reply with the complete contents of every file you would create (`Ballerina.toml`, `main.bal`), each as a fenced code block preceded by its path.
