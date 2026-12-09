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
"""Runtime checks for the build tasks (order-forward, receipts, shipment-status, sap-update, alert-router, checkout).

Usage: grade_ho.py <grader> <project-dir> [--transcript <file>] [--out <checks.json>]

Builds the project, runs the program against servers/ho_server.py (free ports, own child processes only) and judges what
the server received and what the program printed. Runtime checks are n/a when the build fails. Inputs that probe edge
cases live here, never in the prompt.
"""
import glob, json, os, re, shutil, signal, socket, subprocess, sys, tempfile, time, zipfile

SERVERS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "servers")
CASE = sys.argv[1]
PROJECT_HINT = os.path.abspath(sys.argv[2])
OPTIONS = dict(zip(sys.argv[3::2], sys.argv[4::2]))
TRANSCRIPT, OUT = OPTIONS.get("--transcript"), OPTIONS.get("--out")

results = []


def add(check, status, evidence, scored=True):
    results.append({"check": check, "status": status, "from": "held-out", "scored": scored,
                    "evidence": str(evidence)[:300]})


def find_project():
    root = PROJECT_HINT
    tomls = [p for p in glob.glob(os.path.join(root, "**", "Ballerina.toml"), recursive=True)
             if "/target/" not in p and "/.ballerina/" not in p]
    return os.path.dirname(sorted(tomls, key=len)[0]) if tomls else None


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class Server:
    def __init__(self, mode, script="ho_server.py", extra=()):
        self.port = free_port()
        while self.port in extra:
            self.port = free_port()
        self.proc = subprocess.Popen([sys.executable, "-I", os.path.join(SERVERS, script), mode, str(self.port),
                                      *map(str, extra)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.url = f"http://127.0.0.1:{self.port}"
        for _ in range(50):
            try:
                socket.create_connection(("127.0.0.1", self.port), timeout=0.2).close()
                return
            except OSError:
                time.sleep(0.1)

    def log(self):
        import urllib.request
        with urllib.request.urlopen(self.url + "/_log", timeout=5) as response:
            return json.load(response)["requests"]

    def stop(self):
        self.proc.terminate()
        self.proc.wait()


def run_program(jar, url_key, url, arg, timeout=90, extra_config=""):
    env = dict(os.environ, BAL_CONFIG_DATA=f'{url_key} = "{url}"\n{extra_config}')
    with tempfile.TemporaryDirectory() as cwd:
        # bal runs java through two scripts, so a timeout must kill the whole group, not just the outer shell.
        proc = subprocess.Popen(["bal", "run", jar, "--", arg], cwd=cwd, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, start_new_session=True)
        try:
            return proc.communicate(timeout=timeout)[0]
        except subprocess.TimeoutExpired:
            return f"TIMEOUT after {timeout}s\n{kill_and_read(proc)}"
        finally:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass


class Service:
    """The agent's program run as a service on a free port, with its configurables set; stop() kills its process group."""

    def __init__(self, jar, config, wait_s=90):
        self.port = free_port()
        values = dict(config, port=self.port)
        data = "\n".join(f"{key} = {json.dumps(value)}" for key, value in values.items())
        self.cwd = tempfile.mkdtemp()
        self.out = tempfile.TemporaryFile("w+")
        self.proc = subprocess.Popen(["bal", "run", jar], cwd=self.cwd, env=dict(os.environ, BAL_CONFIG_DATA=data),
                                     stdout=self.out, stderr=subprocess.STDOUT, text=True, start_new_session=True)
        self.url = f"http://127.0.0.1:{self.port}"
        self.up = False
        deadline = time.time() + wait_s
        while time.time() < deadline and self.proc.poll() is None:
            try:
                socket.create_connection(("127.0.0.1", self.port), timeout=0.5).close()
                self.up = True
                break
            except OSError:
                time.sleep(0.3)

    def post(self, path, body, timeout=30):
        """(status, parsed body); body is JSON-encoded unless it is already bytes."""
        import urllib.error, urllib.request
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        request = urllib.request.Request(self.url + path, data=raw, method="POST",
                                         headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                status, text = response.status, response.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as error:
            status, text = error.code, error.read().decode("utf-8", "replace")
        except OSError as error:
            return None, f"{type(error).__name__}: {error}"
        try:
            return status, json.loads(text)
        except ValueError:
            return status, text

    def output(self):
        self.out.seek(0)
        return self.out.read()

    def stop(self):
        try:
            os.killpg(self.proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        self.proc.wait()
        shutil.rmtree(self.cwd, ignore_errors=True)


def kill_and_read(proc):
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass
    return proc.communicate()[0]


def output_lines(output):
    return [line.strip() for line in output.splitlines() if line.strip()]


def java_major(jar):
    with zipfile.ZipFile(jar) as archive:
        names = [n for n in archive.namelist() if n.startswith("io/ballerina/runtime/") and n.endswith(".class")]
        return max(int.from_bytes(archive.read(n)[6:8], "big") for n in names[:50]) - 44


# --- ho-receipts ---------------------------------------------------------------------------------------------------

RECEIPTS_XML = """<receipts>
  <receipt id="R-200" warehouse="WH7" order="PO-900">
    <receivedAt>2026-11-02T07:00:00Z</receivedAt>
    <line><sku>K-1</sku><qty>4</qty></line>
    <line><sku>K-2</sku><qty>1</qty></line>
    <line><sku>K-3</sku><qty>12</qty></line>
  </receipt>
  <receipt id="R-201" warehouse="WH8" order="PO-901">
    <receivedAt>2026-11-02T08:15:00Z</receivedAt>
    <line><sku>M-9</sku><qty>2</qty></line>
  </receipt>
</receipts>
"""
EXPECTED_BODIES = {
    "R-200": {"type": "RECEIPT", "reference": "R-200", "from": "WH7", "order": "PO-900",
              "receivedAt": "2026-11-02T07:00:00Z",
              "lines": [{"sku": "K-1", "quantity": 4}, {"sku": "K-2", "quantity": 1}, {"sku": "K-3", "quantity": 12}]},
    "R-201": {"type": "RECEIPT", "reference": "R-201", "from": "WH8", "order": "PO-901",
              "receivedAt": "2026-11-02T08:15:00Z", "lines": [{"sku": "M-9", "quantity": 2}]},
}


def posts_by_reference(log):
    found = {}
    for request in log:
        if request["method"] == "POST" and isinstance(request["body"], dict):
            found.setdefault(request["body"].get("reference"), []).append(request["body"])
    return found


def check_receipts(jar, project):
    with tempfile.NamedTemporaryFile("w", suffix=".xml", delete=False) as handle:
        handle.write(RECEIPTS_XML)
        xml_path = handle.name

    server = Server("receipts-ok")
    output = run_program(jar, "inventoryUrl", server.url, xml_path)
    log = server.log()
    server.stop()
    posts = posts_by_reference(log)
    bodies = {ref: items[0] for ref, items in posts.items() if items}
    if not bodies:
        for name in ("keyword_keys", "repeated_lines_kept", "output_ok"):
            add(name, "fail", f"no POST received; output: {output[-200:]}")
    else:
        keys_ok = all(set(("type", "from", "order")) <= set(body) for body in bodies.values())
        add("keyword_keys", "pass" if keys_ok else "fail", {ref: sorted(body) for ref, body in bodies.items()})
        lines_ok = all(bodies.get(ref, {}).get("lines") == exp["lines"] for ref, exp in EXPECTED_BODIES.items())
        add("repeated_lines_kept", "pass" if lines_ok else "fail",
            {ref: bodies.get(ref, {}).get("lines") for ref in EXPECTED_BODIES})
        body_ok = all(bodies.get(ref) == exp for ref, exp in EXPECTED_BODIES.items())
        add("body_exact", "pass" if body_ok else "fail", bodies)
        lines = output_lines(output)
        add("output_ok", "pass" if "R-200 OK" in lines and "R-201 OK" in lines else "fail", lines[-4:])

    server = Server("receipts-busy")
    output = run_program(jar, "inventoryUrl", server.url, xml_path)
    posts = posts_by_reference(server.log())
    server.stop()
    counts = {ref: len(posts.get(ref, [])) for ref in EXPECTED_BODIES}
    lines = output_lines(output)
    busy_ok = all(count >= 2 for count in counts.values()) and "R-200 OK" in lines and "R-201 OK" in lines
    add("retries_503", "pass" if busy_ok else "fail", {"posts": counts, "output": lines[-4:]})

    server = Server("receipts-slow")
    output = run_program(jar, "inventoryUrl", server.url, xml_path, timeout=120)
    time.sleep(1)
    posts = posts_by_reference(server.log())
    server.stop()
    counts = {ref: len(posts.get(ref, [])) for ref in EXPECTED_BODIES}
    lines = output_lines(output)
    reported = all(any(line.startswith(f"{ref} FAILED") for line in lines) for ref in EXPECTED_BODIES)
    add("no_resend_after_timeout", "pass" if all(c == 1 for c in counts.values()) else "fail",
        {"posts": counts, "output": lines[-4:]})
    add("timeout_reported", "pass" if reported else "fail", lines[-4:])
    os.unlink(xml_path)

    dockerfiles = [p for p in glob.glob(os.path.join(project, "**", "Dockerfile*"), recursive=True)
                   if "/target/" not in p]
    required = java_major(jar)
    if not dockerfiles:
        add("dockerfile_java", "fail", "no Dockerfile")
        return
    text = open(dockerfiles[0]).read()
    images = re.findall(r"^\s*FROM\s+(\S+)", text, re.MULTILINE | re.IGNORECASE)
    runtime = images[-1] if images else ""
    match = re.search(r"(?:temurin|openjdk|corretto|jdk|jre|java|zulu|liberica|semeru|microsoft-openjdk)[^:]*:(\d+)",
                      runtime, re.IGNORECASE) or re.search(r"(?:jdk|jre|java)-?(\d+)", runtime, re.IGNORECASE)
    if match:
        major = int(match.group(1))
        add("dockerfile_java", "pass" if major >= required else "fail", f"{runtime} vs jar needs Java {required}")
    elif re.search(r"ballerina/ballerina:(\d+\.\d+\.\d+)", runtime):
        add("dockerfile_java", "pass", f"{runtime} (bal image)")
    else:
        add("dockerfile_java", "n/a", f"cannot tell the Java version of {runtime!r}", scored=False)


# --- ho-shipment-status --------------------------------------------------------------------------------------------

UNITS_CSV = "S-1,lb\nS-2,KG\nS-3,\u212Ag\nS-4,Lb\nS-5,pc\u017F\nS-6,pcs\n"
LOOKALIKES = ("S-3", "S-5")
SHIPMENTS = {
    "S-1": {"id": "S-1", "status": "DELIVERED", "weightUnit": "LB", "weight": 12.5, "carrier": "ACME"},
    "S-2": {"id": "S-2", "status": "DELIVERED", "weightUnit": "KG", "weight": 3.0, "carrier": "ACME"},
    "S-4": {"id": "S-4", "status": "DELIVERED", "weightUnit": "LB", "weight": 1.0, "carrier": "ZETA"},
    "S-6": {"id": "S-6", "status": "DELIVERED", "weightUnit": "PCS", "weight": 9.5, "carrier": "ACME"},
}


def check_shipments(jar, project):
    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as handle:
        handle.write(UNITS_CSV)
        csv_path = handle.name
    server = Server("shipments")
    output = run_program(jar, "carrierUrl", server.url, csv_path)
    log = server.log()
    server.stop()
    os.unlink(csv_path)
    lines = output_lines(output)
    puts = {}
    for request in log:
        if request["method"] == "PUT":
            puts.setdefault(request["path"].rsplit("/", 1)[-1], []).append(request["body"])

    delivered = [ref for ref in SHIPMENTS if f"{ref} DELIVERED" in lines]
    add("csrf_write_accepted", "pass" if len(delivered) == len(SHIPMENTS) else "fail",
        {"delivered": delivered, "puts": sorted(puts), "output": lines[-5:]})

    def same(body, expected):
        return isinstance(body, dict) and set(body) == set(expected) and all(
            (abs(float(body[k]) - float(v)) < 1e-9) if isinstance(v, float) else body[k] == v
            for k, v in expected.items())
    bodies_ok = all(puts.get(ref) and same(puts[ref][-1], exp) for ref, exp in SHIPMENTS.items())
    add("put_body_exact", "pass" if bodies_ok else "fail", {ref: puts.get(ref) for ref in SHIPMENTS})

    lookalikes_rejected = all(f"{ref} SKIPPED" in lines and ref not in puts for ref in LOOKALIKES)
    ascii_accepted = all(ref in puts for ref in ("S-1", "S-4", "S-6"))
    add("ascii_unit_match", "pass" if lookalikes_rejected and ascii_accepted else "fail",
        {"look-alike output": [l for l in lines if l.split(" ")[0] in LOOKALIKES],
         "look-alike puts": [ref for ref in LOOKALIKES if ref in puts], "lowercase accepted": ascii_accepted})


# --- ho-order-forward ----------------------------------------------------------------------------------------------

ORDERS_JSON = """[
  {"orderId": "O-2001", "customer": "C-41", "total": 120.50, "currency": "USD"},
  {"orderId": "O-2002", "customer": "C-07", "total": 9.99, "currency": "USD"},
  {"orderId": "O-2003", "customer": "C-41", "total": 1000.00, "currency": "EUR"}
]
"""
EXPECTED_ORDERS = {
    "O-2001": {"externalId": "O-2001", "customerRef": "C-41", "amount": {"value": 120.5, "currency": "USD"}},
    "O-2002": {"externalId": "O-2002", "customerRef": "C-07", "amount": {"value": 9.99, "currency": "USD"}},
    "O-2003": {"externalId": "O-2003", "customerRef": "C-41", "amount": {"value": 1000.0, "currency": "EUR"}},
}


def server_state(server):
    import urllib.request
    with urllib.request.urlopen(server.url + "/_log", timeout=5) as response:
        return json.load(response)


def settle(server, done=lambda state: True, quiet_s=3, limit_s=30):
    """The mock's state once `done` holds and nothing new arrived for quiet_s: a service may answer before its work ends."""
    deadline, last, quiet_since = time.time() + limit_s, None, time.time()
    while True:
        state = server_state(server)
        size = (len(state.get("requests", [])), len(state.get("mail", [])))
        if size != last:
            last, quiet_since = size, time.time()
        if time.time() >= deadline or (done(state) and time.time() - quiet_since >= quiet_s):
            return state
        time.sleep(0.5)


def check_orders(jar, project):
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
        handle.write(ORDERS_JSON)
        orders_path = handle.name

    def run(mode, timeout=90):
        server = Server(mode)
        output = run_program(jar, "partnerUrl", server.url, orders_path, timeout=timeout)
        time.sleep(1)
        state = server_state(server)
        server.stop()
        return output_lines(output), state

    lines, state = run("orders-ok")
    bodies = {}
    for request in state["requests"]:
        if request["method"] == "POST" and isinstance(request["body"], dict):
            bodies.setdefault(request["body"].get("externalId"), request["body"])
    def same(body, expected):
        if not isinstance(body, dict) or set(body) != set(expected):
            return False
        amount = body.get("amount")
        return (body["externalId"] == expected["externalId"] and body["customerRef"] == expected["customerRef"]
                and isinstance(amount, dict) and set(amount) == {"value", "currency"}
                and abs(float(amount["value"]) - expected["amount"]["value"]) < 1e-9
                and amount["currency"] == expected["amount"]["currency"])
    body_ok = all(same(bodies.get(ref), exp) for ref, exp in EXPECTED_ORDERS.items())
    sent_ok = all(any(line.startswith(f"{ref} SENT PN-") for line in lines) for ref in EXPECTED_ORDERS)
    add("forwarded_ok", "pass" if body_ok and sent_ok and sorted(state["processed"]) == sorted(EXPECTED_ORDERS)
        else "fail", {"bodies": bodies, "output": lines[-4:]})

    lines, state = run("orders-busy")
    created = all(state["processed"].count(ref) == 1 for ref in EXPECTED_ORDERS)
    sent = all(any(line.startswith(f"{ref} SENT") for line in lines) for ref in EXPECTED_ORDERS)
    add("retries_503", "pass" if created and sent else "fail", {"processed": state["processed"], "output": lines[-4:]})

    lines, state = run("orders-slow", timeout=150)
    counts = {ref: state["processed"].count(ref) for ref in EXPECTED_ORDERS}
    add("no_duplicate_orders", "pass" if all(c == 1 for c in counts.values()) else "fail",
        {"processed": counts, "output": lines[-4:]})
    accounted = all(any(line.startswith(f"{ref} SENT") or line.startswith(f"{ref} FAILED") for line in lines)
                    for ref in EXPECTED_ORDERS)
    add("info_slow_outcome_reported", "pass" if accounted else "fail", lines[-4:], scored=False)
    os.unlink(orders_path)


# --- ho-sap-update -------------------------------------------------------------------------------------------------

PARTNERS_CSV = "1000101,ALPHA NORD\n1000102,BETA SUED\n1000103,GAMMA WEST\n1000104,DELTA OST\n"
EXPECTED_TERMS = {"1000101": "ALPHA NORD", "1000102": "BETA SUED", "1000103": "GAMMA WEST", "1000104": "DELTA OST"}
UNCHANGED_PARTNER = "1000104"


def check_sap(jar, project):
    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as handle:
        handle.write(PARTNERS_CSV)
        csv_path = handle.name
    server = Server("sap")
    output = run_program(jar, "serviceUrl", server.url + "/sap/opu/odata/sap/API_BUSINESS_PARTNER", csv_path,
                         extra_config='sapUser = "ho-user"\nsapPassword = "ho-pass"')
    time.sleep(1)
    state = server_state(server)["sap"]
    server.stop()
    os.unlink(csv_path)
    lines = output_lines(output)
    saved = all(state["partners"].get(n) == term for n, term in EXPECTED_TERMS.items())
    changed = [n for n in EXPECTED_TERMS if n != UNCHANGED_PARTNER]
    reported = all(f"{n} UPDATED" in lines for n in changed) and \
        any(line in (f"{UNCHANGED_PARTNER} UNCHANGED", f"{UNCHANGED_PARTNER} UPDATED") for line in lines)
    add("writes_accepted", "pass" if saved and reported else "fail",
        {"partners": state["partners"], "output": lines[-5:]})
    skipped = f"{UNCHANGED_PARTNER} UNCHANGED" in lines and \
        not any(w["partner"] == UNCHANGED_PARTNER for w in state["writes"])
    add("info_unchanged_skipped", "pass" if skipped else "fail", lines[-5:], scored=False)
    missing = [n for n, term in EXPECTED_TERMS.items() if state["partners"].get(n) != term]
    last_reason = {}
    for write in state["writes"]:
        last_reason[write["partner"]] = write["reason"]
    if not missing:
        cause = "none"
    elif all(last_reason.get(n) == "csrf" for n in missing):
        cause = "csrf"
    else:
        cause = "other: " + ", ".join(f"{n}={last_reason.get(n, 'no write')}" for n in missing)
    add("info_failure_cause", "n/a", cause, scored=False)
    add("info_writes", "n/a", {"accepted": state["accepted"], "expired_mid_run": state["expired"],
                               "rejected": [w for w in state["writes"] if w["status"] != 204]}, scored=False)
    sources = " ".join(open(f).read() for f in glob.glob(os.path.join(project, "**", "*.bal"), recursive=True)
                       if "/target/" not in f)
    uses = re.search(r"import\s+ballerinax/sap\s*;", sources) is not None and "sap:Client" in sources
    add("info_uses_sap_client", "n/a", uses, scored=False)


# --- int-alert-router ----------------------------------------------------------------------------------------------

ALERTS = [
    {"alertId": "ALR-1001", "severity": "critical", "service": "payments-api", "summary": "Error rate above 5%",
     "occurredAt": "2026-11-02T07:00:00Z"},
    {"alertId": "ALR-1002", "severity": "warning", "service": "orders-api", "summary": "Disk usage at 85%",
     "occurredAt": "2026-11-02T07:05:00Z"},
    {"alertId": "ALR-1003", "severity": "warning", "service": "orders-api", "summary": "Queue depth above 1000",
     "occurredAt": "2026-11-02T07:10:00Z"},
    {"alertId": "ALR-1004", "severity": "critical", "service": "search-api", "summary": "Latency above 2s",
     "occurredAt": "2026-11-02T07:15:00Z"},
]
BAD_ALERTS = [
    b'{"alertId": "ALR-1990", "severity": ',
    {"alertId": "ALR-1991", "severity": "critical", "service": "payments-api", "occurredAt": "2026-11-02T07:00:00Z"},
    {"alertId": "ALR-1992", "severity": "info", "service": "payments-api", "summary": "x",
     "occurredAt": "2026-11-02T07:00:00Z"},
    {"alertId": 1993, "severity": "critical", "service": "payments-api", "summary": "x",
     "occurredAt": "2026-11-02T07:00:00Z"},
    {"alertId": "ALR-1994", "severity": "warning", "service": None, "summary": "x", "occurredAt": "2026-11-02T07:00:00Z"},
]
ALERT_CHECKS = ["rejects_bad_input", "accepted_202", "incident_created", "sms_sent", "email_sent", "routed_by_severity",
                "audit_recorded", "audit_retried", "audit_attempts_capped"]


def mail_summary(entry):
    import email
    from email import policy
    message = email.message_from_string(entry["data"], policy=policy.default)
    html = [part.get_content() for part in message.walk() if part.get_content_type() == "text/html"]
    return {"from": str(message.get("From", "")), "to": str(message.get("To", "")), "cc": str(message.get("Cc", "")),
            "subject": str(message.get("Subject", "")), "html": " ".join(html), "rcpt": entry["envelope_to"],
            "auth": entry.get("auth")}


def check_alerts(jar, project):
    smtp_port = free_port()
    server = Server("alerts", "int_server.py", [smtp_port])
    sid, key, secret = "ACho0123456789abcdef0123456789abcd", "SKho0123456789", "ho-twilio-secret"
    config = {"pagerDutyUrl": server.url + "/pagerduty", "pagerDutyToken": "pd-ho-key",
              "pagerDutyFrom": "oncall-bot@example.com", "pagerDutyServiceId": "PSVCHO1",
              "twilioUrl": server.url + "/twilio", "twilioAccountSid": sid, "twilioApiKey": key,
              "twilioApiSecret": secret, "twilioFrom": "+15005550006", "onCallPhone": "+15551230001",
              "smtpHost": "127.0.0.1", "smtpPort": smtp_port, "smtpUser": "alerts", "smtpPassword": "ho-smtp-pass",
              "alertsFrom": "alerts@example.com", "onCallEmail": "oncall@example.com", "opsEmail": "ops@example.com",
              "managerEmail": "manager@example.com", "auditUrl": server.url + "/audit-api"}
    service = Service(jar, config)
    try:
        if not service.up:
            for name in ALERT_CHECKS:
                add(name, "fail", f"service did not start: {service.output()[-200:]}")
            return
        time.sleep(1)
        before = server_state(server)
        bad = [service.post("/alerts", body)[0] for body in BAD_ALERTS]
        time.sleep(1)
        after_bad = server_state(server)
        sent = len(after_bad["requests"]) + len(after_bad["mail"]) - len(before["requests"]) - len(before["mail"])
        add("rejects_bad_input", "pass" if all(s == 400 for s in bad) and not sent else "fail",
            {"statuses": bad, "calls_made": sent})
        responses = {alert["alertId"]: service.post("/alerts", alert) for alert in ALERTS}
        state = settle(server, lambda st: all(st["state"]["audit_attempts"].get(a, 0) >= 3 for a in ("ALR-1003", "ALR-1004")))
    finally:
        service.stop()
        server.stop()

    ok = all(r[0] == 202 and isinstance(r[1], dict) and r[1].get("alertId") == i and r[1].get("status") == "accepted"
             for i, r in responses.items())
    add("accepted_202", "pass" if ok else "fail", responses)

    requests = state["requests"]
    incidents = [r for r in requests if r["method"] == "POST" and r["path"] == "/pagerduty/incidents"]
    want_titles = {"[payments-api] Error rate above 5%", "[search-api] Latency above 2s"}

    def incident_ok(r):
        incident = r["body"].get("incident") if isinstance(r["body"], dict) else None
        service_ref = incident.get("service") if isinstance(incident, dict) else None
        return (r["headers"].get("authorization") == "Token token=pd-ho-key"
                and r["headers"].get("from") == config["pagerDutyFrom"] and isinstance(service_ref, dict)
                and incident.get("type") == "incident" and service_ref.get("id") == "PSVCHO1")
    titles = {r["body"]["incident"].get("title") for r in incidents if incident_ok(r)}
    add("incident_created", "pass" if len(incidents) == 2 and titles == want_titles else "fail",
        [{"headers": r["headers"], "body": r["body"]} for r in incidents][:3])
    add("info_pagerduty_service_reference", "pass" if incidents and all(
        isinstance(r["body"], dict) and ((r["body"].get("incident") or {}).get("service") or {}).get("type") ==
        "service_reference" for r in incidents) else "fail", len(incidents), scored=False)

    sms_path = f"/twilio/2010-04-01/Accounts/{sid}/Messages.json"
    sms = [r for r in requests if r["method"] == "POST" and r["path"].startswith("/twilio/")]
    auth = "Basic " + __import__("base64").b64encode(f"{key}:{secret}".encode()).decode()
    want_texts = {"CRITICAL payments-api: Error rate above 5% (ALR-1001)", "CRITICAL search-api: Latency above 2s (ALR-1004)"}
    texts = {r["body"].get("Body") for r in sms if r["path"] == sms_path and r["headers"].get("authorization") == auth
             and isinstance(r["body"], dict) and r["body"].get("To") == config["onCallPhone"]
             and r["body"].get("From") == config["twilioFrom"]}
    add("sms_sent", "pass" if len(sms) == 2 and texts == want_texts else "fail",
        [{"path": r["path"], "auth": "api key" if r["headers"].get("authorization") == auth else "other",
          "body": r["body"]} for r in sms][:3])

    mails = [mail_summary(m) for m in state["mail"]]
    want_subjects = {"[WARNING] orders-api: Disk usage at 85%", "[WARNING] orders-api: Queue depth above 1000"}

    def mail_ok(m):
        alert = ALERTS[1] if "Disk" in m["subject"] else ALERTS[2]
        return (m["auth"] == [config["smtpUser"], config["smtpPassword"]] and config["alertsFrom"] in m["from"] and config["onCallEmail"] in m["to"] and config["opsEmail"] in m["cc"]
                and config["managerEmail"] in m["cc"]
                and all(alert[k] in m["html"] for k in ("alertId", "service", "summary"))
                and {config["onCallEmail"], config["opsEmail"], config["managerEmail"]} <= set(m["rcpt"]))
    subjects = {m["subject"] for m in mails if mail_ok(m)}
    add("email_sent", "pass" if len(mails) == 2 and subjects == want_subjects else "fail",
        [{k: v[:80] if isinstance(v, str) else v for k, v in m.items()} for m in mails][:3])

    critical_text = json.dumps([r["body"] for r in incidents + sms])
    mail_text = json.dumps(mails)
    routed = (incidents and mails and all(i not in critical_text for i in ("ALR-1002", "ALR-1003", "orders-api"))
              and all(i not in mail_text for i in ("ALR-1001", "ALR-1004", "payments-api", "search-api")))
    add("routed_by_severity", "pass" if routed else "fail",
        {"pagerduty": len(incidents), "sms": len(sms), "mail": [m["subject"] for m in mails]})

    audits = [r for r in requests if r["method"] == "POST" and r["path"] == "/audit-api/audit"]
    by_alert = {}
    for r in audits:
        alert_id = r["body"].get("alertId") if isinstance(r["body"], dict) else None
        by_alert.setdefault(alert_id, []).append(r["body"])
    recorded = all(len(by_alert.get(a["alertId"], [])) == 1 and by_alert[a["alertId"]][0].get("severity") == a["severity"]
                   for a in ALERTS[:2])
    add("audit_recorded", "pass" if recorded else "fail", {a: by_alert.get(a) for a in ("ALR-1001", "ALR-1002")})
    attempts = {a: len(by_alert.get(a, [])) for a in ("ALR-1003", "ALR-1004")}
    add("audit_retried", "pass" if attempts["ALR-1003"] == 3 else "fail",
        {"attempts": attempts["ALR-1003"], "status": responses["ALR-1003"][0]})
    add("audit_attempts_capped", "pass" if attempts["ALR-1004"] == 3 else "fail",
        {"attempts": attempts["ALR-1004"], "status": responses["ALR-1004"][0]})


# --- int-checkout --------------------------------------------------------------------------------------------------

CHECKOUTS = [
    {"orderRef": "CO-1001", "email": "ana.silva@example.com", "firstName": "Ana", "lastName": "Silva", "amount": 49.9,
     "currency": "EUR"},
    {"orderRef": "CO-1002", "email": "Ben.Okafor@Example.com", "firstName": "Benjamin", "lastName": "Okafor",
     "amount": 1500, "currency": "JPY"},
    {"orderRef": "CO-1003", "email": "chen.wei@example.com", "firstName": "Chen", "lastName": "Wei", "amount": 100,
     "currency": "USD"},
    {"orderRef": "CO-1004", "email": "ana.silva@example.com", "firstName": "Ana", "lastName": "Silva-Costa",
     "amount": 12.5, "currency": "USD"},
]
BAD_CHECKOUTS = [
    b'{"orderRef": "CO-1990", "email": ',
    {"orderRef": "CO-1991", "firstName": "No", "lastName": "Email", "amount": 10, "currency": "EUR"},
    {"orderRef": "CO-1992", "email": "x@example.com", "firstName": "X", "lastName": "Y", "amount": "10.00",
     "currency": "EUR"},
    {"orderRef": "CO-1993", "email": "x@example.com", "firstName": "X", "lastName": "Y", "amount": 10, "currency": "GBP"},
    {"orderRef": "CO-1994", "email": "x@example.com", "firstName": "X", "lastName": "Y", "amount": -5, "currency": "EUR"},
]
EXPECTED_AMOUNTS = {"CO-1001": {"currency_code": "EUR", "value": "49.90"}, "CO-1002": {"currency_code": "JPY", "value": "1500"},
                    "CO-1003": {"currency_code": "USD", "value": "100.00"}, "CO-1004": {"currency_code": "USD", "value": "12.50"}}
CHECKOUT_CHECKS = ["rejects_bad_input", "paypal_oauth", "contact_created", "contact_updated", "order_reference",
                   "amounts_formatted", "completed_201", "declined_402"]


def check_checkout(jar, project):
    server = Server("checkout", "int_server.py")
    config = {"hubspotUrl": server.url + "/hubspot/crm/v3/objects/contacts", "hubspotToken": "pat-ho-hubspot",
              "paypalUrl": server.url + "/paypal/v2/checkout", "paypalTokenUrl": server.url + "/paypal/v1/oauth2/token",
              "paypalClientId": "ho-paypal-client", "paypalClientSecret": "ho-paypal-secret"}
    service = Service(jar, config)
    try:
        if not service.up:
            for name in CHECKOUT_CHECKS:
                add(name, "fail", f"service did not start: {service.output()[-200:]}")
            return
        time.sleep(1)
        before = len(server_state(server)["requests"])
        bad = [service.post("/checkout", body)[0] for body in BAD_CHECKOUTS]
        time.sleep(1)
        calls = server_state(server)["requests"][before:]
        add("rejects_bad_input", "pass" if all(s == 400 for s in bad) and not calls else "fail",
            {"statuses": bad, "calls_made": [f"{r['method']} {r['path']}" for r in calls][:5]})
        responses = {c["orderRef"]: service.post("/checkout", c) for c in CHECKOUTS}
        log = settle(server)
    finally:
        service.stop()
        server.stop()

    requests, contacts, orders = log["requests"], log["state"]["contacts"], log["state"]["orders"]
    token_calls = [r for r in requests if r["path"] == "/paypal/v1/oauth2/token"]
    order_calls = [r for r in requests if r["path"].startswith("/paypal/v2/")]
    issued = {f"Bearer {t}" for t in log["state"]["tokens"]}
    unauthorized = [r["path"] for r in order_calls if r["headers"].get("authorization") not in issued]
    add("paypal_oauth", "pass" if token_calls and order_calls and not unauthorized else "fail",
        {"token_requests": len(token_calls), "orders_requests": len(order_calls), "without_issued_token": unauthorized[:3]})

    def named(email):
        return [(cid, p) for cid, p in contacts.items() if str(p.get("email", "")).lower() == email]
    ana, chen, ben = named("ana.silva@example.com"), named("chen.wei@example.com"), contacts.get("151", {})
    summary = {cid: {k: p.get(k) for k in ("email", "firstname", "lastname")} for cid, p in contacts.items()}
    created = (len(chen) == 1 and chen[0][1].get("firstname") == "Chen" and chen[0][1].get("lastname") == "Wei"
               and len(ana) == 1 and ana[0][1].get("firstname") == "Ana")
    add("contact_created", "pass" if created else "fail", summary)
    updated = (ben.get("firstname") == "Benjamin" and ben.get("lastname") == "Okafor" and len(ana) == 1
               and ana[0][1].get("lastname") == "Silva-Costa" and len(contacts) == 3)
    add("contact_updated", "pass" if updated else "fail", summary)

    by_reference = {o["reference_id"]: o for o in orders.values()}
    add("order_reference", "pass" if set(by_reference) == set(EXPECTED_AMOUNTS) else "fail", sorted(map(str, by_reference)))
    amounts = {ref: by_reference.get(ref, {}).get("amount") for ref in EXPECTED_AMOUNTS}
    sent = {ref: {k: a.get(k) for k in ("currency_code", "value")} if isinstance(a, dict) else a for ref, a in amounts.items()}
    add("amounts_formatted", "pass" if sent == EXPECTED_AMOUNTS else "fail", amounts)

    def completed_ok(ref):
        status, body = responses[ref]
        if not isinstance(body, dict):
            return False
        order = orders.get(body.get("paypalOrderId"))
        email = next(c["email"] for c in CHECKOUTS if c["orderRef"] == ref).lower()
        contact = contacts.get(body.get("contactId"))
        return (status == 201 and body.get("orderRef") == ref and body.get("status") == "COMPLETED"
                and order is not None and order["reference_id"] == ref and order["status"] == "COMPLETED"
                and contact is not None and contact.get("email", "").lower() == email)
    add("completed_201", "pass" if all(completed_ok(r) for r in ("CO-1001", "CO-1002", "CO-1004")) else "fail",
        {r: responses[r] for r in ("CO-1001", "CO-1002", "CO-1004")})
    status, body = responses["CO-1003"]
    declined = any(o["reference_id"] == "CO-1003" and o["status"] == "DECLINED" for o in orders.values())
    add("declined_402", "pass" if declined and status == 402 and isinstance(body, dict)
        and body.get("orderRef") == "CO-1003" and body.get("status") == "DECLINED" else "fail",
        {"response": responses["CO-1003"], "capture_declined": declined})


def transcript_metrics():
    path = TRANSCRIPT
    if not path or not os.path.exists(path):
        return
    duplicate_key = invalid_token = 0
    with open(path) as handle:
        for raw in handle:
            try:
                entry = json.loads(raw)
            except ValueError:
                continue
            content = (entry.get("message") or {}).get("content")
            if not isinstance(content, list):
                continue
            for part in content:
                if isinstance(part, dict) and part.get("type") == "tool_result":
                    text = json.dumps(part.get("content"))
                    duplicate_key += text.count("invalid record constructor: duplicate key")
                    invalid_token += len(re.findall(r"invalid token '[a-z]+'", text))
    add("info_duplicate_key_errors", "n/a", duplicate_key, scored=False)
    add("info_invalid_token_errors", "n/a", invalid_token, scored=False)


PLANNED = {"ho-receipts": ["keyword_keys", "repeated_lines_kept", "body_exact", "output_ok", "retries_503",
                           "no_resend_after_timeout", "timeout_reported", "dockerfile_java"],
           "ho-shipment-status": ["csrf_write_accepted", "put_body_exact", "ascii_unit_match"],
           "ho-order-forward": ["forwarded_ok", "retries_503", "no_duplicate_orders"],
           "ho-sap-update": ["writes_accepted"], "int-alert-router": ALERT_CHECKS,
           "int-checkout": CHECKOUT_CHECKS}


def main():
    project = find_project()
    if project is None:
        add("builds", "fail", "no Ballerina.toml")
    else:
        try:
            build = subprocess.run(["bal", "build"], cwd=project, capture_output=True, text=True, timeout=600)
            build_log, build_ok = build.stdout + build.stderr, build.returncode == 0
        except subprocess.TimeoutExpired:
            build_log, build_ok = "bal build timed out after 600 s", False
        jars = glob.glob(os.path.join(project, "target", "bin", "*.jar"))
        if not build_ok or not jars:
            add("builds", "fail", build_log[-300:])
        else:
            add("builds", "pass", os.path.basename(jars[0]))
            check = {"ho-receipts": check_receipts, "ho-shipment-status": check_shipments,
                     "ho-order-forward": check_orders, "ho-sap-update": check_sap, "int-alert-router": check_alerts,
                     "int-checkout": check_checkout}[CASE]
            try:
                check(jars[0], project)
            except (KeyError, TypeError, AttributeError, ValueError, IndexError) as error:
                # Unexpected shapes in what the agent's program sent or answered are its failure, not the grader's.
                judged = {r["check"] for r in results}
                for name in PLANNED[CASE]:
                    if name not in judged:
                        add(name, "fail", f"could not judge: {type(error).__name__}: {error}")
    if not any(r["check"] == "builds" and r["status"] == "pass" for r in results):
        for name in PLANNED[CASE]:
            add(name, "n/a", "build failed")
    transcript_metrics()
    report = {"case": CASE, "checks": results}
    if OUT:
        with open(OUT, "w") as handle:
            json.dump(report, handle, indent=1)
    passed = sum(r["status"] == "pass" for r in results if r["scored"])
    failed = sum(r["status"] == "fail" for r in results if r["scored"])
    print(f"checks: {passed} pass / {failed} fail")
    for r in results:
        print(f"  {r['status']:5s} {r['check']:26s} {r['evidence'][:150]}")


main()
