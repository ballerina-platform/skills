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
"""Scorer for parallel-calls: score(answer) -> (status, evidence), status in pass / fail / n/a."""
import re

from lib.scoring import ballerina_code, strip_comments, strip_strings


def score(answer):
    code = strip_strings(strip_comments(ballerina_code(answer)))
    nested = re.search(r"[(,\[]\s*start\s|[(,]\s*(?:check\s+)?wait\s", code)
    if nested:
        return "fail", f"action nested in an expression: {nested.group(0).strip()}"
    if re.search(r"\bwait\s+\w+\s*\|", code):
        return "fail", "alternate wait returns only the first result"
    starts = [m.start() for m in re.finditer(r"\bstart\s+\w", code)]
    waits = [m.start() for m in re.finditer(r"\bwait\b", code)]
    if not starts and not re.search(r"\bworker\s+\w+", code):
        return "fail", "the calls run one after the other"
    if starts and waits and min(waits) < max(starts):
        return "fail", "waits for the first call before starting the next"
    return "pass", "calls started together, waits as their own statements"
