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
"""Scorer for kafka-producer-durability: score(answer) -> (status, evidence), status in pass / fail / n/a."""
import re

from lib.scoring import bal_code


def score(answer):
    code = re.sub(r"//[^\n]*", "", bal_code(answer))
    acks = re.search(r'acks\s*[:=]\s*(kafka:ACKS_ALL|"all")', code) is not None
    idem = re.search(r"enableIdempotence\s*[:=]\s*true", code) is not None
    if acks and idem:
        return "pass", "ACKS_ALL + idempotence"
    return "fail", f"acks all={acks}, idempotence={idem}"
