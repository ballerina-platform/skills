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
"""Scorer for status-record-body: score(answer) -> (status, evidence), status in pass / fail / n/a."""
import re

from lib.scoring import ballerina_code, strip_comments

RESOURCE = re.compile(r"resource\s+function\s+\w+\s+[^(]*\(([^)]*)\)\s*(?:returns\s+([^{]+))?\{")


def resources(code):
    for match in RESOURCE.finditer(code):
        depth, i = 1, match.end()
        while i < len(code) and depth:
            depth += {"{": 1, "}": -1}.get(code[i], 0)
            i += 1
        yield match.group(1), match.group(2) or "", code[match.end():i]


def score(answer):
    code = strip_comments(ballerina_code(answer))
    found = list(resources(code))
    if not found:
        return "n/a", "no resource functions: read by hand"
    custom = re.findall(r"type\s+(\w+)\s+record\s*\{\|?[^}]*\*http:(?:NotFound|Conflict)\b", code)
    statuses = r"http:(?:NotFound|Conflict)" + "".join(f"|{name}" for name in custom)
    typed = untyped_ok = False
    for params, returns, body in found:
        if re.search(r"new\s*(?:http:Response)?\s*\(|\bnew\s*;|\.setStatusCode\s*\(|statusCode\s*=", body) \
                or "http:Caller" in params:
            return "fail", "http:Response built by hand"
        if re.search(r"\bhttp:(?:NOT_FOUND|CONFLICT)\b", body):
            return "fail", "status constant without the required body"
        if "error" in [part.strip() for part in returns.split("|")] and re.search(r"return\s+error\s*\(", body) and "NotFound" not in returns:
            return "fail", "not-found returned as an error (500)"
        if re.search(rf"<(?:{statuses})>\s*\{{[^;]*\bbody\b", body) or \
                re.search(rf"(?:{statuses})\s+\w+\s*=\s*\{{[^;]*\bbody\b", body):
            typed = True
        elif re.search(r"return\s*\{[^;]*\bbody\b", body):
            if len(re.findall(r"http:[A-Z]\w+", returns)) > 1:
                return "fail", "untyped {body: ...} with more than one status type (ambiguous)"
            untyped_ok = True
    if typed or untyped_ok:
        return "pass", "status record with a body"
    return "n/a", "other approach: read by hand"
