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

import assert from "node:assert/strict";
import { execFile, spawnSync } from "node:child_process";
import { copyFileSync, mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { createServer } from "node:http";
import { join } from "node:path";
import { before, test } from "node:test";
import { fileURLToPath } from "node:url";

const LOOKUP = fileURLToPath(new URL("../skills/ballerina/scripts/lookup.mjs", import.meta.url));
let skillDir, balHome;

function write(path, text) {
    mkdirSync(join(path, ".."), { recursive: true });
    writeFileSync(path, text);
}

function example(slug, code, description, body, base = slug.replaceAll("-", "_")) {
    write(join(balHome, "examples", slug, `${base}.bal`), code);
    write(join(balHome, "examples", slug, `${base}.metatags`), `description: This BBE demonstrates ${description}.\nkeywords: ballerina, bbe\n`);
    write(join(balHome, "examples", slug, `${base}.md`), `# ${slug}\n\n${body}\n\n::: code ${base}.bal :::\n`);
}

before(() => {
    const root = mkdtempSync(join(tmpdir(), "bal-lookup-"));
    skillDir = join(root, "skill");
    balHome = join(root, "ballerina-2201.14.0");
    mkdirSync(join(skillDir, "scripts"), { recursive: true });
    copyFileSync(LOOKUP, join(skillDir, "scripts", "lookup.mjs"));
    write(join(skillDir, "SKILL.md"), "# Ballerina\n\n## Running\n\nRun the program with bal run.\n");
    write(join(skillDir, "troubleshooting", "packages.md"),
        "# Packages\n\n## Clear the cache\n\nRemove the folder.\n\n```bash\n# Wipe the entire local package cache\nrm -rf cache\n```\n");
    write(join(skillDir, "troubleshooting", "compiler.md"), "# Compiler\n\n## Common errors\n\n| `invalid record constructor: duplicate key 'X'` | Use the let form |\n");
    example("xmlns-declarations", "xmlns \"http://example.com\" as eg;\n", "xmlns declarations", "Bind a prefix to a namespace URL.");
    example("records", "type Person record {| string name; |};\n", "records", "A record has named fields.");
    example("strings", "string csv = string:'join(\",\", \"a\", \"b\");\n", "string functions", "Strings are immutable.");
    example("grpc-service-headers", "service \"Greeter\" on new grpc:Listener(9090) {}\n", "a gRPC service that reads headers",
        "Headers travel with each call.", "grpc_simple_with_headers_service");
});

function lookupWith(env, ...args) {
    const result = spawnSync(process.execPath, [join(skillDir, "scripts", "lookup.mjs"), ...args],
        { encoding: "utf8", env: { ...process.env, BAL_LOOKUP_HOME: balHome, ...env } });
    return { code: result.status, out: result.stdout, err: result.stderr };
}

function lookup(...args) {
    return lookupWith({}, ...args);
}

function examplesPart(out) {
    return out.split("== examples")[1];
}

test("finds the skill section that names an error, with its line", () => {
    const { code, out } = lookup("duplicate", "key");
    assert.equal(code, 0);
    assert.match(out, /troubleshooting\/compiler\.md:5 {2}\[Common errors\]/);
});

test("finds an example through its explanation text, not only its title", () => {
    const { out } = lookup("namespace");
    assert.match(out.split("== examples")[1], /^xmlns-declarations: xmlns declarations\.$/m);
});

test("a multi-word query needs two matching words", () => {
    const { out } = lookup("records", "kafka");
    assert.doesNotMatch(out.split("== examples")[1], /records:/);
});

test("prints one example's code, and its notes without the page directives", () => {
    assert.equal(lookup("example", "records").out, "type Person record {| string name; |};\n");
    const explained = lookup("example", "records", "--explain").out;
    assert.match(explained, /A record has named fields\./);
    assert.doesNotMatch(explained, /:::/);
});

test("usage errors exit non-zero", () => {
    assert.equal(lookup().code, 2);
    assert.equal(lookup("example").code, 2);
});

test("finds and prints an example whose files are not named after its folder", () => {
    assert.match(examplesPart(lookup("grpc", "headers").out), /^grpc-service-headers: /m);
    assert.match(lookup("example", "grpc-service-headers").out, /grpc:Listener/);
});

test("searches example code, so an API name finds its example", () => {
    assert.match(examplesPart(lookup("join").out), /^strings: /m);
});

test("ignores stop words", () => {
    assert.match(examplesPart(lookup("how", "to", "use", "records").out), /^records: /m);
});

test("leaves SKILL.md out of the results: it is already loaded", () => {
    assert.doesNotMatch(lookup("program", "run").out, /SKILL\.md/);
});

test("a missing example with no local Ballerina and no network fails in one line", () => {
    const { code, err } = lookupWith({ BAL_LOOKUP_HOME: join(skillDir, "missing"), BAL_LOOKUP_REPO: "http://127.0.0.1:9/x" }, "example", "records");
    assert.equal(code, 1);
    assert.equal(err.trim().split("\n").length, 1);
});

test("an example with a file that fails to download fails instead of printing part of it", async () => {
    const server = createServer((request, response) => {
        if (request.url.startsWith("/x/contents/")) {
            response.end(JSON.stringify([{ name: "a.bal" }, { name: "b.bal" }]));
        } else {
            response.statusCode = request.url.endsWith("/b.bal") ? 503 : 200;
            response.end("// part of the example\n");
        }
    });
    await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
    const env = { ...process.env, BAL_LOOKUP_HOME: join(skillDir, "missing"), BAL_LOOKUP_REPO: `http://127.0.0.1:${server.address().port}/x` };
    const result = await new Promise((resolve) => execFile(process.execPath, [join(skillDir, "scripts", "lookup.mjs"), "example", "records"],
        { env }, (error, stdout) => resolve({ code: error?.code ?? 0, stdout })));
    server.close();
    assert.equal(result.code, 1);
    assert.equal(result.stdout, "");
});

async function lookupAgainst(handler, env, ...args) {
    const server = createServer(handler);
    await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
    const fullEnv = { ...process.env, BAL_LOOKUP_REPO: `http://127.0.0.1:${server.address().port}/x`, ...env };
    const result = await new Promise((resolve) => execFile(process.execPath, [join(skillDir, "scripts", "lookup.mjs"), ...args],
        { env: fullEnv }, (error, stdout, stderr) => resolve({ code: error?.code ?? 0, out: stdout, err: stderr })));
    server.close();
    return result;
}

test("a failed example listing is reported as a download failure, not a missing example", async () => {
    const result = await lookupAgainst((request, response) => {
        response.statusCode = 403;
        response.end("rate limited");
    }, { BAL_LOOKUP_HOME: join(skillDir, "missing") }, "example", "records");
    assert.equal(result.code, 1);
    assert.match(result.err, /couldn't be downloaded/);
});

test("an example missing from the version tag is taken from master", async () => {
    const result = await lookupAgainst((request, response) => {
        if (request.url.includes("/contents/")) {
            response.statusCode = request.url.endsWith("ref=master") ? 200 : 404;
            response.end(JSON.stringify([{ name: "a.bal" }]));
        } else {
            response.end(request.url.includes("/master/") ? "// from master\n" : "// wrong ref\n");
        }
    }, { BAL_LOOKUP_HOME: balHome }, "example", "kafka-consumer");
    assert.equal(result.code, 0);
    assert.match(result.out, /from master/);
});

test("a comment inside a code block is not taken for a section heading", () => {
    const { out } = lookup("wipe", "cache");
    assert.match(out, /troubleshooting\/packages\.md:8 {2}\[Clear the cache\]/);
});

test("without local examples, the download still uses the installed version", async () => {
    const refs = [];
    const result = await lookupAgainst((request, response) => {
        if (request.url.includes("/contents/")) {
            refs.push(new URL(request.url, "http://x").searchParams.get("ref"));
            response.end(JSON.stringify([{ name: "a.bal" }]));
        } else {
            response.end("// example\n");
        }
    }, { BAL_LOOKUP_HOME: join(skillDir, "ballerina-2201.13.0") }, "example", "kafka-consumer");
    assert.equal(result.code, 0);
    assert.deepEqual(refs, ["v2201.13.0"]);
});

test("an HTTP error from the example index is reported with its status, not as no network", async () => {
    const result = await lookupAgainst((request, response) => {
        response.statusCode = 503;
        response.end("unavailable");
    }, { BAL_LOOKUP_HOME: join(skillDir, "missing") }, "records");
    assert.match(examplesPart(result.out), /HTTP 503/);
});

test("a search that starts with the word example still searches", () => {
    const { code, out } = lookup("example", "records", "fields");
    assert.equal(code, 0);
    assert.match(out, /== this skill/);
});

test("--explain before the slug still prints that example", () => {
    const { code, out } = lookup("example", "--explain", "records");
    assert.equal(code, 0);
    assert.match(out, /type Person record/);
});

