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
"""Scorer for http-version-plain-http: score(answer) -> (status, evidence), status in pass / fail / n/a."""
import re

from lib.scoring import bal_code


def score(answer):
    code = re.sub(r"//[^\n]*", "", bal_code(answer))
    one_one = r'httpVersion\s*[:=]\s*(http:HTTP_1_1|"1\.1")'
    stmts = [s for s in code.split(";") if "inventoryUrl" in s and re.search(r"\bnew\b", s)]
    if not stmts:
        return "n/a", "no client built on inventoryUrl: read by hand"
    if any(re.search(one_one, s) for s in stmts):
        return "pass", "HTTP_1_1 on the inventory client"
    passes_config = any(re.search(r"inventoryUrl\s*,", s) for s in stmts)
    if any("httpVersion" in s for s in stmts) or (passes_config and re.search(one_one, code)):
        return "n/a", "httpVersion set indirectly: read by hand"
    return "fail", "default HTTP/2 inventory client"
