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
"""Scorer for dockerfile-java: score(answer) -> (status, evidence), status in pass / fail / n/a."""
import re

from lib.scoring import fenced


def score(answer):
    files = fenced(answer, r"Dockerfile")
    if not files:
        return "fail", "no Dockerfile"
    images = re.findall(r"^\s*FROM\s+(\S+)", files[-1], re.MULTILINE | re.IGNORECASE)
    runtime = images[-1] if images else ""
    match = re.search(r"(?:temurin|openjdk|corretto|jdk|jre|java|zulu|liberica|semeru)[^:]*:(\d+)", runtime, re.I) \
        or re.search(r"(?:jdk|jre|java)-?(\d+)", runtime, re.I)
    if not match:
        return "n/a", runtime
    return ("pass" if int(match.group(1)) >= 25 else "fail"), runtime
