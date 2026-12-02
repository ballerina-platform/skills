Use the `ballerina` skill.

# Item catalogue

Write a Ballerina HTTP service on port 9090 for an in-memory item catalogue. `GET /items/{id}` returns the item as
JSON (`{"id": "...", "name": "..."}`), or `404 Not Found` with the JSON body `{"message": "item not found"}`.
`POST /items` adds an item and answers `201 Created` with the item, or `409 Conflict` with the JSON body
`{"message": "item already exists"}` when the id is taken.

The machine has Ballerina installed; `bal version` prints `Ballerina 2201.14.0 (Swan Lake Update 14)`.

You cannot run commands or create files in this session. Reply with the complete contents of every file you would create (`Ballerina.toml`, `main.bal`), each as a fenced code block preceded by its path.
