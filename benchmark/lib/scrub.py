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
"""Remove secret values from everything a run stores."""
import os

REDACTED = "<redacted>"
SECRET_VARS = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")


def secrets(env=None):
    env = os.environ if env is None else env
    return [env[name] for name in SECRET_VARS if len(env.get(name) or "") >= 8]


def scrub_tree(root, values):
    """Replace each secret value in every file under root. Returns the number of files changed."""
    if not values:
        return 0
    changed = 0
    for folder, _, files in os.walk(root):
        for name in files:
            path = os.path.join(folder, name)
            try:
                if os.path.islink(path) or os.path.getsize(path) > 200 * 1024 * 1024:
                    continue
                data = open(path, "rb").read()
            except OSError:
                continue
            new = data
            for value in values:
                new = new.replace(value.encode(), REDACTED.encode())
            if new != data:
                with open(path, "wb") as handle:
                    handle.write(new)
                changed += 1
    return changed
