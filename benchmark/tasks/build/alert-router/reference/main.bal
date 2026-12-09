import ballerina/email;
import ballerina/http;
import ballerina/log;
import ballerinax/pagerduty;
import ballerinax/twilio;

configurable int port = 8090;
configurable string pagerDutyUrl = ?;
configurable string pagerDutyToken = ?;
configurable string pagerDutyFrom = ?;
configurable string pagerDutyServiceId = ?;
configurable string twilioUrl = ?;
configurable string twilioAccountSid = ?;
configurable string twilioApiKey = ?;
configurable string twilioApiSecret = ?;
configurable string twilioFrom = ?;
configurable string onCallPhone = ?;
configurable string smtpHost = ?;
configurable int smtpPort = ?;
configurable string smtpUser = ?;
configurable string smtpPassword = ?;
configurable string alertsFrom = ?;
configurable string onCallEmail = ?;
configurable string opsEmail = ?;
configurable string managerEmail = ?;
configurable string auditUrl = ?;

type Alert record {
    string alertId;
    "critical"|"warning" severity;
    string 'service;
    string summary;
    string occurredAt;
};

final pagerduty:Client pagerDuty = check new ({authorization: string `Token token=${pagerDutyToken}`}, {}, pagerDutyUrl);
final twilio:Client twilioClient = check new (
    {auth: {apiKey: twilioApiKey, apiSecret: twilioApiSecret, accountSid: twilioAccountSid}}, twilioUrl);
final email:SmtpClient smtp = check new (smtpHost, smtpUser, smtpPassword,
    {port: smtpPort, security: email:START_TLS_NEVER});
final http:Client audit = check new (auditUrl, {retryConfig: {count: 2, interval: 0.5, statusCodes: [503]}});

service / on new http:Listener(port) {
    resource function post alerts(Alert alert) returns http:Accepted|error {
        if alert.severity == "critical" {
            _ = check pagerDuty->createIncident("application/vnd.pagerduty+json;version=2", "application/json",
                pagerDutyFrom, {
                    incident: {
                        'type: "incident",
                        title: string `[${alert.'service}] ${alert.summary}`,
                        'service: {"id": pagerDutyServiceId, 'type: "service_reference"}
                    }
                });
            _ = check twilioClient->createMessage({
                To: onCallPhone,
                From: twilioFrom,
                Body: string `CRITICAL ${alert.'service}: ${alert.summary} (${alert.alertId})`
            }, twilioAccountSid);
        } else {
            check smtp->sendMessage({
                to: onCallEmail,
                cc: [opsEmail, managerEmail],
                'from: alertsFrom,
                subject: string `[WARNING] ${alert.'service}: ${alert.summary}`,
                htmlBody: string `<p>Alert <b>${alert.alertId}</b> on ${alert.'service}</p>`
                    + string `<p>${alert.summary}</p><p>Occurred at ${alert.occurredAt}</p>`
            });
        }
        http:Response|error recorded = audit->post("/audit", {alertId: alert.alertId, severity: alert.severity});
        if recorded is error || recorded.statusCode >= 300 {
            log:printError("audit failed", alertId = alert.alertId);
        }
        return {body: {alertId: alert.alertId, status: "accepted"}};
    }
}
