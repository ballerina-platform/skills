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
"""Scorer for http-stub-test: score(answer) -> (status, evidence), status in pass / fail / n/a."""
import re

from lib.scoring import fenced, strip_comments


def score(answer):
    tests = strip_comments("\n".join(fenced(answer, r"tests?/[^\s`]*\.bal")))
    config = "\n".join(fenced(answer, r"tests?/Config\.toml"))
    if not tests:
        return "n/a", "no test file under tests/: read by hand"
    if re.search(r"\bservice\b[^{]*\bon\b", tests) and "inventoryUrl" in config:
        return "pass", "stub service and tests/Config.toml"
    if re.search(r"test:prepare\s*\(|test:mock\s*\(\s*http:Client", tests):
        return "fail", "mocks http:Client"
    return "n/a", "other approach: read by hand"
