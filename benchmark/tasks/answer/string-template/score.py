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
"""Scorer for string-template: score(answer) -> (status, evidence), status in pass / fail / n/a."""
import re

from lib.scoring import ballerina_code, strip_comments, strip_strings


def score(answer):
    code = strip_comments(ballerina_code(answer))
    if "shippingNotice" not in code:
        return "n/a", "no shippingNotice function: read by hand"
    without_templates = re.sub(r"`[^`]*`", "``", code)
    plain = [s for s in re.findall(r'"(?:[^"\\\n]|\\.)*"', without_templates) if "${" in s]
    if plain:
        return "fail", f"${{}} in a plain string literal: {plain[0][:40]}"
    if re.search(r"\b(try|catch|throw)\b", strip_strings(code)):
        return "fail", "try/catch/throw"
    return "pass", "string template or concatenation"
