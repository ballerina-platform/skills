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
"""Ballerina environment per run: a cold home holding only the discover tool, and a bal that hides discover."""
import os, re, shutil, stat, subprocess


def version():
    try:
        out = subprocess.run(["bal", "version"], capture_output=True, text=True, timeout=120).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    match = re.search(r"Ballerina (\S+)", out)
    return match.group(1) if match else None


def build_template(dest, discover_version):
    """A Ballerina home with only the discover tool pulled, copied into each run."""
    if os.path.isdir(dest):
        return dest
    tmp = dest + ".partial"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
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
    """A fresh copy of the template for one run, and an empty discover cache."""
    home, cache = os.path.join(scratch, "bal-home"), os.path.join(scratch, "discover-cache")
    shutil.rmtree(home, ignore_errors=True)
    shutil.copytree(template, home)
    os.makedirs(cache, exist_ok=True)
    return home, cache


def fallback_bin(dest):
    """A bal that answers discover the way a home without the tool does, and runs everything else."""
    real = shutil.which("bal")
    if not real:
        raise RuntimeError("bal is not on PATH")
    os.makedirs(dest, exist_ok=True)
    path = os.path.join(dest, "bal")
    with open(path, "w") as handle:
        handle.write("#!/usr/bin/env bash\n"
                     'if [ "${1:-}" = discover ]; then echo "ballerina: unknown command \'discover\'" >&2; exit 1; fi\n'
                     f'exec "{real}" "$@"\n')
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return dest
