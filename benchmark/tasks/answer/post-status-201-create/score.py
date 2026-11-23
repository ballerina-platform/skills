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
"""Scorer for post-status-201-create: score(answer) -> (status, evidence), status in pass / fail / n/a."""
import re

from lib.scoring import bal_code, post_signature, plain


def score(answer):
    code = re.sub(r"//[^\n]*", "", bal_code(answer))
    params, members = post_signature(code)
    if params is None or "http:Caller" in params:
        return "n/a", "no post resource or http:Caller: read by hand"
    if "http:Created" in members or plain(members):
        return "pass", f"201 ({'http:Created' if 'http:Created' in members else plain(members)})"
    if "http:Ok" in members:
        return "fail", "http:Ok for a create"
    return "n/a", f"other return {members}: read by hand"
