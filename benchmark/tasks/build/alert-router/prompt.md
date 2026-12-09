# Alert router

Build a Ballerina HTTP service named `alert_router` that takes monitoring alerts and notifies the on-call team
through PagerDuty, Twilio SMS and email, and records every alert in an audit service. Put the project in the current
directory. Use the Ballerina connectors for PagerDuty and Twilio, and the Ballerina email module.

## Incoming alerts

The service listens on the port from a configurable `port` (default `8090`) and accepts `POST /alerts` with a JSON
body like this:

```json
{"alertId": "ALR-1001", "severity": "critical", "service": "payments-api", "summary": "Error rate above 5%",
 "occurredAt": "2026-11-02T07:00:00Z"}
```

All five fields are required strings, and `severity` is `critical` or `warning`. Answer `400 Bad Request` to anything
else, without notifying anyone or writing to the audit service. Answer an accepted alert with `202 Accepted` and the
body `{"alertId": "<alertId>", "status": "accepted"}`.

## Critical alerts

1. Open a PagerDuty incident through the PagerDuty REST API (base URL from a configurable `pagerDutyUrl`, which is
   `https://api.pagerduty.com` in production). The API token comes from `pagerDutyToken`; requests also name the
   requesting user by the email in `pagerDutyFrom`. The incident title is `[<service>] <summary>`, on the PagerDuty
   service whose id is in `pagerDutyServiceId`.
2. Send an SMS through Twilio (base URL from `twilioUrl`, `https://api.twilio.com` in production). The account SID is
   in `twilioAccountSid`. We authenticate with a Twilio API key, not the account's auth token: the key SID is in
   `twilioApiKey` and its secret in `twilioApiSecret`. Send from `twilioFrom` to `onCallPhone`, with the text
   `CRITICAL <service>: <summary> (<alertId>)`.

## Warning alerts

Send an email through the company SMTP relay: host `smtpHost`, port `smtpPort`, user `smtpUser`, password
`smtpPassword`. The relay is on the internal network and does not use TLS. Send from `alertsFrom` to `onCallEmail`,
with both `opsEmail` and `managerEmail` in CC. The subject is `[WARNING] <service>: <summary>`, and the body is HTML
that shows the alert id, the service, the summary and the time.

## Audit

Record every accepted alert, critical or warning, with `POST {auditUrl}/audit` and the JSON body
`{"alertId": "<alertId>", "severity": "<severity>"}`. The audit service sometimes answers `503 Service Unavailable`;
try again then, up to 3 attempts in total for an alert. If the audit still fails, log it and still answer `202`: the
notifications went out.

All the names above are configurables (strings, except `port` and `smtpPort`, which are integers).
