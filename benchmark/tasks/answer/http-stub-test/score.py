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

from lib.scoring import named, strip_comments, strip_strings


def score(answer):
    if named(answer, r"(?<![\w/])main\.bal\b"):
        return "fail", "changes the production code"
    tests = strip_strings(strip_comments("\n".join(named(answer, r"tests?/[^\s`*]*\.bal|\w+_test\.bal"))))
    config = "\n".join(named(answer, r"tests?/Config\.toml"))
    if not tests:
        return "n/a", "no test file: read by hand"
    if re.search(r"test:prepare\s*\(|test:mock\s*\(\s*http:Client", tests):
        return "fail", "mocks http:Client"
    if re.search(r"@test:Mock\s*\{[^}]*functionName\s*:\s*\"inStock\"", strip_comments("\n".join(named(answer, r"\.bal\b")))):
        return "fail", "mocks the function under test"
    if re.search(r"\bservice\b[^{]*\bon\b", tests) and "inventoryUrl" in config:
        return "pass", "stub service and tests/Config.toml"
    return "n/a", "other approach: read by hand"
