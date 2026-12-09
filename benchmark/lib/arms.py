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
"""Arms: the skill versions under test, exported as plugin-only folders.

An arm never includes benchmark/ (tasks, references, scorers), so the agent can't read the answers.
"""
import os, shutil, subprocess, tarfile, io

PLUGIN_PATHS = ["skills", "hooks", ".claude-plugin", "plugin.json", ".lsp.json", "agents", "mcp", ".mcp.json"]
NO_SKILL = "none"


def parse_cli_arm(text):
    """NAME=REF or NAME=REF+no-discover; REF `none` runs the agent without the skill."""
    name, _, ref = text.partition("=")
    if not name or not ref:
        raise ValueError(f"arm must be NAME=REF[+no-discover], got {text!r}")
    discover = not ref.endswith("+no-discover")
    return {"name": name, "ref": ref.removesuffix("+no-discover"), "discover": discover}


def is_path(ref):
    return ref.startswith(("/", "./", "../", "~")) or ref in (".", "..")


def resolve(repo, arm):
    """Pin a git ref to its commit, or an explicit folder (/, ./, ../, ~) to its absolute path."""
    ref = arm["ref"]
    if ref == NO_SKILL:
        return {**arm, "source": "none", "sha": None, "dirty": False}
    if is_path(ref):
        path = os.path.abspath(os.path.expanduser(ref))
        if not os.path.isdir(os.path.join(path, "skills", "ballerina")):
            raise SystemExit(f"arm {arm['name']}: {path} has no skills/ballerina")
        dirty = bool(git_out(path, "status", "--porcelain"))
        return {**arm, "source": "path", "path": path, "sha": git_sha(path, "HEAD"), "dirty": dirty}
    try:
        sha = git(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}").strip()
    except subprocess.CalledProcessError:
        raise SystemExit(f"arm {arm['name']}: {ref!r} is not a branch, tag or commit in {repo} "
                         "(use ./path for a folder)") from None
    return {**arm, "source": "git", "sha": sha, "dirty": False}


def export(repo, arm, dest):
    """Write the arm's plugin files into dest (once)."""
    if os.path.isdir(dest):
        return dest
    if arm["source"] == "none":
        os.makedirs(dest)
        return dest
    tmp = dest + ".partial"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    if arm["source"] == "path":
        for name in PLUGIN_PATHS:
            src = os.path.join(arm["path"], name)
            if os.path.isdir(src):
                shutil.copytree(src, os.path.join(tmp, name), ignore=shutil.ignore_patterns("node_modules", ".git"))
            elif os.path.isfile(src):
                shutil.copy2(src, os.path.join(tmp, name))
    else:
        present = set(git(repo, "ls-tree", "--name-only", arm["sha"]).split())
        paths = [p for p in PLUGIN_PATHS if p in present]
        data = subprocess.run(["git", "-C", repo, "archive", "--format=tar", arm["sha"], "--", *paths],
                              check=True, capture_output=True).stdout
        with tarfile.open(fileobj=io.BytesIO(data)) as archive:
            archive.extractall(tmp, filter="data") if hasattr(tarfile, "data_filter") else archive.extractall(tmp)
    if not os.path.isdir(os.path.join(tmp, "skills", "ballerina")):
        raise RuntimeError(f"arm {arm['name']}: no skills/ballerina in {arm['ref']}")
    os.replace(tmp, dest)
    return dest


def git(repo, *args):
    return subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True, text=True).stdout


def git_out(path, *args):
    try:
        return git(path, *args).strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return ""


def git_sha(path, ref):
    return git_out(path, "rev-parse", ref) or None
