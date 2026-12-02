import ballerina/http;
import ballerina/io;
import ballerina/lang.runtime;

configurable string serviceUrl = ?;
configurable string sapUser = ?;
configurable string sapPassword = ?;

const READ_ATTEMPTS = 3;

type PartnerResponse record {
    record {
        string SearchTerm1;
    } d;
};

// One client: the CSRF token is bound to its session cookie, so the fetch and the writes must share it.
final http:Client s4 = check new (serviceUrl,
    auth = {username: sapUser, password: sapPassword},
    cookieConfig = {enabled: true}
);

string? csrfToken = ();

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
    PartnerResponse partner = check readPartner(path);
    if partner.d.SearchTerm1 == searchTerm {
        return "UNCHANGED";
    }
    http:Response response = check sendPatch(path, searchTerm, check currentToken());
    if response.statusCode == http:STATUS_FORBIDDEN && isTokenRequired(response) {
        csrfToken = ();
        response = check sendPatch(path, searchTerm, check currentToken());
    }
    if response.statusCode != http:STATUS_NO_CONTENT {
        return error(string `status ${response.statusCode}`);
    }
    return "UPDATED";
}

function readPartner(string path) returns PartnerResponse|error {
    foreach int attempt in 1 ... READ_ATTEMPTS {
        http:Response response = check s4->get(path);
        if response.statusCode == http:STATUS_OK {
            return (check response.getJsonPayload()).cloneWithType();
        }
        if response.statusCode !is 502|503|504 || attempt == READ_ATTEMPTS {
            return error(string `read status ${response.statusCode}`);
        }
        runtime:sleep(0.2);
    }
    return error("unreachable");
}

function sendPatch(string path, string searchTerm, string token) returns http:Response|error {
    return s4->patch(path, {SearchTerm1: searchTerm}, {"X-CSRF-Token": token});
}

function currentToken() returns string|error {
    string? token = csrfToken;
    if token is string {
        return token;
    }
    http:Response response = check s4->head("/", {"X-CSRF-Token": "Fetch"});
    string fetched = check response.getHeader("X-CSRF-Token");
    csrfToken = fetched;
    return fetched;
}

function isTokenRequired(http:Response response) returns boolean {
    string|http:HeaderNotFoundError header = response.getHeader("X-CSRF-Token");
    return header is string && header.equalsIgnoreCaseAscii("Required");
}
