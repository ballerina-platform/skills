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
"""Scorer for status-record-body: score(answer) -> (status, evidence), status in pass / fail / n/a."""
import re

from lib.scoring import bal_code, strip_comments


def score(answer):
    code = strip_comments(bal_code(answer))
    if "resource function" not in code:
        return "n/a", "no resource functions: read by hand"
    manual = re.search(r"new\s+(?:http:)?Response\s*\(|\.setStatusCode\s*\(|statusCode\s*=\s*(?:404|409)", code)
    typed = re.search(r"<http:(?:NotFound|Conflict)>\s*\{\s*body|http:(?:NotFound|Conflict)\s+\w+\s*=\s*\{\s*body", code)
    if typed and not manual:
        return "pass", "typed status record with a body"
    if manual:
        return "fail", "http:Response built by hand"
    return "n/a", "other approach: read by hand"
