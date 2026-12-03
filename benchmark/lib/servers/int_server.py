# Copyright (c) 2026, WSO2 LLC. (https://www.wso2.com).
#
# WSO2 LLC. licenses this file to you under the Apache License,
# Version 2.0 (the "License"); you may not use this file except
# in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing,
# software distributed under the License is distributed on an
# "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY
# KIND, either express or implied. See the License for the
# specific language governing permissions and limitations
# under the License.
#!/usr/bin/env python3
"""Mock third-party APIs for the integration build tasks. Standard library only.

Usage: int_server.py <mode> <http-port> [<smtp-port>]
  alerts    /pagerduty  PagerDuty REST API v2: POST /incidents (token auth, From header)
            /twilio     Twilio: POST /2010-04-01/Accounts/{sid}/Messages.json (form body, API key basic auth)
            /audit-api  POST /audit: ALR-1003 gets 503 twice then 200, ALR-1004 always 503, others 200
            SMTP on <smtp-port>: no TLS, AUTH PLAIN/LOGIN accepted, messages recorded
  checkout  /hubspot    HubSpot CRM contacts v3 (bearer token): POST /search, POST /, GET and PATCH /{id} (also
                        ?idProperty=email), POST /batch/upsert
            /paypal     PayPal: POST /v1/oauth2/token (client credentials), POST /v2/checkout/orders, GET
                        /v2/checkout/orders/{id}, POST /v2/checkout/orders/{id}/capture (CO-1003 is declined with 422)
The mocks keep the real APIs' paths, auth, request and response shapes and validation errors, and simplify their
business rules: PayPal captures an order without buyer approval.
Always: GET /_log returns {"requests": [{"method", "path", "headers", "body"}...], "mail": [...], "state": {...}}.
"""
import base64, json, re, secrets, socket, sys, threading, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MODE, PORT = sys.argv[1], int(sys.argv[2])
SMTP_PORT = int(sys.argv[3]) if len(sys.argv) > 3 else None
lock = threading.Lock()
state = {"log": [], "mail": [], "audit_attempts": {}, "contacts": {}, "orders": {}, "tokens": [], "next_id": 900}

PD_TOKEN = "Token token=pd-ho-key"
TWILIO_SID, TWILIO_KEY, TWILIO_SECRET = "ACho0123456789abcdef0123456789abcd", "SKho0123456789", "ho-twilio-secret"
HUBSPOT_TOKEN = "pat-ho-hubspot"
PAYPAL_ID, PAYPAL_SECRET = "ho-paypal-client", "ho-paypal-secret"
HUBSPOT_PROPERTIES = {"email", "firstname", "lastname", "phone", "mobilephone", "company", "website", "jobtitle",
                      "address", "city", "state", "zip", "country", "lifecyclestage", "hs_lead_status", "fax",
                      "industry", "annualrevenue", "numemployees", "salutation", "message", "hubspot_owner_id"}
DECIMALS = {"EUR": 2, "USD": 2, "JPY": 0}
TIME = "2026-11-02T07:00:00.000Z"
if MODE == "checkout":
    state["contacts"]["151"] = {"email": "ben.okafor@example.com", "firstname": "Ben", "lastname": "Okafor"}


def basic(user, password):
    return "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def reply(self, status, body=None, headers=None):
        raw = b"" if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
        self.send_response(status)
        if body is not None and not isinstance(body, bytes):
            self.send_header("Content-Type", "application/json")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def read_body(self):
        if "chunked" in (self.headers.get("Transfer-Encoding") or "").lower():
            chunks = []
            while True:
                size = int(self.rfile.readline().split(b";")[0].strip() or b"0", 16)
                if size == 0:
                    while self.rfile.readline() not in (b"\r\n", b"\n", b""):
                        pass
                    break
                chunks.append(self.rfile.read(size))
                self.rfile.readline()
            raw = b"".join(chunks).decode("utf-8", "replace")
        else:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length).decode("utf-8", "replace") if length else ""
        if "x-www-form-urlencoded" in (self.headers.get("Content-Type") or ""):
            return {k: v[0] if len(v) == 1 else v for k, v in urllib.parse.parse_qs(raw).items()}
        try:
            return json.loads(raw)
        except ValueError:
            return raw

    def handle_any(self):
        path, _, query_text = self.path.partition("?")
        query = {k: v[0] for k, v in urllib.parse.parse_qs(query_text).items()}
        if self.command == "GET" and path == "/_log":
            with lock:
                return self.reply(200, {"requests": state["log"], "mail": state["mail"],
                                        "state": {k: state[k] for k in ("audit_attempts", "contacts", "orders", "tokens")}})
        body = self.read_body() if self.command in ("POST", "PUT", "PATCH") else None
        headers = {k.lower(): v for k, v in self.headers.items()
                   if k.lower() in ("authorization", "from", "accept", "content-type", "x-request-id")}
        with lock:
            state["log"].append({"method": self.command, "path": path, "headers": headers, "body": body})
        route = alerts(self.command, path, headers, body) if MODE == "alerts" else \
            checkout(self.command, path, query, headers, body)
        self.reply(*route) if route else self.reply(404, {"message": "not found"})

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = handle_any


def alerts(method, path, headers, body):
    if method == "POST" and path == "/pagerduty/incidents":
        if headers.get("authorization") != PD_TOKEN:
            return 401, {"error": {"message": "Unauthorized", "code": 2006}}
        if not headers.get("from"):
            return 400, {"error": {"message": "Invalid Input Provided", "code": 2001,
                                   "errors": ["Requester User Not Found"]}}
        incident = body.get("incident") if isinstance(body, dict) else None
        service = incident.get("service") if isinstance(incident, dict) else None
        if not (isinstance(incident, dict) and incident.get("type") == "incident" and incident.get("title")
                and isinstance(service, dict) and service.get("id")):
            return 400, {"error": {"message": "Invalid Input Provided", "code": 2001}}
        return 201, {"incident": {"id": "Q1HO" + secrets.token_hex(3).upper(), "type": "incident",
                                  "title": incident["title"], "status": "triggered", "incident_number": 1}}
    match = re.fullmatch(r"/twilio/2010-04-01/Accounts/([^/]+)/Messages\.json", path)
    if method == "POST" and match:
        if match.group(1) != TWILIO_SID or headers.get("authorization") != basic(TWILIO_KEY, TWILIO_SECRET):
            return 401, {"code": 20003, "message": "Authenticate", "status": 401}
        if not isinstance(body, dict) or not body.get("To") or not body.get("Body") or not body.get("From"):
            return 400, {"code": 21604, "message": "A 'To', 'From' and 'Body' are required", "status": 400}
        return 201, {"sid": "SM" + secrets.token_hex(16), "account_sid": TWILIO_SID, "to": body["To"],
                     "from": body["From"], "body": body["Body"], "num_segments": "1"}
    if method == "POST" and path == "/audit-api/audit":
        if not isinstance(body, dict) or not isinstance(body.get("alertId"), str):
            return 400, {"message": "alertId required"}
        alert = body["alertId"]
        with lock:
            attempt = state["audit_attempts"][alert] = state["audit_attempts"].get(alert, 0) + 1
        if alert == "ALR-1004" or (alert == "ALR-1003" and attempt <= 2):
            return 503, {"message": "audit store busy"}
        return 200, {"recorded": alert}
    return None


def contact(contact_id, properties):
    return {"id": contact_id, "properties": dict(properties, hs_object_id=contact_id), "createdAt": TIME,
            "updatedAt": TIME, "archived": False}


def checkout(method, path, query, headers, body):
    if path.startswith("/hubspot/"):
        if headers.get("authorization") != f"Bearer {HUBSPOT_TOKEN}":
            return 401, {"status": "error", "message": "Authentication credentials not found.", "category": "INVALID_AUTHENTICATION"}
        return hubspot(method, path[len("/hubspot/crm/v3/objects/contacts"):], query, body)
    if method == "POST" and path == "/paypal/v1/oauth2/token":
        if headers.get("authorization") != basic(PAYPAL_ID, PAYPAL_SECRET) or \
                not isinstance(body, dict) or body.get("grant_type") != "client_credentials":
            return 401, {"error": "invalid_client", "error_description": "Client Authentication failed"}
        token = "A21HO" + secrets.token_hex(8)
        with lock:
            state["tokens"].append(token)
        return 200, {"scope": "https://uri.paypal.com/services/payments/payment", "access_token": token,
                     "token_type": "Bearer", "app_id": "APP-HO", "expires_in": 32400, "nonce": "ho"}
    if path.startswith("/paypal/v2/checkout/orders"):
        token = (headers.get("authorization") or "").removeprefix("Bearer ")
        if token not in state["tokens"]:
            return 401, {"error": "invalid_token", "error_description": "Token signature verification failed"}
        return paypal(method, path[len("/paypal/v2/checkout/orders"):], body)
    return None


def matches(props, f):
    name, operator = f.get("propertyName"), f.get("operator")
    value = str(props.get(name) or "").lower()
    if operator == "EQ":
        return value == str(f.get("value", "")).lower()
    if operator == "NEQ":
        return value != str(f.get("value", "")).lower()
    if operator == "IN":
        return value in [str(v).lower() for v in f.get("values") or []]
    if operator == "CONTAINS_TOKEN":
        return str(f.get("value", "")).lower().strip("*") in value
    if operator == "HAS_PROPERTY":
        return bool(value)
    if operator == "NOT_HAS_PROPERTY":
        return not value
    return None


def find_contact(key, id_property):
    if id_property in (None, "", "hs_object_id"):
        return key if key in state["contacts"] else None
    return next((cid for cid, p in state["contacts"].items()
                 if str(p.get(id_property, "")).lower() == str(key).lower()), None)


def save_contact(contact_id, properties):
    """Create (contact_id None) or update; returns (status, body). Caller holds the lock."""
    if contact_id is None:
        email = str(properties.get("email", "")).lower()
        if email and any(str(p.get("email", "")).lower() == email for p in state["contacts"].values()):
            return 409, {"status": "error", "message": "Contact already exists", "category": "CONFLICT"}
        state["next_id"] += 1
        contact_id = str(state["next_id"])
        state["contacts"][contact_id] = dict(properties)
        return 201, contact(contact_id, properties)
    state["contacts"][contact_id].update(properties)
    return 200, contact(contact_id, state["contacts"][contact_id])


def hubspot(method, rest, query, body):
    def invalid(message):
        return 400, {"status": "error", "message": message, "category": "VALIDATION_ERROR"}

    def bad_properties(properties):
        if not isinstance(properties, dict):
            return invalid("Invalid input JSON: properties expected")
        unknown = sorted(set(properties) - HUBSPOT_PROPERTIES)
        return invalid(f"Property values were not valid: Property {unknown[0]!r} does not exist") if unknown else None
    if method == "POST" and rest == "/search":
        if not isinstance(body, dict):
            return invalid("Invalid input JSON")
        groups = [g.get("filters") or [] for g in body.get("filterGroups") or [] if isinstance(g, dict)]
        text = str(body.get("query") or "").lower()
        with lock:
            found = []
            for cid, props in state["contacts"].items():
                results = [[matches(props, f) if isinstance(f, dict) else None for f in group] for group in groups]
                if any(r is None for group in results for r in group):
                    return invalid("Invalid input JSON: unknown filter operator")
                if groups and not any(all(group) for group in results):
                    continue
                if text and not any(text in str(props.get(k) or "").lower() for k in ("email", "firstname", "lastname",
                                                                                         "phone", "company")):
                    continue
                found.append(contact(cid, props))
        return 200, {"total": len(found), "results": found[:int(body.get("limit") or 10)]}
    if method == "POST" and rest == "/batch/upsert":
        inputs = body.get("inputs") if isinstance(body, dict) else None
        if not isinstance(inputs, list) or not inputs:
            return invalid("Invalid input JSON: inputs expected")
        results = []
        with lock:
            for item in inputs:
                if not isinstance(item, dict) or bad_properties(item.get("properties")):
                    return bad_properties(item.get("properties") if isinstance(item, dict) else None) or \
                        invalid("Invalid input JSON")
                properties = dict(item["properties"])
                if item.get("idProperty") == "email":
                    properties.setdefault("email", item.get("id"))
                existing = find_contact(item.get("id"), item.get("idProperty"))
                results.append(save_contact(existing, properties)[1])
        return 200, {"status": "COMPLETE", "results": results, "startedAt": TIME, "completedAt": TIME}
    if method == "POST" and rest in ("", "/"):
        error = bad_properties(body.get("properties") if isinstance(body, dict) else None)
        if error:
            return error
        with lock:
            return save_contact(None, body["properties"])
    match = re.fullmatch(r"/([^/]+)", rest)
    if match and method in ("GET", "PATCH"):
        key = urllib.parse.unquote(match.group(1))
        if method == "PATCH":
            error = bad_properties(body.get("properties") if isinstance(body, dict) else None)
            if error:
                return error
        with lock:
            contact_id = find_contact(key, query.get("idProperty"))
            if contact_id is None:
                return 404, {"status": "error", "message": "resource not found", "category": "OBJECT_NOT_FOUND"}
            if method == "GET":
                return 200, contact(contact_id, state["contacts"][contact_id])
            return save_contact(contact_id, body["properties"])
    return None


def paypal(method, rest, body):
    def unprocessable(issue, description):
        return 422, {"name": "UNPROCESSABLE_ENTITY", "message": "The requested action could not be performed.",
                     "details": [{"issue": issue, "description": description}], "debug_id": "ho"}
    if method == "POST" and rest in ("", "/"):
        units = body.get("purchase_units") if isinstance(body, dict) else None
        amount = units[0].get("amount") if isinstance(units, list) and units and isinstance(units[0], dict) else None
        if not isinstance(body, dict) or body.get("intent") != "CAPTURE" or not isinstance(amount, dict):
            return 400, {"name": "INVALID_REQUEST", "message": "intent CAPTURE and purchase_units[0].amount required"}
        value, currency = amount.get("value"), amount.get("currency_code")
        if not isinstance(value, str) or not re.fullmatch(r"\d+(\.\d+)?", value):
            return 400, {"name": "INVALID_REQUEST", "details": [{"issue": "INVALID_PARAMETER_SYNTAX", "field": "value"}]}
        places = len(value.split(".")[1]) if "." in value else 0
        if currency not in DECIMALS or places > DECIMALS[currency]:
            return unprocessable("DECIMAL_PRECISION", "If the currency supports decimals, only two decimal place precision is supported.")
        order_id = "5O" + secrets.token_hex(7).upper()
        with lock:
            state["orders"][order_id] = {"reference_id": units[0].get("reference_id"), "amount": amount,
                                         "status": "CREATED"}
        return 201, {"id": order_id, "status": "CREATED", "links": [
            {"href": f"https://www.sandbox.paypal.com/checkoutnow?token={order_id}", "rel": "approve", "method": "GET"}]}
    match = re.fullmatch(r"/([A-Z0-9]+)", rest)
    if method == "GET" and match:
        with lock:
            order = state["orders"].get(match.group(1))
        if order is None:
            return 404, {"name": "RESOURCE_NOT_FOUND", "message": "The specified resource does not exist."}
        return 200, {"id": match.group(1), "intent": "CAPTURE", "status": order["status"] if order["status"] != "DECLINED"
                     else "CREATED", "purchase_units": [{"reference_id": order["reference_id"], "amount": order["amount"]}]}
    match = re.fullmatch(r"/([A-Z0-9]+)/capture", rest)
    if method == "POST" and match:
        with lock:
            order = state["orders"].get(match.group(1))
            if order is None:
                return 404, {"name": "RESOURCE_NOT_FOUND", "message": "The specified resource does not exist."}
            if order["status"] != "CREATED":
                return unprocessable("ORDER_ALREADY_CAPTURED" if order["status"] == "COMPLETED" else "ORDER_NOT_APPROVED",
                                     "Order already captured or declined.")
            if order["reference_id"] == "CO-1003":
                order["status"] = "DECLINED"
                declined = True
            else:
                order["status"] = "COMPLETED"
                declined = False
        if declined:
            return unprocessable("INSTRUMENT_DECLINED", "The instrument presented was declined.")
        return 201, {"id": match.group(1), "status": "COMPLETED", "purchase_units": [
            {"reference_id": order["reference_id"], "payments": {"captures": [
                {"id": "3C" + secrets.token_hex(7).upper(), "status": "COMPLETED", "amount": order["amount"]}]}}]}
    return None


def smtp_session(conn):
    conn.settimeout(30)
    reader = conn.makefile("rb")

    def send(text):
        conn.sendall(text.encode() + b"\r\n")
    envelope = {"from": None, "to": [], "auth": None}

    def decode(line):
        try:
            return base64.b64decode(line.strip()).decode("utf-8", "replace")
        except ValueError:
            return ""
    try:
        send("220 ho-smtp ESMTP ready")
        while True:
            line = reader.readline()
            if not line:
                return
            command = line.decode("utf-8", "replace").strip()
            verb = command.split(" ")[0].upper()
            if verb in ("EHLO", "HELO"):
                send("250-ho-smtp\r\n250-AUTH PLAIN LOGIN\r\n250-8BITMIME\r\n250 SIZE 10485760")
            elif verb == "AUTH":
                parts = command.split()
                if len(parts) > 1 and parts[1].upper() == "LOGIN":
                    send("334 VXNlcm5hbWU6")
                    user = decode(reader.readline())
                    send("334 UGFzc3dvcmQ6")
                    envelope["auth"] = [user, decode(reader.readline())]
                else:
                    if len(parts) == 2:
                        send("334 ")
                    plain = decode(parts[2] if len(parts) > 2 else reader.readline().decode()).split("\0")
                    envelope["auth"] = plain[-2:] if len(plain) >= 2 else None
                send("235 2.7.0 Authentication successful")
            elif verb == "MAIL":
                envelope.update({"from": command[10:].strip(" <>"), "to": []})
                send("250 2.1.0 OK")
            elif verb == "RCPT":
                envelope["to"].append(command[8:].strip(" <>"))
                send("250 2.1.5 OK")
            elif verb == "DATA":
                send("354 End data with <CR><LF>.<CR><LF>")
                data = []
                while True:
                    chunk = reader.readline()
                    if not chunk or chunk in (b".\r\n", b".\n"):
                        break
                    data.append(chunk[1:] if chunk.startswith(b"..") else chunk)
                with lock:
                    state["mail"].append({"envelope_from": envelope["from"], "envelope_to": list(envelope["to"]),
                                          "auth": envelope["auth"], "data": b"".join(data).decode("utf-8", "replace")})
                send("250 2.0.0 OK queued")
            elif verb in ("RSET", "NOOP"):
                send("250 OK")
            elif verb == "QUIT":
                send("221 2.0.0 Bye")
                return
            elif verb == "STARTTLS":
                send("454 4.7.0 TLS not available")
            else:
                send("502 5.5.2 Command not recognized")
    except OSError:
        pass
    finally:
        conn.close()


def smtp_serve(port):
    server = socket.socket()
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("127.0.0.1", port))
    server.listen()
    while True:
        conn, _ = server.accept()
        threading.Thread(target=smtp_session, args=(conn,), daemon=True).start()


if SMTP_PORT:
    threading.Thread(target=smtp_serve, args=(SMTP_PORT,), daemon=True).start()
ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
