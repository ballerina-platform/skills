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
"""Runtime checks for the build tasks (order-forward, receipts, shipment-status, sap-update).

Usage: grade_ho.py <grader> <project-dir> [--transcript <file>] [--out <checks.json>]

Builds the project, runs the program against servers/ho_server.py (free ports, own child processes only) and judges what
the server received and what the program printed. Runtime checks are n/a when the build fails. Inputs that probe edge
cases live here, never in the prompt.
"""
import glob, json, os, re, signal, socket, subprocess, sys, tempfile, time, zipfile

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
    def __init__(self, mode):
        self.port = free_port()
        self.proc = subprocess.Popen([sys.executable, "-I", os.path.join(SERVERS, "ho_server.py"), mode, str(self.port)],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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
            {"ho-receipts": check_receipts, "ho-shipment-status": check_shipments,
             "ho-order-forward": check_orders, "ho-sap-update": check_sap}[CASE](jars[0], project)
    if not any(r["check"] == "builds" and r["status"] == "pass" for r in results):
        planned = {"ho-receipts": ["keyword_keys", "repeated_lines_kept", "body_exact", "output_ok", "retries_503",
                                   "no_resend_after_timeout", "timeout_reported", "dockerfile_java"],
                   "ho-shipment-status": ["csrf_write_accepted", "put_body_exact", "ascii_unit_match"],
                   "ho-order-forward": ["forwarded_ok", "retries_503", "no_duplicate_orders"],
                   "ho-sap-update": ["writes_accepted"]}[CASE]
        for name in planned:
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
