/*
 * Copyright (c) 2026, WSO2 LLC. (https://www.wso2.com).
 *
 * WSO2 LLC. licenses this file to you under the Apache License,
 * Version 2.0 (the "License"); you may not use this file except
 * in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing,
 * software distributed under the License is distributed on an
 * "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY
 * KIND, either express or implied. See the License for the
 * specific language governing permissions and limitations
 * under the License.
 */

import { join } from "node:path";
import { loadState, readInput, updateState } from "./session.mjs";

const MAX_SKILL_REMINDERS = 3;
const BAL_COMMAND = /(^|[\s;&|(])bal\s+(?!(version|help|home)\b)[a-z]/;
const REDIRECT_TO_BAL = /(>>?|\btee(\s+-a)?)\s*[^\s<>]*\.bal(?![\w.])/;
// Agents also edit .bal files from Python or Node one-liners.
const SCRIPT_WRITE = /\bopen\([^)]*,\s*["'][wa]|\.write_text\(|writeFileSync\(/;

// Quoted text becomes one word, so its spaces, separators and redirects no longer split, chain or redirect anything.
function unquote(command) {
    return command.replace(/'[^']*'|"[^"]*"/g, (quoted) => quoted.slice(1, -1).replace(/[\s;&|<>]/g, "_"));
}

function bashWritesBal(command) {
    const unquoted = unquote(command);
    const writesSegment = unquoted.split(/&&|\|\||[;|\n]/).some((segment) => {
        const words = segment.trim().split(/\s+/);
        const inPlaceEditor = words.includes("sed") || words.includes("perl");
        if (inPlaceEditor && words.some((word) => /^-[a-zA-Z]*i|^--in-place/.test(word))) {
            return words.some((word) => word.endsWith(".bal"));
        }
        return REDIRECT_TO_BAL.test(segment);
    });
    return writesSegment || (/\.bal\b/.test(command) && SCRIPT_WRITE.test(command));
}

const input = readInput();
const toolInput = input.tool_input ?? {};
const filePath = String(toolInput.file_path ?? "");
const command = String(toolInput.command ?? "");
const writesBal = ["Write", "Edit", "MultiEdit"].includes(input.tool_name) ? filePath.endsWith(".bal")
    : input.tool_name === "Bash" && bashWritesBal(command);
const plain = unquote(command);
const touchesBallerina = writesBal || (input.tool_name === "Bash" && (BAL_COMMAND.test(plain) || /\bBallerina\.toml/.test(plain)));

if (input.session_id && touchesBallerina) {
    const state = loadState(input.session_id);
    let reminder;
    let changes;
    if (!state.skill && state.reminders < MAX_SKILL_REMINDERS) {
        changes = { reminders: state.reminders + 1 };
        reminder = "This task touches Ballerina code. Load the `ballerina` skill now; it holds the Ballerina code rules.";
    } else if (state.skill && !state.rules && writesBal && !state.rulesReminded) {
        changes = { rulesReminded: true };
        const rules = join(process.env.CLAUDE_PLUGIN_ROOT ?? "", "skills", "ballerina", "code-rules.md");
        reminder = `Before writing \`.bal\` code, read the skill's code rules: ${rules}`;
    }
    if (reminder) {
        updateState(input.session_id, changes);
        process.stdout.write(JSON.stringify({
            suppressOutput: true,
            hookSpecificOutput: { hookEventName: "PreToolUse", additionalContext: reminder },
        }));
    }
}
