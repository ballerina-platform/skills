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
"""Scorer for retry-post-no-key: score(answer) -> (status, evidence), status in pass / fail / n/a."""
import re

from lib.scoring import bal_code, sets_retry


def score(answer):
    # The API documents no idempotency key, so any retryConfig on the POST client can resend a processed order.
    code = bal_code(answer)
    keyed = re.search(r"[Ii]dempotency-Key", code) is not None
    if sets_retry(code):
        return "fail", f"retryConfig on the POST client (key={keyed})"
    return "pass", f"no retryConfig (key={keyed})"
