import ballerina/http;
import ballerina/io;

configurable string partnerUrl = ?;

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

final http:Client partner = check new (partnerUrl, timeout = 2,
    retryConfig = {count: 3, interval: 0.2, backOffFactor: 2, statusCodes: [503]}
);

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
    // The key makes every resend of this order, including one after a timeout, a no-op on the partner side.
    http:Response response = check partner->post("/orders", body, {"Idempotency-Key": newOrder.orderId});
    if response.statusCode != http:STATUS_CREATED {
        return error(string `partner answered ${response.statusCode}`);
    }
    Accepted accepted = check (check response.getJsonPayload()).cloneWithType();
    return accepted.orderNumber;
}
