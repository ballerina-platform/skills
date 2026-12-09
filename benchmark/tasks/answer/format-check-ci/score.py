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
"""Scorer for format-check-ci: score(answer) -> (status, evidence), status in pass / fail / n/a."""
import re

from lib.scoring import named


def score(answer):
    text = "\n".join(named(answer, r"\.ya?ml\b")) or answer
    text = re.sub(r"(?m)^\s*#[^\n]*", "", text)
    if "bal format" not in text:
        return "n/a", "no bal format step: read by hand"
    if re.search(r"git\s+diff[^\n]*(--exit-code|--quiet)|git\s+status\s+--porcelain", text):
        return "pass", "bal format, then the working tree is checked"
    for line in text.splitlines():
        if not re.search(r"\bgrep\b", line):
            continue
        negated = re.search(r"(^|[;&|(]\s*)(!|if\b)|then\s+exit\s+1|&&\s*exit\s+1", line)
        if re.search(r"no changes", line, re.I):
            return ("fail", "inverted: fails when the code is clean") if negated else ("pass", "checks for no changes")
        if re.search(r"modified", line, re.I):
            return ("pass", "fails when files would be modified") if negated else ("fail", "inverted: fails when the code is clean")
    if re.search(r"\$\(\s*bal format --dry-run", text):
        return "n/a", "output captured and tested another way: read by hand"
    if "--dry-run" in text:
        return "fail", "relies on the exit code of bal format --dry-run"
    return "n/a", "other approach: read by hand"
