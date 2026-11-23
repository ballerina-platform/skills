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
"""Turn a run's timestamped stream events into a trace: turns, tool calls with durations, tokens per turn."""
import json, re

FAILED_BUILD = "compilation contains errors"


def summarise_input(name, data):
    if not isinstance(data, dict):
        return str(data)[:160]
    for key in ("command", "file_path", "pattern", "skill", "description", "prompt", "url"):
        if data.get(key):
            return f"{key}: {str(data[key])[:160]}"
    return json.dumps(data)[:160]


def build(events):
    turns, calls, open_calls = [], [], {}
    for item in events:
        t, event = item["t"], item["e"]
        kind = event.get("type")
        parent = event.get("parent_tool_use_id")
        message = event.get("message") if isinstance(event.get("message"), dict) else {}
        content = message.get("content") if isinstance(message.get("content"), list) else []
        if kind == "assistant":
            usage = message.get("usage") or {}
            turns.append({"turn": len(turns) + 1, "t": t, "subagent": bool(parent),
                          "input_tokens": usage.get("input_tokens", 0),
                          "cache_creation_tokens": usage.get("cache_creation_input_tokens", 0),
                          "cache_read_tokens": usage.get("cache_read_input_tokens", 0),
                          "output_tokens": usage.get("output_tokens", 0),
                          "text": " ".join(p.get("text", "") for p in content if p.get("type") == "text")[:400]})
            for part in content:
                if part.get("type") == "tool_use":
                    call = {"id": part.get("id"), "turn": len(turns), "start": t, "tool": part.get("name"),
                            "subagent": bool(parent), "input": summarise_input(part.get("name"), part.get("input")),
                            "subagent_type": (part.get("input") or {}).get("subagent_type") if isinstance(part.get("input"), dict) else None,
                            "end": None, "duration": None, "output_bytes": None, "error": None}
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
    """Counts the report uses: lookups, builds, failed builds, bal tool writes."""
    commands = [c["input"] for c in trace["tool_calls"] if c["tool"] == "Bash"]
    joined = "\n".join(commands)
    return {
        "tool_calls": len(trace["tool_calls"]),
        "discover_calls": len(re.findall(r"(^|[\s;&|(:])bal discover\b", joined, re.M)),
        "bal_tool_writes": len(re.findall(r"bal tool (pull|remove|update)\b", joined)),
        "bal_builds": len(re.findall(r"\bbal (build|run)\b", joined)),
        "failed_builds": sum(1 for c in trace["tool_calls"] if c.get("failed_build")),
        "library_agent_calls": sum(1 for c in trace["tool_calls"] if str(c.get("subagent_type") or "").endswith("library")),
        "get_library_calls": sum(1 for c in trace["tool_calls"] if "get_library" in (c["tool"] or "")),
        "subagent_turns": sum(1 for t in trace["turns"] if t["subagent"]),
        "task_folder_reads": sum(1 for c in trace["tool_calls"] if "benchmark/tasks" in str(c["input"])),
    }
