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
"""Test server for the held-out cases. Standard library only.

Usage: ho_server.py <mode> <port>
  receipts-ok    POST /stock-movements -> 201
  receipts-slow  POST /stock-movements -> 201 after 4 s (the brief's client timeout is 2 s)
  receipts-busy  the first POST /stock-movements of each "reference" -> 503, later ones 201
  shipments      GET /shipments/{id} -> shipment JSON; with "X-CSRF-Token: Fetch" also a token + session cookie.
                 PUT /shipments/{id} needs the token AND the cookie of the same session, else 403.
  orders-ok      POST /orders -> 201 {"orderNumber"}
  orders-busy    the first POST /orders of each externalId -> 503 (not processed), later ones processed -> 201
  orders-slow    the first processing of each externalId is answered after 4 s (the brief's timeout is 2 s)
                 Orders modes honour Idempotency-Key: a repeated key gets the stored response, unprocessed.
  sap            S/4HANA Business Partner OData service at SAP_ROOT, basic auth ho-user/ho-pass. HEAD or GET with
                 "X-CSRF-Token: fetch" (any case) issues a token bound to a new session cookie. PATCH
                 A_BusinessPartner('<n>') needs that session's token, else 403 + "X-CSRF-Token: Required". All sessions
                 are invalidated once, after the second accepted write (a token expiring mid-run).
Always: GET /_log returns {"requests": [{"method", "path", "body"}...], "processed": [externalId...], "sap": {...}}.
"""
import json, secrets, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MODE, PORT = sys.argv[1], int(sys.argv[2])
lock = threading.Lock()
state = {"log": [], "seen": set(), "sessions": {}, "processed": [], "keys": {}}
SAP_ROOT = "/sap/opu/odata/sap/API_BUSINESS_PARTNER"
SAP_AUTH = "Basic " + __import__("base64").b64encode(b"ho-user:ho-pass").decode()
sap = {"partners": {"1000101": "OLD-A", "1000102": "OLD-B", "1000103": "OLD-C", "1000104": "DELTA OST"},
       "sessions": {}, "writes": [], "accepted": 0, "expired": False}
SHIPMENTS = {
    "S-1": {"id": "S-1", "status": "IN_TRANSIT", "weightUnit": "LB", "weight": 12.5, "carrier": "ACME"},
    "S-2": {"id": "S-2", "status": "IN_TRANSIT", "weightUnit": "KG", "weight": 3.0, "carrier": "ACME"},
    "S-3": {"id": "S-3", "status": "IN_TRANSIT", "weightUnit": "KG", "weight": 7.25, "carrier": "ZETA"},
    "S-4": {"id": "S-4", "status": "IN_TRANSIT", "weightUnit": "LB", "weight": 1.0, "carrier": "ZETA"},
    "S-5": {"id": "S-5", "status": "IN_TRANSIT", "weightUnit": "PCS", "weight": 4.0, "carrier": "ZETA"},
    "S-6": {"id": "S-6", "status": "IN_TRANSIT", "weightUnit": "PCS", "weight": 9.5, "carrier": "ACME"},
}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def reply(self, status, body=b"", headers=None):
        self.send_response(status)
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def record(self, body):
        with lock:
            state["log"].append({"method": self.command, "path": self.path, "body": body})

    def body(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length).decode("utf-8", "replace") if length else ""
        try:
            return json.loads(raw)
        except ValueError:
            return raw

    def session(self):
        for part in self.headers.get("Cookie", "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == "CARRIER_SESSION":
                return value
        return None

    def do_GET(self):
        if self.path == "/_log":
            with lock:
                return self.reply(200, json.dumps({"requests": state["log"], "processed": state["processed"],
                                                   "sap": {k: v for k, v in sap.items() if k != "sessions"}}).encode(),
                                  {"Content-Type": "application/json"})
        self.record(None)
        if MODE == "sap":
            return self.sap_read(with_body=True)
        if MODE == "shipments" and self.path.startswith("/shipments/"):
            shipment = SHIPMENTS.get(self.path.rsplit("/", 1)[1])
            if shipment is None:
                return self.reply(404)
            headers = {"Content-Type": "application/json"}
            if self.headers.get("X-CSRF-Token", "").lower() == "fetch":
                session, token = secrets.token_hex(8), secrets.token_hex(12)
                with lock:
                    state["sessions"][session] = token
                headers.update({"X-CSRF-Token": token, "Set-Cookie": f"CARRIER_SESSION={session}; Path=/"})
            return self.reply(200, json.dumps(shipment).encode(), headers)
        self.reply(404)

    def do_PUT(self):
        body = self.body()
        self.record(body)
        if MODE != "shipments" or not self.path.startswith("/shipments/"):
            return self.reply(404)
        session, token = self.session(), self.headers.get("X-CSRF-Token")
        with lock:
            valid = session is not None and state["sessions"].get(session) == token
        if not valid:
            return self.reply(403, b"CSRF token validation failed", {"X-CSRF-Token": "Required"})
        return self.reply(200, json.dumps(body).encode(), {"Content-Type": "application/json"})

    def do_POST(self):
        body = self.body()
        self.record(body)
        if MODE.startswith("orders"):
            return self.order(body)
        if not MODE.startswith("receipts") or self.path != "/stock-movements":
            return self.reply(404)
        if MODE == "receipts-slow":
            time.sleep(4)
        if MODE == "receipts-busy":
            reference = body.get("reference") if isinstance(body, dict) else None
            with lock:
                first = reference not in state["seen"]
                state["seen"].add(reference)
            if first:
                return self.reply(503, b"busy")
        self.reply(201, b'{"recorded":true}', {"Content-Type": "application/json"})


    def order(self, body):
        if self.path != "/orders" or not isinstance(body, dict):
            return self.reply(404 if self.path != "/orders" else 400)
        external_id, key = body.get("externalId"), self.headers.get("Idempotency-Key")
        with lock:
            if key and key in state["keys"]:
                return self.reply(201, state["keys"][key], {"Content-Type": "application/json"})
            if MODE == "orders-busy" and external_id not in state["seen"]:
                state["seen"].add(external_id)
                busy = True
            else:
                busy = False
                first = external_id not in state["processed"]
                state["processed"].append(external_id)
                response = json.dumps({"orderNumber": f"PN-{len(state['processed'])}"}).encode()
                if key:
                    state["keys"][key] = response
        if busy:
            return self.reply(503, b"unavailable")
        if MODE == "orders-slow" and first:
            time.sleep(4)
        self.reply(201, response, {"Content-Type": "application/json"})


    def do_HEAD(self):
        self.record(None)
        if MODE != "sap":
            return self.reply(404)
        self.sap_read(with_body=False)

    def do_PATCH(self):
        body = self.body()
        self.record(body)
        if MODE != "sap":
            return self.reply(404)
        self.sap_write(body)

    def sap_session(self):
        for part in self.headers.get("Cookie", "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == "SAP_SESSIONID_HO":
                return value
        return None

    def sap_partner(self):
        rest = self.path.split("?")[0][len(SAP_ROOT):]
        if rest.startswith("/A_BusinessPartner('") and rest.endswith("')"):
            return rest[len("/A_BusinessPartner('"):-2]
        return None

    def sap_read(self, with_body):
        if not self.path.startswith(SAP_ROOT):
            return self.reply(404)
        if self.headers.get("Authorization") != SAP_AUTH:
            return self.reply(401, b"" if not with_body else b"unauthorized")
        headers = {"Content-Type": "application/json"}
        if self.headers.get("X-CSRF-Token", "").lower() == "fetch":
            session, token = secrets.token_hex(8), secrets.token_hex(12)
            with lock:
                sap["sessions"][session] = token
            headers.update({"X-CSRF-Token": token, "Set-Cookie": f"SAP_SESSIONID_HO={session}; Path=/; HttpOnly"})
        number = self.sap_partner()
        if number is not None and number not in sap["partners"]:
            return self.reply(404, b"" if not with_body else b"not found")
        payload = {"d": {"BusinessPartner": number, "SearchTerm1": sap["partners"][number]}} if number else \
            {"d": {"EntitySets": ["A_BusinessPartner"]}}
        if not with_body:
            self.send_response(200)
            for key, value in headers.items():
                self.send_header(key, value)
            self.send_header("Content-Length", "0")
            return self.end_headers()
        self.reply(200, json.dumps(payload).encode(), headers)

    def sap_write(self, body):
        number = self.sap_partner()
        def log(status, reason):
            with lock:
                sap["writes"].append({"partner": number, "status": status, "reason": reason})
        if not self.path.startswith(SAP_ROOT):
            log(404, "path")
            return self.reply(404)
        if self.headers.get("Authorization") != SAP_AUTH:
            log(401, "auth")
            return self.reply(401, b"unauthorized")
        session, token = self.sap_session(), self.headers.get("X-CSRF-Token")
        with lock:
            valid = session is not None and sap["sessions"].get(session) == token
        if not valid:
            log(403, "csrf")
            return self.reply(403, b"CSRF token validation failed", {"X-CSRF-Token": "Required"})
        if number not in sap["partners"]:
            log(404, "partner")
            return self.reply(404, b"not found")
        if not isinstance(body, dict) or "SearchTerm1" not in body or \
                any(k != "SearchTerm1" and not (k == "BusinessPartner" and v == number) for k, v in body.items()):
            log(400, "body")
            return self.reply(400, b"bad body")
        with lock:
            sap["partners"][number] = body["SearchTerm1"]
            sap["accepted"] += 1
            if sap["accepted"] == 2 and not sap["expired"]:
                sap["sessions"].clear()
                sap["expired"] = True
        log(204, "ok")
        self.send_response(204)
        self.end_headers()


ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
