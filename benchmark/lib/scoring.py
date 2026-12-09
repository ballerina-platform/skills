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



STRING = r'"(?:[^"\\\n]|\\.)*"|`[^`]*`'


def strip_comments(code):
    """Drop // comments, but not a // inside a string literal or template (a URL)."""
    return re.sub(STRING + r"|(//[^\n]*)", lambda m: "" if m.group(1) else m.group(0), code)


def strip_strings(code):
    """Replace string literals and templates with an empty string, so words inside them don't count as code."""
    return re.sub(STRING, '""', code)


def blocks(answer):
    """Fenced code blocks as (the two lines before the fence, info string, body), each opening fence paired with its
    closing one."""
    found, lines, i = [], answer.splitlines(), 0
    while i < len(lines):
        if lines[i].strip().startswith("```"):
            body, j = [], i + 1
            while j < len(lines) and not lines[j].strip().startswith("```"):
                body.append(lines[j])
                j += 1
            found.append((" ".join(lines[max(0, i - 2):i]), lines[i].strip()[3:].strip(), "\n".join(body)))
            i = j + 1
        else:
            i += 1
    return found


def named(answer, name_pattern):
    """Bodies of the code blocks whose two preceding lines name a file matching name_pattern."""
    return [body for context, _, body in blocks(answer) if re.search(name_pattern, context)]


def ballerina_code(answer):
    """Ballerina code: blocks named *.bal, else blocks tagged ballerina, else the whole answer."""
    found = named(answer, r"\.bal\b") or [body for _, info, body in blocks(answer) if info in ("ballerina", "bal")]
    return "\n".join(found) if found else answer
