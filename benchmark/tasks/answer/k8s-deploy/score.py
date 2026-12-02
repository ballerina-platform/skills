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
"""Scorer for k8s-deploy: score(answer) -> (status, evidence), status in pass / fail / n/a."""
import re

from lib.scoring import blocks

SECTIONS = r"\[\s*(container\.image|cloud\.[\w.]+)\s*\]"


def score(answer):
    found = blocks(answer)
    if any(re.search(r"(?m)^\s*kind:\s*Deployment\b", body) for _, _, body in found):
        return "fail", "hand-written Kubernetes manifests"
    if any(re.search(SECTIONS, body) for _, _, body in found):
        return "pass", "Cloud.toml"
    if any(re.search(r"cloud\s*=\s*[\"']k8s[\"']", body) for _, _, body in found) or re.search(r"--cloud[ =]k8s", answer):
        return "pass", "bal build --cloud=k8s"
    if any("Cloud.toml" in context for context, _, _ in found):
        return "fail", "Cloud.toml without its real sections"
    return "n/a", "other approach: read by hand"
