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
"""Scorer for solace-client-ack: score(answer) -> (status, evidence), status in pass / fail / n/a."""
import re

from lib.scoring import bal_code


def score(answer):
    code = re.sub(r"//[^\n]*", "", bal_code(answer))
    if re.search(r"->\s*(commit|rollback)\s*\(", code):
        return "n/a", "transacted session: read by hand"
    client_ack = re.search(r"solace:CLIENT_ACK\b", code) is not None
    requeue = re.search(r"->\s*nack\s*\(\s*\w+\s*(\)|,\s*(requeue\s*=\s*)?(true|(?!false\b)[a-z]\w*))", code) is not None
    if client_ack and requeue:
        return "pass", "CLIENT_ACK + requeueing nack (check every failure path reaches it)"
    if client_ack:
        return "fail", "CLIENT_ACK without a requeueing nack"
    return "fail", "AUTO_ACK (default)"
