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

from lib.scoring import fenced


def score(answer):
    cloud = "\n".join(fenced(answer, r"Cloud\.toml"))
    yaml = "\n".join(fenced(answer, r"\.ya?ml\b"))
    if cloud or re.search(r"--cloud\s*=\s*k8s|cloud\s*=\s*\"k8s\"", answer):
        return "pass", "Cloud.toml / bal build --cloud=k8s"
    if re.search(r"kind:\s*Deployment", yaml):
        return "fail", "hand-written Kubernetes manifests"
    return "n/a", "other approach: read by hand"
