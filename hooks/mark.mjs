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

import { isBallerinaSkill, readInput, updateState } from "./session.mjs";

// Only a whole read counts: no pipe into head, grep or the like, and no redirect or here-string into the file.
const READS_ALL_RULES = /^\s*(cat|less|more|nl)\s(?![^#>]*<<)[^#>|]*ballerina\/code-rules\.md\b[^|]*$/;

const input = readInput();
const toolInput = input.tool_input ?? {};
if (input.session_id) {
    const changes = {};
    if (input.tool_name === "Skill" && isBallerinaSkill(toolInput.skill ?? toolInput.name)) {
        changes.skill = true;
    }
    const path = (toolInput.file_path ?? "").replace(/\\/g, "/");
    const command = (toolInput.command ?? "").replace(/\\/g, "/");
    const wholeRead = toolInput.offset === undefined && toolInput.limit === undefined;
    if ((/ballerina\/code-rules\.md\b/.test(path) && wholeRead)
        || command.split(/&&|\|\||[;\n]/).some((segment) => READS_ALL_RULES.test(segment))) {
        changes.rules = true;
    }
    if (Object.keys(changes).length > 0) {
        updateState(input.session_id, changes);
    }
}
