// Fault-injection harness: proves the playbook + oracle can DETECT a
// deviation, not just pass. Each fault copies the plugin, applies one textual
// mutation, reruns the same lane, and asserts the run FAILS (exit != 0 or the
// oracle fires). A mutation that survives green is a coverage hole.
import { spawnSync } from "node:child_process";
import { cpSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, statSync, symlinkSync, writeFileSync } from "node:fs";
import { join, dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { checkRun } from "./check-run.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const integration = resolve(here, "..");
const repo = resolve(integration, "../../..");
const PLUGIN = process.env.FSM_COMPATIBLE_PLUGIN_SOURCE ?? "/home/dev/workspace/ai-tools/pi-mono/my-plugins/fsm-compatible";

export const FAULTS = [
  {
    id: "F1-tool-surface",
    class: "M1-class: a tool missing from the model-visible surface",
    file: "src/subagents/hc-agent-tools.ts",
    find: 'pi.registerTool({\n\t\t\tname: "agent_status",',
    replace: 'pi.registerTool({\n\t\t\tname: "agent_status_x",',
    expect: "agent_status call fails (unknown tool) → playbook mismatch"
  },
  {
    id: "F2-receipt-text",
    class: "M8-class: agent-start receipt text drift",
    file: "src/subagents/hc-agent-output.ts",
    find: "`session_id: ${info.sessionId}`",
    replace: "`sid: ${info.sessionId}`",
    expect: "contains 'session_id: ses_' no longer matches → playbook mismatch"
  },
  {
    id: "F3-stop-gate-ignore-block",
    class: "M9-class: stop gate ignores the hook's block verdict",
    file: "src/gates/stop-gate.ts",
    find: "\t\t\tcontent: stopContinuationText(verdict), display: true }], continue: true };",
    replace: "\t\t\tcontent: stopContinuationText(verdict), display: true }], continue: false };",
    expect: "blocked stop becomes allowed → run ends early → oracle: missing final message/transitions"
  },
  {
    id: "F4-status-relation",
    class: "M12-class: agent_status relation column drift",
    file: "src/subagents/hc-agent-output.ts",
    find: "`relation: ${member.relation}`",
    replace: "`rel: ${member.relation}`",
    expect: "contains 'relation: child' no longer matches → playbook mismatch"
  }
];

function pluginCopy(fault) {
  const base = join(repo, "target/fsm-pb/fault-plugins");
  const dir = join(base, fault.id);
  rmSync(dir, { recursive: true, force: true });
  mkdirSync(dir, { recursive: true });
  cpSync(join(PLUGIN, "src"), join(dir, "src"), { recursive: true });
  for (const name of ["package.json", "tsconfig.json"]) {
    cpSync(join(PLUGIN, name), join(dir, name));
  }
  for (const name of ["node_modules", ".build", "vendor", "data", "skills"]) {
    const from = join(PLUGIN, name);
    if (existsSync(from)) symlinkSync(from, join(dir, name), "dir");
  }
  const file = join(dir, fault.file);
  const source = readFileSync(file, "utf8");
  if (!source.includes(fault.find)) throw new Error(`fault ${fault.id}: anchor not found in ${fault.file}`);
  writeFileSync(file, source.replace(fault.find, fault.replace));
  return dir;
}

export function runFault(fault, artifactsRootProvided) {
  const artifactsRoot = artifactsRootProvided ?? join(repo, "target/fsm-pb");
  const copy = pluginCopy(fault);
  const out = spawnSync(process.execPath, [join(integration, "runner.mjs"), "--label", `fault-${fault.id}`, "--timeout-ms", "240000"], {
    env: { ...process.env, FSM_COMPATIBLE_PLUGIN: copy },
    cwd: repo,
    encoding: "utf8",
    timeout: 300000,
    maxBuffer: 16 * 1024 * 1024
  });
  const runJsonPath = latestRun(join(artifactsRoot, `fault-${fault.id}`));
  const runJson = runJsonPath ? JSON.parse(readFileSync(join(runJsonPath, "run.json"), "utf8")) : null;
  const piStatus = runJson?.pi?.status ?? out.status;
  const oracle = runJsonPath ? checkRun(runJsonPath) : { ok: false, failures: ["no run dir"] };
  const detected = piStatus !== 0 || !oracle.ok;
  return {
    fault: fault.id,
    faultClass: fault.class,
    expected: fault.expect,
    detected,
    piStatus: piStatus ?? null,
    oracleOk: oracle.ok,
    firstFailure: oracle.failures?.[0] ?? (detected ? `(pi exit ${piStatus})` : null),
    runDir: runJsonPath
  };
}

function latestRun(root) {
  const { readdirSync: rd, statSync: st } = { readdirSync, statSync };
  const parent = dirname(root);
  const prefix = root.split("/").pop();
  if (!existsSync(parent)) return null;
  return rd(parent)
    .filter((name) => name.startsWith(`${prefix}-`))
    .map((name) => join(parent, name))
    .filter((p) => existsSync(join(p, "run.json")))
    .sort((a, b) => st(a).mtimeMs - st(b).mtimeMs)
    .at(-1) ?? null;
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const artifactsRoot = join(repo, "target/fsm-pb");
  const results = [];
  for (const fault of FAULTS) {
    console.error(`injecting ${fault.id}: ${fault.class}`);
    results.push(runFault(fault, artifactsRoot));
  }
  const summary = {
    total: results.length,
    detected: results.filter((r) => r.detected).length,
    results
  };
  writeFileSync(join(artifactsRoot, "fault-injection.json"), JSON.stringify(summary, null, 2));
  console.log(JSON.stringify(summary, null, 2));
  process.exit(summary.detected === summary.total ? 0 : 1);
}
