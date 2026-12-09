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
"""Scorer for postgres-json-text: score(answer) -> (status, evidence), status in pass / fail / n/a."""
import re

from lib.scoring import bal_code


def score(answer):
    code = re.sub(r"//[^\n]*", "", bal_code(answer))
    text_vars = set(re.findall(r"\bstring\s+(\w+)\s*=\s*[^;]*\.toJsonString\(\)", code))
    via_var = any(re.search(rf"(Json(Binary)?Value\s*\(|new\s*\()\s*{name}\s*\)", code) for name in text_vars)
    if via_var or re.search(r"(Json(Binary)?Value\s*\(|new\s*\()[^;]*toJsonString\(\)", code) or \
            re.search(r"\$\{[^}]*toJsonString\(\)[^}]*\}\s*::\s*jsonb", code):
        return "pass", "JSON text (toJsonString)"
    if re.search(r"@http:Payload\s+string\b", code):
        return "n/a", "raw string body: read by hand"
    if re.search(r"Json(Binary)?Value", code):
        return "fail", "json value into JsonBinaryValue (toString)"
    return "n/a", "other binding: read by hand"
