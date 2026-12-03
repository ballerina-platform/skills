#!/usr/bin/env python3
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
"""A stand-in for the claude CLI in tests. The prompt picks the behaviour:
MODE:<pass|void|silent|background|ratelimit|overloaded|offline|subscription|managed> (managed: the ballerina plugin loads
without --plugin-dir, like an organisation-managed one)."""
import json, os, subprocess, sys, time

args = sys.argv[1:]
prompt = args[args.index("-p") + 1]
plugin = args[args.index("--plugin-dir") + 1] if "--plugin-dir" in args else ""
mode = prompt.split("MODE:", 1)[1].split()[0] if "MODE:" in prompt else "pass"


def emit(event):
    print(json.dumps(event), flush=True)


emit({"type": "system", "subtype": "init", "model": "fake-model",
      "plugins": [{"name": "ballerina"}] if plugin or mode == "managed" else [],
      "apiKeySource": "none" if mode == "subscription" else "ANTHROPIC_API_KEY"})
if mode == "silent":
    time.sleep(30)
if mode != "void":
    emit({"type": "assistant", "message": {"id": "m1", "content": [{"type": "tool_use", "id": "t1", "name": "Skill",
                                                                     "input": {"skill": "ballerina:ballerina"}}]}})
    emit({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1",
                                                    "content": f"Base directory for this skill: {plugin}/skills/ballerina"}]}})
emit({"type": "assistant", "message": {"id": "m2", "content": [{"type": "text", "text": "key " + os.environ.get("ANTHROPIC_API_KEY", "")}]}})
answer = "`main.bal`\n```ballerina\nfinal http:Client inventoryClient = check new (inventoryUrl, httpVersion = http:HTTP_1_1);\n```\n"
answer += f"\nplugin-dir {'present' if plugin else 'absent'}\n"
if mode == "background":
    service = subprocess.Popen(["sh", "-c", f"sleep 300; : {os.getcwd()}"], start_new_session=True,
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    answer += f"\npid {service.pid}\n"
if mode == "ratelimit":
    emit({"type": "result", "is_error": True, "api_error_status": 429, "result": "rate limit"})
elif mode == "offline":
    emit({"type": "result", "is_error": True, "result": "API Error: Unable to connect to API (ConnectionRefused)"})
elif mode == "overloaded":
    emit({"type": "result", "is_error": True, "api_error_status": 529, "result": "Overloaded"})
else:
    emit({"type": "result", "is_error": False, "result": answer, "total_cost_usd": 0.01, "num_turns": 2,
          "usage": {"input_tokens": 3, "output_tokens": 4}})
