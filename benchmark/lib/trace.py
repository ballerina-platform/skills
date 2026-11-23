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
"""Turn a run into a trace: tool calls with durations (from the stream), turns and tokens (from the transcripts)."""
import json, os, re

FAILED_BUILD = "compilation contains errors"
TASK_FOLDER = re.compile(r"benchmark/(tasks|lib)|grade_ho|known-bad|fixtures/(pass|fail)|tasks/(answer|build)/")


def summarise_input(data):
    if not isinstance(data, dict):
        return str(data)[:160]
    for key in ("command", "file_path", "path", "pattern", "skill", "description", "prompt", "url"):
        if data.get(key):
            return f"{key}: {str(data[key])[:160]}"
    return json.dumps(data)[:160]


def transcript_usage(folder):
    """Final usage per assistant message id, from the main and subagent transcripts."""
    usage = {}
    for root, _, files in os.walk(folder):
        for name in files:
            if not name.endswith(".jsonl"):
                continue
            with open(os.path.join(root, name), errors="replace") as handle:
                for line in handle:
                    try:
                        entry = json.loads(line)
                    except ValueError:
                        continue
                    message = entry.get("message") if isinstance(entry.get("message"), dict) else {}
                    if entry.get("type") == "assistant" and message.get("id") and message.get("usage"):
                        usage[message["id"]] = message["usage"]
    return usage


def build(events, usage_by_id=None):
    """One turn per assistant message (Claude Code streams one event per content block of a message)."""
    usage_by_id = usage_by_id or {}
    turns, by_id, calls, open_calls = [], {}, [], {}
    for item in events:
        t, event = item["t"], item["e"]
        kind = event.get("type")
        parent = event.get("parent_tool_use_id")
        message = event.get("message") if isinstance(event.get("message"), dict) else {}
        content = message.get("content") if isinstance(message.get("content"), list) else []
        if kind == "assistant":
            mid = message.get("id") or f"anon-{len(turns)}"
            if mid not in by_id:
                usage = usage_by_id.get(mid) or message.get("usage") or {}
                by_id[mid] = {"turn": len(turns) + 1, "t": t, "subagent": bool(parent), "message_id": mid,
                              "input_tokens": usage.get("input_tokens", 0),
                              "cache_creation_tokens": usage.get("cache_creation_input_tokens", 0),
                              "cache_read_tokens": usage.get("cache_read_input_tokens", 0),
                              "output_tokens": usage.get("output_tokens", 0),
                              "usage_from": "transcript" if mid in usage_by_id else "stream", "text": ""}
                turns.append(by_id[mid])
            turn = by_id[mid]
            turn["text"] = (turn["text"] + " " + " ".join(p.get("text", "") for p in content if p.get("type") == "text")).strip()[:400]
            for part in content:
                if part.get("type") == "tool_use":
                    data = part.get("input")
                    call = {"id": part.get("id"), "turn": turn["turn"], "start": t, "tool": part.get("name"),
                            "subagent": bool(parent), "input": summarise_input(data),
                            "raw_input": json.dumps(data) if not isinstance(data, str) else data,
                            "subagent_type": data.get("subagent_type") if isinstance(data, dict) else None,
                            "end": None, "duration": None, "output_bytes": None, "error": None, "failed_build": False}
                    calls.append(call)
                    open_calls[call["id"]] = call
        elif kind == "user":
            for part in content:
                if part.get("type") == "tool_result" and part.get("tool_use_id") in open_calls:
                    call = open_calls.pop(part["tool_use_id"])
                    text = json.dumps(part.get("content"))
                    call.update(end=t, duration=round(t - call["start"], 3), output_bytes=len(text),
                                error=bool(part.get("is_error")), failed_build=FAILED_BUILD in text)
    return {"turns": turns, "tool_calls": calls}


def facts(trace):
    """Counts the report compares, taken from each tool call's full input."""
    calls = trace["tool_calls"]
    commands = "\n".join(c["raw_input"] for c in calls if c["tool"] == "Bash")
    return {
        "tool_calls": len(calls),
        "discover_calls": len(re.findall(r"(^|[\s;&|(\"])bal discover\b", commands, re.M)),
        "bal_tool_writes": len(re.findall(r"bal tool (pull|remove|update)\b", commands)),
        "bal_builds": len(re.findall(r"\bbal (build|run)\b", commands)),
        "failed_builds": sum(1 for c in calls if c.get("failed_build")),
        "library_agent_calls": sum(1 for c in calls if str(c.get("subagent_type") or "").endswith("library")),
        "get_library_calls": sum(1 for c in calls if "get_library" in (c["tool"] or "")),
        "subagent_turns": sum(1 for t in trace["turns"] if t["subagent"]),
        "task_folder_reads": sum(1 for c in calls if TASK_FOLDER.search(c["raw_input"])),
    }
