import test from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, readdirSync, readFileSync, rmSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { checkRun } from "../oracle/check-run.mjs";
import { checkFuzz } from "../oracle/check-fuzz.mjs";
import { runTamper } from "../fuzz/tamper.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const integration = resolve(here, "..");
const repo = resolve(integration, "../../..");
const artifactsRoot = join(repo, "target/fsm-pb");
mkdirSync(artifactsRoot, { recursive: true });

function runLane(label, extraArgs = []) {
  const result = spawnSync(process.execPath, [join(integration, "runner.mjs"), "--label", label, "--timeout-ms", "240000", ...extraArgs], {
    cwd: repo, encoding: "utf8", timeout: 300000, maxBuffer: 16 * 1024 * 1024
  });
  assert.equal(result.status, 0, `lane ${label} runner failed:\n${result.stdout}\n${result.stderr}`);
  const dirs = readdirSync(artifactsRoot).filter((n) => n.startsWith(`${label}-`)).sort();
  const runDir = join(artifactsRoot, dirs.at(-1));
  assert.ok(existsSync(join(runDir, "run.json")), `lane ${label} produced no run dir`);
  return runDir;
}

function cleanup(runDir) {
  rmSync(runDir, { recursive: true, force: true });
}

test("fsm integration lane: human-readable playbook drives Pi + fsm-compatible end to end on the real daemon", () => {
  const runDir = runLane("test-fsm-main");
  try {
    const result = checkRun(runDir);
    assert.deepEqual(result.failures, [], `oracle failures in ${runDir}`);
    assert.equal(result.counts.rootCalls, 19);
  } finally { cleanup(runDir); }
});

test("fsm integration lane replays identically a second time (replay-twice discipline)", () => {
  const runDir = runLane("test-fsm-repeat");
  try {
    const result = checkRun(runDir);
    assert.deepEqual(result.failures, [], `oracle failures in ${runDir}`);
  } finally { cleanup(runDir); }
});

test("fuzz lane: invalid operations are rejected with documented shapes and no state drift", () => {
  const runDir = runLane("test-fsm-fuzz", ["--playbook", join(integration, "fuzz/fuzz.md"),
    "--prompt", "Fuzz the Sum42 workflow: probe every invalid operation, then complete it."]);
  try {
    const result = checkFuzz(runDir);
    assert.deepEqual(result.failures, [], `fuzz oracle failures in ${runDir}`);
    assert.ok(result.counts.calls >= 26, `expected the full probe set, got ${result.counts.calls}`);
  } finally { cleanup(runDir); }
});

test("tamper: captured requests replay drift-free and mutated requests are rejected", () => {
  const runDir = runLane("test-fsm-tamper-src");
  try {
    const result = runTamper(runDir, artifactsRoot);
    assert.deepEqual(result.failures, [], `tamper failures in ${runDir}`);
    assert.ok(result.tampers.length >= 4 && result.tampers.every((t) => t.rejected), "every tamper class must be rejected");
    assert.ok(result.replays >= 20, `expected the full request set, got ${result.replays}`);
    rmSync(join(artifactsRoot, "tamper-cache"), { recursive: true, force: true });
    for (const name of readdirSync(artifactsRoot).filter((n) => n.startsWith("tamper-cache-"))) {
      rmSync(join(artifactsRoot, name), { recursive: true, force: true });
    }
  } finally { cleanup(runDir); }
});
