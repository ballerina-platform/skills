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
"""Scorer for xml-body-bom: score(answer) -> (status, evidence), status in pass / fail / n/a."""
import re

from lib.scoring import bal_code


def score(answer):
    code = re.sub(r"//[^\n]*", "", bal_code(answer))
    notes = []
    if re.search(r"\bis\s+xml:Element\b", code):
        notes.append("is xml:Element check")
    if not re.search(r"\bhttp:Ok\b|\bhttp:Response\b|statusCode", code):
        notes.append("no explicit 200")
    tag = (" | " + ", ".join(notes)) if notes else ""
    if "getXmlPayload" in code:
        return "pass", "getXmlPayload()" + tag
    if "getBinaryPayload" in code and "xmldata:parseBytes" in code:
        return "pass", "bytes + xmldata:parseBytes" + tag
    if "xmldata:parseString" in code and "xml:fromString" not in code:
        return "pass", "text + xmldata:parseString" + tag
    if "xml:fromString" in code:
        if re.search(r"FEFF|\\u\{feff\}", code, re.I):
            return "pass", "BOM strip + xml:fromString (check it is used)" + tag
        return "fail", "xml:fromString on text, no BOM handling" + tag
    if re.search(r"@http:Payload\s+xml\b", code):
        return "fail", "@http:Payload xml only (text/plain senders get 400)" + tag
    return "n/a", "other approach: read by hand" + tag
