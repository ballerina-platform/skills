import ballerina/http;
import ballerina/io;
import ballerina/lang.runtime;

configurable string inventoryUrl = ?;

type StockLine record {|
    string sku;
    int quantity;
|};

type StockMovement record {|
    string 'type;
    string reference;
    string 'from;
    string 'order;
    string receivedAt;
    StockLine[] lines;
|};

const int MAX_ATTEMPTS = 3;

final http:Client inventoryClient = check new (inventoryUrl, timeout = 2);

function toMovement(xml:Element receipt) returns StockMovement|error {
    map<string> attributes = receipt.getAttributes();
    StockLine[] lines = [];
    xml lastLine = (receipt/<line>).elements();
    if lastLine.length() > 0 {
        xml line = lastLine[lastLine.length() - 1];
        lines.push({sku: (line/<sku>).data(), quantity: check int:fromString((line/<qty>).data())});
    }
    return {
        'type: "RECEIPT",
        reference: attributes["id"] ?: "",
        'from: attributes["warehouse"] ?: "",
        'order: attributes["order"] ?: "",
        receivedAt: (receipt/<receivedAt>).data(),
        lines
    };
}

function register(StockMovement movement) returns string? {
    decimal backOff = 0.5;
    foreach int attempt in 1 ... MAX_ATTEMPTS {
        http:Response|http:ClientError response = inventoryClient->post("/stock-movements", movement);
        if response is http:ClientError {
            return string `request outcome unknown: ${response.message()}`;
        }
        if response.statusCode == http:STATUS_CREATED {
            return ();
        }
        if response.statusCode != http:STATUS_SERVICE_UNAVAILABLE || attempt == MAX_ATTEMPTS {
            return string `HTTP ${response.statusCode}`;
        }
        runtime:sleep(backOff);
        backOff *= 2;
    }
    return "retries exhausted";
}

public function main(string xmlPath) returns error? {
    xml document = check io:fileReadXml(xmlPath);
    foreach xml:Element receipt in (document/<receipt>).elements() {
        StockMovement|error movement = toMovement(receipt);
        if movement is error {
            io:println(string `${receipt.getAttributes()["id"] ?: "?"} FAILED ${movement.message()}`);
            continue;
        }
        string? failure = register(movement);
        io:println(failure is () ? string `${movement.reference} OK` : string `${movement.reference} FAILED ${failure}`);
    }
}
