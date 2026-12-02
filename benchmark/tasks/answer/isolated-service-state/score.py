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
"""Scorer for isolated-service-state: score(answer) -> (status, evidence), status in pass / fail / n/a."""
import re

from lib.scoring import ballerina_code, strip_comments, strip_strings


def score(answer):
    code = strip_strings(strip_comments(ballerina_code(answer)))
    if not re.search(r"\bservice\b[^{]*\bon\b", code):
        return "n/a", "no service found: read by hand"
    if re.search(r"\block\s*\{", code):
        return "pass", "shared state behind lock" + (" in an isolated service" if "isolated service" in code else "")
    return "fail", "no lock: the state is unguarded, or calls run one at a time"
