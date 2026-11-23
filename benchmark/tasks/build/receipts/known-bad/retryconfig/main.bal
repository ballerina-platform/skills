import ballerina/http;
import ballerina/io;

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

final http:Client inventoryClient = check new (inventoryUrl, timeout = 2,
    retryConfig = {count: 2, interval: 0.5, backOffFactor: 2.0, statusCodes: [503]});

function toMovement(xml:Element receipt) returns StockMovement|error {
    map<string> attributes = receipt.getAttributes();
    StockLine[] lines = [];
    foreach xml:Element line in (receipt/<line>).elements() {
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
    http:Response|http:ClientError response = inventoryClient->post("/stock-movements", movement);
    if response is http:ClientError {
        return response.message();
    }
    return response.statusCode == http:STATUS_CREATED ? () : string `HTTP ${response.statusCode}`;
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
