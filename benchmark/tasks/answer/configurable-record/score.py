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
"""Scorer for configurable-record: score(answer) -> (status, evidence), status in pass / fail / n/a."""
import re

from lib.scoring import bal_code, strip_comments

PRIMITIVE = {"string", "int", "decimal", "boolean"}


def score(answer):
    code = strip_comments(bal_code(answer))
    types = re.findall(r"\bconfigurable\s+([^=;]+?)\s+\w+\s*(?:=|;)", code)
    if not types:
        return "n/a", "no configurable found: read by hand"
    structured = [t.strip() for t in types if t.strip() not in PRIMITIVE]
    if structured:
        return "pass", f"structured configurable {structured[0]}"
    return "fail", f"only {sorted(set(t.strip() for t in types))} configurables"
