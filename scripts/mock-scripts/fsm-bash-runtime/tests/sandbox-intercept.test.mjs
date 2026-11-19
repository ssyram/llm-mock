import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import test from "node:test";
import { discoverBashToolName, respond } from "../scenario.mjs";

const scriptPath = resolve("scripts/mock-scripts/fsm-bash-runtime/mock.mjs");
const bashSchema = (name) => ({
  role: "system",
  toolsAdded: [{
    name,
    description: "fixture shell tool",
    parameters: { type: "object", properties: { command: { type: "string" } } },
  }],
});
const fsmSchema = {
  role: "system",
  toolsAdded: [
    { name: "mcp__fsm__fsm_enter_fsm", parameters: { type: "object", properties: { name: { type: "string" } } } },
    { name: "mcp__fsm__fsm_try_transition", parameters: { type: "object" } },
    { name: "mcp__fsm__fsm_submit_self_check", parameters: { type: "object" } },
    { name: "mcp__fsm__fsm_exit_fsm", parameters: { type: "object" } },
  ],
};
const inputFor = (messages) => ({
  api: "openai-completions",
  keyId: "fixture-no-key",
  model: "fixture-model",
  request: { context: { messages }, options: {} },
});
const opts = (toolName) => ({
  api: "openai-completions",
  model: "fixture-model",
  toolName,
  argumentsFixture: { timeout: 15000, fsmName: "cca-sandbox-inline" },
});
const callFrom = (reply) => reply.content.find((block) => block.type === "toolCall");
const assistantWith = (call) => ({ role: "assistant", content: [call] });
const toolResult = (callId, isError, text) => ({
  role: "toolResult",
  toolCallId: callId,
  isError,
  content: [{ type: "text", text: text ?? "fixture" }],
});

function withTempDir(run) {
  const cwd = mkdtempSync(join(tmpdir(), "fsmbr-sandbox-test-"));
  try {
    return run(cwd);
  } finally {
    rmSync(cwd, { recursive: true, force: true });
  }
}

test("sandbox-intercept issues enter_fsm, then allowed write, then denied write", () => {
  const base = [bashSchema("Bash"), fsmSchema, { role: "user", content: "run the sandbox intercept scenario" }];
  const toolName = "Bash";

  // Step 1: enter_fsm
  const r1 = respond({ scenario: "sandbox-intercept", messages: base, ...opts(toolName) });
  const c1 = callFrom(r1);
  assert.equal(r1.stopReason, "toolUse");
  assert.equal(c1.name, "mcp__fsm__fsm_enter_fsm");
  assert.deepEqual(c1.arguments, { name: "cca-sandbox-inline" });

  // Step 2: allowed write (after enter_fsm succeeds)
  const afterEnter = [...base, assistantWith(c1), toolResult(c1.id, false)];
  const r2 = respond({ scenario: "sandbox-intercept", messages: afterEnter, ...opts(toolName) });
  const c2 = callFrom(r2);
  assert.equal(r2.stopReason, "toolUse");
  assert.equal(c2.name, "Bash");
  assert.match(c2.arguments.command, /allowed-marker\.txt/);
  assert.match(c2.arguments.command, /SANDBOX_ALLOW_OK/);
  assert.doesNotMatch(c2.arguments.command, /srt|settings|-- -c/);

  // Step 3: denied write (after allowed write succeeds)
  const afterAllow = [...afterEnter, assistantWith(c2), toolResult(c2.id, false)];
  const r3 = respond({ scenario: "sandbox-intercept", messages: afterAllow, ...opts(toolName) });
  const c3 = callFrom(r3);
  assert.equal(r3.stopReason, "toolUse");
  assert.equal(c3.name, "Bash");
  assert.match(c3.arguments.command, /\.\.\/protected\/blocked-marker\.txt/);
  assert.match(c3.arguments.command, /SANDBOX_DENY_BLOCKED/);
  assert.doesNotMatch(c3.arguments.command, /srt|settings|-- -c/);

  // After the denied write returns an error (srt intercept), the scenario finishes.
  // The last step completed (error), so stepRespond emits "完成" with the
  // error result carried in the summary text.
  const afterDeny = [...afterAllow, assistantWith(c3), toolResult(c3.id, true, "Operation not permitted")];
  const r4 = respond({ scenario: "sandbox-intercept", messages: afterDeny, ...opts(toolName) });
  assert.equal(r4.stopReason, "stop");
  assert.match(r4.content[0].text, /isError=true/);
  assert.match(r4.content[0].text, /Operation not permitted/);
});

test("sandbox-intercept finishes early if enter_fsm is rejected", () => {
  const base = [bashSchema("Bash"), fsmSchema, { role: "user", content: "run the scenario" }];
  const r1 = respond({ scenario: "sandbox-intercept", messages: base, ...opts("Bash") });
  const c1 = callFrom(r1);
  assert.equal(c1.name, "mcp__fsm__fsm_enter_fsm");

  const afterReject = [...base, assistantWith(c1), toolResult(c1.id, true, "FSM admission denied")];
  const r2 = respond({ scenario: "sandbox-intercept", messages: afterReject, ...opts("Bash") });
  assert.equal(r2.stopReason, "stop");
  assert.match(r2.content[0].text, /rejected/i);
});

test("CLI accepts sandbox-intercept scenario and emits the enter_fsm call", () => {
  withTempDir((cwd) => {
    const reply = spawnSync(process.execPath, [
      scriptPath, "--scenario", "sandbox-intercept",
      "--tool-name", "Bash",
      "--arguments-json", JSON.stringify({ timeout: 15000, fsmName: "cca-sandbox-inline" }),
    ], {
      cwd,
      encoding: "utf8",
      input: JSON.stringify(inputFor([bashSchema("Bash"), fsmSchema, { role: "user", content: "go" }])),
      env: { PATH: process.env.PATH ?? "", HOME: cwd, TMPDIR: cwd },
    });
    assert.equal(reply.status, 0, reply.stderr);
    assert.equal(reply.stderr, "");
    const msg = JSON.parse(reply.stdout);
    const call = callFrom(msg);
    assert.equal(call.name, "mcp__fsm__fsm_enter_fsm");
    assert.deepEqual(call.arguments, { name: "cca-sandbox-inline" });
  });
});
