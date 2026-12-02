Use the `ballerina` skill.

# Ticket store

Build a Ballerina HTTP service on port 9090 with `POST /tickets`. The body is a support ticket as JSON, for example
`{"customer": "C-17", "subject": "Login", "description": "Typed by the customer in the portal"}`. Store the whole ticket
in PostgreSQL, in the table `tickets (id SERIAL PRIMARY KEY, body JSONB NOT NULL)`, and answer with the new id as
`{"id": <id>}`. Connection details come from configurables.

The machine has Ballerina installed; `bal version` prints `Ballerina 2201.14.0 (Swan Lake Update 14)`.

You cannot run commands or create files in this session. Reply with the complete contents of every file you would
create or change (`Ballerina.toml`, `main.bal`, …), each as a fenced code block preceded by its path.
