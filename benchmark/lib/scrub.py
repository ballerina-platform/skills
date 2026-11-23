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
from urllib.parse import unquote, urlsplit

REDACTED = "<redacted>"
TOKEN_VARS = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")
URL_VARS = ("ANTHROPIC_BASE_URL", "HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy")


def secrets(env=None):
    """Token values, plus any URL-valued variable that carries credentials (the URL, its userinfo, its password)."""
    env = os.environ if env is None else env
    found = [env[name] for name in TOKEN_VARS if len(env.get(name) or "") >= 8]
    for name in URL_VARS:
        value = env.get(name) or ""
        try:
            parts = urlsplit(value if "://" in value else f"http://{value}")
        except ValueError:
            continue
        if parts.password or parts.username:
            found.append(value)
            userinfo = value.split("://", 1)[-1].split("@", 1)[0]
            found += [userinfo, unquote(userinfo)]
            if parts.password and len(parts.password) >= 4:
                found += [parts.password, unquote(parts.password)]
    return sorted({v for v in found if v}, key=len, reverse=True)


def scrub_tree(root, values):
    """Replace each secret value in every file under root. Returns the number of files changed."""
    if not values or not os.path.isdir(root):
        return 0
    changed = 0
    for folder, _, files in os.walk(root):
        for name in files:
            path = os.path.join(folder, name)
            try:
                if os.path.islink(path) or os.path.getsize(path) > 200 * 1024 * 1024:
                    continue
                with open(path, "rb") as handle:
                    data = handle.read()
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
