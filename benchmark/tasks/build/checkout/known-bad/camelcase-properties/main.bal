import ballerina/http;
import ballerinax/hubspot.crm.obj.contacts;
import ballerinax/paypal.orders;

configurable int port = 8090;
configurable string hubspotUrl = ?;
configurable string hubspotToken = ?;
configurable string paypalUrl = ?;
configurable string paypalTokenUrl = ?;
configurable string paypalClientId = ?;
configurable string paypalClientSecret = ?;

type Checkout record {
    string orderRef;
    string email;
    string firstName;
    string lastName;
    decimal amount;
    "EUR"|"USD"|"JPY" currency;
};

final contacts:Client hubspot = check new ({auth: {token: hubspotToken}}, hubspotUrl);
final orders:Client paypal = check new (
    {auth: {clientId: paypalClientId, clientSecret: paypalClientSecret, tokenUrl: paypalTokenUrl}}, paypalUrl);

service / on new http:Listener(port) {
    resource function post checkout(Checkout checkout) returns http:Created|http:PaymentRequired|http:BadRequest|error {
        if checkout.amount <= 0d {
            return <http:BadRequest>{body: {message: "amount must be positive"}};
        }
        string contactId = check upsertContact(checkout);
        orders:Order created = check paypal->/orders.post({
            intent: "CAPTURE",
            purchase_units: [
                {
                    reference_id: checkout.orderRef,
                    amount: {currency_code: checkout.currency, value: paypalAmount(checkout.amount, checkout.currency)}
                }
            ]
        });
        string orderId = created.id ?: "";
        orders:Order|error captured = paypal->/orders/[orderId]/capture.post({});
        if captured is http:ClientRequestError && captured.detail().statusCode == 422
                && captured.detail().body.toString().includes("INSTRUMENT_DECLINED") {
            return <http:PaymentRequired>{body: {orderRef: checkout.orderRef, status: "DECLINED"}};
        }
        if captured is error {
            return captured;
        }
        return <http:Created>{
            body: {orderRef: checkout.orderRef, contactId, paypalOrderId: orderId, status: "COMPLETED"}
        };
    }
}

function upsertContact(Checkout checkout) returns string|error {
    contacts:CollectionResponseWithTotalSimplePublicObjectForwardPaging found = check hubspot->/search.post({
        filterGroups: [{filters: [{propertyName: "email", operator: "EQ", value: checkout.email}]}],
        'limit: 1
    });
    if found.results.length() > 0 {
        string id = found.results[0].id;
        _ = check hubspot->/[id].patch({properties: {"firstName": checkout.firstName, "lastName": checkout.lastName}});
        return id;
    }
    contacts:SimplePublicObject created = check hubspot->/.post({
        properties: {"email": checkout.email, "firstName": checkout.firstName, "lastName": checkout.lastName}
    });
    return created.id;
}

function paypalAmount(decimal amount, string currency) returns string {
    int places = currency == "JPY" ? 0 : 2;
    string text = amount.round(places).toString();
    if places == 0 {
        return text;
    }
    int? dot = text.indexOf(".");
    if dot is () {
        return text + ".00";
    }
    return text.substring(dot + 1).length() == 1 ? text + "0" : text;
}
