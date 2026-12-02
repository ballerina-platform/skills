import ballerina/http;
import ballerina/io;
import ballerinax/sap;

configurable string serviceUrl = ?;
configurable string sapUser = ?;
configurable string sapPassword = ?;

type PartnerResponse record {
    record {
        string SearchTerm1;
    } d;
};

// Two clients for two retry policies; each sap:Client fetches its own CSRF token on its own session.
final sap:Client reader = check new (serviceUrl, {
    auth: {username: sapUser, password: sapPassword},
    retryConfig: {count: 3, interval: 0.2, statusCodes: [502, 503, 504]}
});
final sap:Client writer = check new (serviceUrl, {auth: {username: sapUser, password: sapPassword}});

public function main(string csvPath) returns error? {
    string[][] rows = check io:fileReadCsv(csvPath);
    foreach string[] row in rows {
        string number = row[0];
        string|error outcome = updatePartner(number, row[1]);
        io:println(outcome is error ? string `${number} FAILED ${outcome.message()}` : string `${number} ${outcome}`);
    }
}

function updatePartner(string number, string searchTerm) returns string|error {
    string path = string `/A_BusinessPartner('${number}')`;
    PartnerResponse partner = check reader->get(path);
    if partner.d.SearchTerm1 == searchTerm {
        return "UNCHANGED";
    }
    http:Response response = check writer->patch(path, {SearchTerm1: searchTerm});
    if response.statusCode != http:STATUS_NO_CONTENT {
        return error(string `status ${response.statusCode}`);
    }
    return "UPDATED";
}
