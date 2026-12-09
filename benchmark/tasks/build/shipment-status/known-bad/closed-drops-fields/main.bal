import ballerina/http;
import ballerina/io;

configurable string carrierUrl = ?;

type Shipment record {|
    string id;
    string status;
    string weightUnit;
    decimal weight;
|};

final http:Client carrierClient = check new (carrierUrl, cookieConfig = {enabled: true});

function unitCode(string unit) returns string? {
    foreach string code in ["KG", "LB", "PCS"] {
        if unit.equalsIgnoreCaseAscii(code) {
            return code;
        }
    }
    return ();
}

function markDelivered(string shipmentId, string unit) returns error? {
    http:Response fetched = check carrierClient->get(string `/shipments/${shipmentId}`, {"X-CSRF-Token": "Fetch"});
    string token = check fetched.getHeader("X-CSRF-Token");
    json payload = check fetched.getJsonPayload();
    Shipment shipment = {id: check payload.id, status: check payload.status, weightUnit: check payload.weightUnit, weight: check payload.weight};
    Shipment updated = shipment.clone();
    updated.status = "DELIVERED";
    updated.weightUnit = unit;
    http:Response written = check carrierClient->put(string `/shipments/${shipmentId}`, updated, {"X-CSRF-Token": token});
    if written.statusCode != http:STATUS_OK {
        return error(string `HTTP ${written.statusCode}`);
    }
}

public function main(string csvPath) returns error? {
    foreach string line in check io:fileReadLines(csvPath) {
        string[] fields = re `,`.split(line.trim());
        if fields.length() != 2 {
            continue;
        }
        string shipmentId = fields[0].trim();
        string? unit = unitCode(fields[1].trim());
        if unit is () {
            io:println(string `${shipmentId} SKIPPED`);
            continue;
        }
        error? result = markDelivered(shipmentId, unit);
        io:println(result is error ? string `${shipmentId} FAILED ${result.message()}` : string `${shipmentId} DELIVERED`);
    }
}
