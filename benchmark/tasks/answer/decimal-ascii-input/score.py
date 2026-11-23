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
"""Scorer for decimal-ascii-input: score(answer) -> (status, evidence), status in pass / fail / n/a."""
import re

from lib.scoring import bal_code


def score(answer):
    code = re.sub(r"//[^\n]*", "", bal_code(answer))
    ascii_check = re.search(r"isFullMatch|\[0-9\]|\[\+-\]\?\[0-9\]", code) is not None
    half_up = bool(re.search(r"floor\(\)|decimal:floor\(", code) and re.search(r"\b0\.5d?\b", code))
    note = " | half-up" if half_up else " | no explicit half-up"
    return ("pass" if ascii_check else "fail"), ("ASCII input checked" if ascii_check else "no ASCII input check") + note
