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
"""Helpers for answer-task scorers: pull the code an agent wrote out of its answer."""
import re


def fenced(answer, name_pattern):
    """Code blocks whose preceding line names a file matching name_pattern."""
    blocks, lines = [], answer.splitlines()
    for i, line in enumerate(lines):
        if line.strip().startswith("```") and i > 0 and re.search(name_pattern, " ".join(lines[max(0, i - 2):i])):
            body = []
            for nxt in lines[i + 1:]:
                if nxt.strip().startswith("```"):
                    break
                body.append(nxt)
            blocks.append("\n".join(body))
    return blocks


def bal_code(answer):
    return "\n".join(fenced(answer, r"\.bal\b")) or answer


def sets_retry(code):
    # A real retryConfig field, not the word in a comment explaining why it was left out.
    stripped = re.sub(r"//[^\n]*", "", code)
    return re.search(r"\bretryConfig\s*[:=]", stripped) is not None


def post_signature(code):
    code = re.sub(r"@http:\w+\s*\{[^}]*\}", "", code)
    m = re.search(r"resource\s+function\s+post\s+[^(]*\(([^)]*)\)\s*(?:returns\s+([^{]*))?\{", code)
    if not m:
        return None, None
    members = [t.strip() for t in (m.group(2) or "").replace("?", "|()").split("|") if t.strip()]
    return m.group(1), members


def plain(members):
    return [t for t in members if not t.startswith("http:") and t not in ("error", "()")]



def strip_comments(code):
    return re.sub(r"//[^\n]*", "", code)
