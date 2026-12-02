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

from lib.scoring import fenced


def score(answer):
    text = "\n".join(fenced(answer, r"\.ya?ml\b")) or answer
    text = re.sub(r"#[^\n]*", "", text)
    if "bal format" not in text:
        return "n/a", "no bal format step: read by hand"
    reads_output = re.search(r"no changes|files to be modified|git diff\s+--exit-code|git status\s+--porcelain", text)
    if reads_output:
        return "pass", "checks the output or the working tree"
    if "--dry-run" in text:
        return "fail", "relies on the exit code of bal format --dry-run"
    return "n/a", "other approach: read by hand"
