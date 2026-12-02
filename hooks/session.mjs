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

import { lstatSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const FLAGS = ["skill", "rules", "nudged", "rulesReminded", "noBallerinaFiles"];

export function readInput() {
    try {
        return JSON.parse(readFileSync(0, "utf8"));
    } catch {
        return {};
    }
}

function stateDir(sessionId) {
    return join(tmpdir(), `ballerina-skill-${String(sessionId).replace(/[^\w-]/g, "")}`);
}

// The temp dir can be shared (Linux /tmp): trust only a directory this user owns, never a planted link.
function ownDir(path) {
    try {
        const info = lstatSync(path);
        return info.isDirectory() && (process.getuid === undefined || info.uid === process.getuid()) ? "own" : "foreign";
    } catch {
        return "absent";
    }
}

export function loadState(sessionId) {
    const dir = stateDir(sessionId);
    let names = [];
    try {
        names = ownDir(dir) === "own" ? readdirSync(dir) : [];
    } catch {
        // No state yet.
    }
    return {
        ...Object.fromEntries(FLAGS.map((flag) => [flag, names.includes(flag)])),
        reminders: names.filter((name) => name.startsWith("reminder-")).length,
    };
}

export function clearState(sessionId) {
    const dir = stateDir(sessionId);
    if (ownDir(dir) === "own") {
        rmSync(dir, { recursive: true, force: true });
    }
}

// Parallel tool calls run hooks at once: one create-only file per flag or reminder, so no write carries stale values.
export function updateState(sessionId, changes) {
    const dir = stateDir(sessionId);
    try {
        mkdirSync(dir, { mode: 0o700 });
    } catch {
        // Already there, or not ours: checked next.
    }
    if (ownDir(dir) !== "own") {
        return;
    }
    for (const [key, value] of Object.entries(changes)) {
        if (value) {
            try {
                writeFileSync(join(dir, key === "reminders" ? `reminder-${value}` : key), "", { flag: "wx" });
            } catch {
                // Already set. A hook must never block the agent.
            }
        }
    }
}

export function isBallerinaSkill(name) {
    return name === "ballerina" || String(name).endsWith(":ballerina");
}
