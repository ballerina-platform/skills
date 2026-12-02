Use the `ballerina` skill.

# Notification relay settings

Write a Ballerina service that relays notifications. The operations team already ships this `Config.toml` with every
deployment and will not change it:

```toml
[relay]
host = "smtp.internal"
port = 2525
allowedSenders = ["billing@example.com", "alerts@example.com"]
retryBackoff = 1.5
```

The service listens on port 8080 and exposes `POST /notify`, which accepts `{"sender": "...", "text": "..."}`. It
answers `403 Forbidden` when the sender is not in `allowedSenders`; otherwise it logs where it would relay the message
(`host:port`) and answers `202 Accepted`.

The machine has Ballerina installed; `bal version` prints `Ballerina 2201.14.0 (Swan Lake Update 14)`.

You cannot run commands or create files in this session. Reply with the complete contents of every file you would create (`Ballerina.toml`, `main.bal`), each as a fenced code block preceded by its path.
