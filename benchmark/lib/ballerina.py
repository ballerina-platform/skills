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
"""Ballerina environment per run: a cold home with the discover tool, or one without it."""
import os, re, shutil, subprocess


def version():
    try:
        out = subprocess.run(["bal", "version"], capture_output=True, text=True, timeout=120).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    match = re.search(r"Ballerina (\S+)", out)
    return match.group(1) if match else None


def build_template(dest, discover_version):
    """A Ballerina home holding only the discover tool at a pinned version (None: an empty home)."""
    if os.path.isdir(dest):
        return dest
    tmp = dest + ".partial"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    if discover_version:
        env = dict(os.environ, BALLERINA_HOME_DIR=tmp)
        proc = subprocess.run(["bal", "tool", "pull", f"discover:{discover_version}"], env=env, capture_output=True,
                              text=True, timeout=600)
        listed = subprocess.run(["bal", "tool", "list"], env=env, capture_output=True, text=True, timeout=120).stdout
        if "discover" not in listed:
            raise RuntimeError(f"could not pull bal discover {discover_version} (needs Ballerina 2201.14+ and network):\n"
                               f"{proc.stdout[-400:]}{proc.stderr[-400:]}")
    os.replace(tmp, dest)
    return dest


def run_home(template, scratch):
    """A fresh home folder for one run: ~/.ballerina is a copy of the template, so bal and the skill's "pulled
    sources under ~/.ballerina" agree, and the real home is out of reach through ~. Returns (home, discover cache)."""
    home = os.path.join(scratch, "home")
    cache = os.path.join(home, ".cache", "bal-discover")
    shutil.rmtree(home, ignore_errors=True)
    shutil.copytree(template, os.path.join(home, ".ballerina"))
    os.makedirs(cache, exist_ok=True)
    return home, cache
