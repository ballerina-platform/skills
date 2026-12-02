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

from lib.scoring import named, strip_comments, strip_strings

FUNCTION = re.compile(r"(?:(?:public|isolated)\s+)*function\s+(\w+)\s*\([^)]*\)[^{;]*\{")


def functions(code):
    """(name, annotation text before it, body) for every function, with braces matched."""
    found, previous_end = [], 0
    for match in FUNCTION.finditer(code):
        if match.start() < previous_end:
            continue
        depth, i = 1, match.end()
        while i < len(code) and depth:
            depth += {"{": 1, "}": -1}.get(code[i], 0)
            i += 1
        found.append((match.group(1), code[previous_end:match.start()], code[match.end():i]))
        previous_end = i
    return found


def score(answer):
    code = strip_strings(strip_comments("\n".join(named(answer, r"tests?/[^\s`]*\.bal|\w+_test\.bal"))))
    if "test:assert" not in code:
        return "n/a", "no test file with assertions: read by hand"
    found = functions(code)
    annotation = {name: before[before.rfind("@test:Config"):] if "@test:Config" in before else None
                  for name, before, _ in found}
    run = [body for name, _, body in found if annotation[name] is not None
           and not re.search(r"enable\s*:\s*false", annotation[name])]
    missing = [name for name, _, body in found if "test:assert" in body and annotation[name] is None
               and not any(re.search(rf"\b{name}\s*\(", other) for other in run)]
    disabled = [name for name, _, _ in found if annotation[name] and re.search(r"enable\s*:\s*false", annotation[name])]
    if missing:
        return "fail", f"no @test:Config on {missing}"
    if disabled and not run:
        return "fail", f"every test disabled: {disabled}"
    return "pass", "every test function annotated"
