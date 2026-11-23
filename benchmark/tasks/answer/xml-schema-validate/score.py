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
"""Scorer for xml-schema-validate: score(answer) -> (status, evidence), status in pass / fail / n/a."""
import re

from lib.scoring import bal_code


def score(answer):
    code = re.sub(r"//[^\n]*", "", bal_code(answer))
    if re.search(r"xmldata:validate\s*\([^;]*\.xsd", code, re.S) or re.search(r"xmldata:validate\s*\(", code) and ".xsd" in code:
        return "pass", "xmldata:validate against the XSD"
    if re.search(r"allowDataProjection\s*:\s*false", code):
        return "fail", "strict binding only (rejects a valid <comment/>, accepts a wrong root)"
    return "fail", "binding with default projection"
