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

from lib.scoring import ballerina_code, strip_comments

SIMPLE = r"(?:string|int|decimal|boolean|float)(?:\[\])?"


def score(answer):
    code = strip_comments(ballerina_code(answer))
    if not re.search(r"\bconfigurable\b", code):
        return "n/a", "no configurable found: read by hand"
    relay = re.search(r"\bconfigurable\s+(.+?)\s+relay\s*=", code, re.S)
    if relay and not re.fullmatch(SIMPLE, relay.group(1).strip()):
        return "pass", f"configurable {relay.group(1).strip()[:40]} relay"
    return "fail", "the [relay] table is not bound to a record configurable named relay"
