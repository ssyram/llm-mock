import test from "node:test";
import assert from "node:assert/strict";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "../..");
const artifact = join(root, "target/test-artifacts", `judge-envelope-${Date.now()}-${process.pid}`);
const mock = join(root, "playbook/mock2.mjs");
const judge = `node ${JSON.stringify(join(here, "fixtures/capture-judge.mjs"))}`;
const program = `node ${JSON.stringify(join(here, "fixtures/capture-program.mjs"))}`;
const block = (kind, ...lines) => [`\`\`\`${kind}`, ...lines, "```"].join("\n");
const judgeCase = `- judge: '${judge}'`;

function invoke(playbooks, messages, name, context = {}, cacheDir = null) {
  const judgePath = join(artifact, `${name}-judge.jsonl`);
  const programPath = join(artifact, `${name}-program.jsonl`);
  const input = { api: "openai-completions", model: "mock", request: { compaction: "marker", context: { ...context, messages } } };
  const args = playbooks.flatMap((path) => ["--playbook", path]);
  const cacheArgs = cacheDir ? ["--cache-dir", cacheDir] : ["--no-cache"];
  const result = spawnSync(process.execPath, [mock, ...cacheArgs, ...args], {
    input: JSON.stringify(input), encoding: "utf8", timeout: 15000,
    env: { ...process.env, PLAYBOOK_JUDGE_CAPTURE: judgePath, PLAYBOOK_PROGRAM_CAPTURE: programPath },
  });
  assert.equal(result.status, 0, result.stderr);
  const output = JSON.parse(result.stdout);
  return { output, judgePath, programPath };
}

function envelopes(path) {
  return readFileSync(path, "utf8").trim().split("\n").map((line) => JSON.parse(line));
}

test("judge receives the real subject and only the current visible replay prefix", () => {
  mkdirSync(artifact, { recursive: true });
  const path = join(artifact, "subjects.md");
  writeFileSync(path, [
    block("user", judgeCase),
    block("match system", judgeCase),
    block("match compaction", judgeCase),
    block("segment", `command: '${program}'`, "cases:", `  ${judgeCase}`),
    block("say", "hello"),
    block("call bash", "command: echo ok"),
    block("toolResult", judgeCase),
    block("say", "done"),
    block("user", "- any: true"),
    block("say", "finished"),
  ].join("\n\n"));
  const user = { role: "user", content: [{ type: "text", text: "begin" }], tag: "raw-user" };
  const context = { system: "system-policy" };
  const first = invoke([path], [user], "first", context).output;
  const call = first.content.find((item) => item.type === "toolCall");
  assert.ok(call);
  const tool = { role: "toolResult", toolCallId: call.id, toolName: "bash", content: [{ type: "text", text: "actual result" }], isError: false };
  const prior = [user, { role: "assistant", content: first.content }, tool];
  const second = invoke([path], prior, "second", context).output;
  const messages = [...prior, { role: "assistant", content: second.content }, { role: "user", content: "future-secret" }];
  const replay = invoke([path], messages, "replay", context);
  assert.equal(replay.output.content[0].text, "finished");
  const records = envelopes(replay.judgePath);
  assert.deepEqual(records.map((entry) => entry.location.kind), ["user", "matchSystem", "matchCompaction", "segment", "toolResult"]);
  assert.deepEqual(records[0].message, user);
  assert.equal(records[1].message, "system-policy");
  assert.equal(JSON.parse(records[2].message).compaction, "marker");
  assert.equal(JSON.parse(records[2].message).messages, 1);
  assert.equal(records[3].message, "program-result");
  assert.deepEqual(records[4].message, tool);
  for (const record of records.slice(0, 4)) assert.deepEqual(record.context.messages, messages.slice(0, 1));
  assert.deepEqual(records[4].context.messages, messages.slice(0, 3));
  assert.ok(!JSON.stringify(records).includes("future-secret"));
  const external = envelopes(replay.programPath);
  assert.deepEqual(external[0].context.messages, messages.slice(0, 1));
});

test("entry selector judges receive their subjects and the current user prefix", () => {
  mkdirSync(artifact, { recursive: true });
  const path = join(artifact, "entry-subjects.md");
  writeFileSync(path, [block("match system", judgeCase), block("match compaction", judgeCase),
    block("user", judgeCase), block("say", "selected")].join("\n\n"));
  const user = { role: "user", content: "begin", tag: "entry" };
  const result = invoke([path], [user], "entry-subjects", { system: "entry-policy" });
  assert.equal(result.output.content[0].text, "selected");
  const records = envelopes(result.judgePath);
  assert.deepEqual(records.map((entry) => entry.location.kind), ["matchSystem", "matchCompaction", "user"]);
  assert.equal(records[0].message, "entry-policy");
  assert.equal(JSON.parse(records[1].message).compaction, "marker");
  assert.deepEqual(records[2].message, user);
  for (const record of records) assert.deepEqual(record.context.messages, [user]);
});

test("tool-result judge after a cache hit receives the new raw message and visible prefix", () => {
  mkdirSync(artifact, { recursive: true });
  const path = join(artifact, "cached-tool.md");
  const cacheDir = join(artifact, "cached-tool-store");
  writeFileSync(path, [block("user", judgeCase), block("call bash", "command: echo ok"),
    block("toolResult", judgeCase), block("say", "done")].join("\n\n"));
  const user = { role: "user", content: "begin" };
  const first = invoke([path], [user], "cache-first", {}, cacheDir).output;
  const call = first.content.find((item) => item.type === "toolCall");
  const tool = { role: "toolResult", toolCallId: call.id, toolName: "bash", content: [{ text: "actual" }] };
  const messages = [user, { role: "assistant", content: first.content }, tool];
  const second = invoke([path], messages, "cache-second", {}, cacheDir);
  assert.equal(second.output.content[0].text, "done");
  const records = envelopes(second.judgePath);
  assert.deepEqual(records.map((entry) => entry.location.kind), ["toolResult"], "entry judge must not be rerun after a hit");
  assert.deepEqual(records[0].message, tool);
  assert.deepEqual(records[0].context.messages, messages);
});

test("entry selector judge faults are errors, not a reason to fall through to another root", () => {
  mkdirSync(artifact, { recursive: true });
  const bad = join(artifact, "bad-entry.md");
  const fallback = join(artifact, "fallback-entry.md");
  writeFileSync(bad, [block("match system", "- judge: 'exit 3'"), block("user", "- any: true"), block("say", "wrong")].join("\n\n"));
  writeFileSync(fallback, [block("user", "- any: true"), block("say", "fallback")].join("\n\n"));
  const result = invoke([bad, fallback], [{ role: "user", content: "begin" }], "entry-fault", { system: "policy" }).output;
  assert.equal(result.error?.code, "playbook_judge_error");
});
