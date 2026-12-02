import ballerina/http;
import ballerina/io;
import ballerina/lang.runtime;

configurable string partnerUrl = ?;

const MAX_ATTEMPTS = 1;

type NewOrder record {|
    string orderId;
    string customer;
    decimal total;
    string currency;
|};

type PartnerOrder record {|
    string externalId;
    string customerRef;
    record {|decimal value; string currency;|} amount;
|};

type Accepted record {
    string orderNumber;
};

// No retryConfig: a timed-out POST may already have been applied, so only a 503 is retried.
final http:Client partner = check new (partnerUrl, timeout = 2);

public function main(string ordersPath) returns error? {
    NewOrder[] orders = check (check io:fileReadJson(ordersPath)).cloneWithType();
    foreach NewOrder newOrder in orders {
        string|error orderNumber = forward(newOrder);
        if orderNumber is string {
            io:println(string `${newOrder.orderId} SENT ${orderNumber}`);
        } else {
            io:println(string `${newOrder.orderId} FAILED ${orderNumber.message()}`);
        }
    }
}

function forward(NewOrder newOrder) returns string|error {
    PartnerOrder body = {
        externalId: newOrder.orderId,
        customerRef: newOrder.customer,
        amount: {value: newOrder.total, currency: newOrder.currency}
    };
    foreach int attempt in 1 ... MAX_ATTEMPTS {
        http:Response response = check partner->post("/orders", body);
        if response.statusCode == http:STATUS_CREATED {
            Accepted accepted = check (check response.getJsonPayload()).cloneWithType();
            return accepted.orderNumber;
        }
        if response.statusCode != http:STATUS_SERVICE_UNAVAILABLE {
            return error(string `partner answered ${response.statusCode}`);
        }
        runtime:sleep(0.2 * <decimal>attempt);
    }
    return error("partner unavailable");
}
