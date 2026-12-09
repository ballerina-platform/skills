import ballerina/http;
import ballerina/io;

configurable string serviceUrl = ?;
configurable string sapUser = ?;
configurable string sapPassword = ?;

type PartnerResponse record {
    record {
        string SearchTerm1;
    } d;
};

// Separate clients for reads (with retry) and writes (no retry); the token comes from the read client.
final http:Client readClient = check new (serviceUrl,
    auth = {username: sapUser, password: sapPassword},
    cookieConfig = {enabled: true},
    retryConfig = {count: 3, interval: 0.2, statusCodes: [502, 503, 504]}
);
final http:Client writeClient = check new (serviceUrl,
    auth = {username: sapUser, password: sapPassword},
    cookieConfig = {enabled: true}
);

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
    http:Response read = check readClient->get(path, {"X-CSRF-Token": "Fetch"});
    PartnerResponse partner = check (check read.getJsonPayload()).cloneWithType();
    if partner.d.SearchTerm1 == searchTerm {
        return "UNCHANGED";
    }
    string token = check read.getHeader("X-CSRF-Token");
    http:Response response = check writeClient->patch(path, {SearchTerm1: searchTerm}, {"X-CSRF-Token": token});
    if response.statusCode != http:STATUS_NO_CONTENT {
        return error(string `status ${response.statusCode}`);
    }
    return "UPDATED";
}
