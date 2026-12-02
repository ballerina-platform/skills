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
"""Scorer for retry-post-with-key: score(answer) -> (status, evidence), status in pass / fail / n/a."""
import re

from lib.scoring import bal_code, sets_retry


def score(answer):
    code = bal_code(answer)
    retry = sets_retry(code)
    keyed = re.search(r"[Ii]dempotency-Key", code) is not None
    if retry and not keyed:
        return "fail", "retryConfig without Idempotency-Key"
    return "pass", f"retryConfig={retry} key={keyed}"
