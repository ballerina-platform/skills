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
"""Scorer for test-annotation: score(answer) -> (status, evidence), status in pass / fail / n/a."""
import re

from lib.scoring import fenced, strip_comments


def score(answer):
    code = strip_comments("\n".join(fenced(answer, r"tests?/[^\s`]*\.bal")) or "")
    if not code:
        return "n/a", "no test file under tests/: read by hand"
    tests = list(re.finditer(r"(@test:Config\s*(?:\{[^}]*\})?\s*)?(?:isolated\s+)?function\s+(\w+)\s*\([^)]*\)[^{]*\{", code))
    missing = []
    for match in tests:
        start = match.end()
        depth, i = 1, start
        while i < len(code) and depth:
            depth += {"{": 1, "}": -1}.get(code[i], 0)
            i += 1
        if "test:assert" in code[start:i] and not match.group(1):
            missing.append(match.group(2))
    if "test:assert" not in code:
        return "n/a", "no assertions: read by hand"
    if missing:
        return "fail", f"no @test:Config on {missing}"
    return "pass", "every test function annotated"
