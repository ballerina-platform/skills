# Checkout

Build a Ballerina HTTP service named `checkout` that takes a web shop's checkout, keeps the customer in HubSpot and
takes the payment through PayPal. Put the project in the current directory. Use the Ballerina connectors for HubSpot
CRM contacts and PayPal orders.

## Incoming checkouts

The service listens on the port from a configurable `port` (default `8090`) and accepts `POST /checkout` with a JSON
body like this:

```json
{"orderRef": "CO-1001", "email": "ana.silva@example.com", "firstName": "Ana", "lastName": "Silva",
 "amount": 49.9, "currency": "EUR"}
```

`orderRef`, `email`, `firstName` and `lastName` are required strings, `amount` is a required positive number, and
`currency` is `EUR`, `USD` or `JPY`. Answer `400 Bad Request` to anything else, without calling HubSpot or PayPal.

## HubSpot

The HubSpot CRM contacts API base URL is in the configurable `hubspotUrl`
(`https://api.hubapi.com/crm/v3/objects/contacts` in production), and the private app access token, sent as a bearer
token, is in `hubspotToken`.

Search for a contact whose email equals the checkout's email. If one exists, update its first and last name from the
checkout; otherwise create a contact with the email, first name and last name. Never create a second contact for the
same email.

## PayPal

The PayPal Orders API base URL is in `paypalUrl` (`https://api-m.paypal.com/v2/checkout` in production) and the OAuth2
token URL is in `paypalTokenUrl` (`https://api-m.paypal.com/v1/oauth2/token`). The app's client id and secret are in
`paypalClientId` and `paypalClientSecret`.

Create an order with intent `CAPTURE` and one purchase unit whose `reference_id` is the `orderRef` and whose amount is
the checkout's amount and currency. PayPal wants the amount as a string with the currency's decimal places: two for EUR
and USD (`49.90`, `100.00`), none for JPY (`1500`). Then capture the order.

## Response

When the capture completes, answer `201 Created` with
`{"orderRef": "<orderRef>", "contactId": "<HubSpot contact id>", "paypalOrderId": "<PayPal order id>", "status": "COMPLETED"}`.
When PayPal declines the capture (it answers `422` with the issue `INSTRUMENT_DECLINED`), answer `402 Payment Required`
with `{"orderRef": "<orderRef>", "status": "DECLINED"}`. The contact is kept either way.

All the names above are configurables (strings, except `port`, which is an integer).
