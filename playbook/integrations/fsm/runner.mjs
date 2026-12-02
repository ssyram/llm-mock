#!/usr/bin/env node
// FSM integration lane runner: real FSM daemon + real hook/client + real Pi
// with fsm-compatible, model served by mock2.mjs playbook. One heavy process
// group at a time (machine constraint).
import { spawn, spawnSync } from "node:child_process";
import { mkdirSync, existsSync, readFileSync, writeFileSync, readdirSync, statSync, rmSync, symlinkSync } from "node:fs";
import { join, resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const repo = resolve(here, "../../..");
const FSM = process.env.FSM_BIN_DIR ?? "/home/dev/workspace/ai-tools/use-fsm/target/release";
const MOCK = process.env.MOCK_SERVER_BIN ?? join(repo, "target/release/mock-llm-server");
const PLUGIN = process.env.FSM_COMPATIBLE_PLUGIN ?? "/home/dev/workspace/ai-tools/pi-mono/my-plugins/fsm-compatible";
const MOUNT = join(here, "transport/mount.mjs");
const PI_CLI = process.env.DUAL_PI ?? "/home/dev/.pi/agent/install/releases/1.5.2/node_modules/@earendil-works/pi-coding-agent/dist/cli.js";
const NODE_BIN_DIR = dirname(process.execPath);

const args = process.argv.slice(2);
const arg = (name, fallback = null) => {
  const i = args.indexOf(name);
  return i >= 0 ? args[i + 1] : fallback;
};
const flag = (name) => args.includes(name);

const shortBaseRef = { value: null, set(v) { this.value = v; }, get() { return this.value; } };

function parseArgv() {
  return {
    label: arg("--label", "probe"),
    prompt: arg("--prompt", "FSM probe: run the Sum42 workflow end to end and report the final result."),
    playbook: arg("--playbook", join(here, "fsm.md")),
    timeoutMs: Number(arg("--timeout-ms", "420000")),
    keep: flag("--keep"),
    artifactsRoot: arg("--artifacts", "/home/dev/workspace/ai-tools/mock-with-pi/target/fsm-pb")
  };
}

function isolatedEnv(runDir, extra = {}) {
  const env = {
    PATH: `${NODE_BIN_DIR}:${FSM}:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin`,
    LANG: "C.UTF-8",
    PI_OFFLINE: "1",
    HOME: join(runDir, "home"),
    TMPDIR: join(runDir, "tmp"),
    XDG_CONFIG_HOME: join(runDir, "config"),
    XDG_CACHE_HOME: join(runDir, "cache"),
    XDG_DATA_HOME: join(runDir, "data"),
    XDG_STATE_HOME: join(runDir, "state")
  };
  for (const name of ["HOME", "TMPDIR", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME"]) {
    mkdirSync(env[name], { recursive: true });
  }
  return { ...env, ...extra };
}

async function startDaemon(runDir, env) {
  // AF_UNIX sockets need short paths; the evidence tree can be deep, so the
  // daemon data dir lives under /tmp and is symlinked into the run dir.
  const fsmData = join(runDir, "fsmData");
  const shortBase = join("/tmp", `fsmpb-${Date.now().toString(36)}${process.pid.toString(36)}`);
  shortBaseRef.set(shortBase);
  mkdirSync(shortBase, { recursive: true });
  mkdirSync(fsmData, { recursive: true });
  rmSync(fsmData, { recursive: true });
  symlinkSync(shortBase, fsmData, "dir");
  const log = join(runDir, "daemon.log");
  const child = spawn(join(FSM, "mcp-server-fsm"), ["serve", "--data-dir", shortBase], {
    env, cwd: runDir, detached: true, stdio: ["ignore", "pipe", "pipe"]
  });
  const chunks = [];
  child.stdout.on("data", (c) => chunks.push(c));
  child.stderr.on("data", (c) => chunks.push(c));
  const sock = join(shortBase, "server.sock");
  const deadline = Date.now() + 60000;
  while (!existsSync(sock)) {
    if (child.exitCode !== null) {
      writeFileSync(log, Buffer.concat(chunks));
      throw new Error(`daemon exited ${child.exitCode}; see ${log}`);
    }
    if (Date.now() > deadline) {
      writeFileSync(log, Buffer.concat(chunks));
      throw new Error(`daemon socket not ready; see ${log}`);
    }
    await new Promise((r) => setTimeout(r, 100));
  }
  return { child, fsmData: shortBase, log, output: chunks };
}

function runSync(bin, argv, opts) {
  const result = spawnSync(bin, argv, { encoding: "utf8", maxBuffer: 64 * 1024 * 1024, ...opts });
  return result;
}

async function startMock(runDir, env) {
  const serverDir = join(runDir, "mock-server");
  const captureDir = join(runDir, "captures");
  mkdirSync(serverDir, { recursive: true });
  mkdirSync(captureDir, { recursive: true });
  const replyPath = join(serverDir, "bootstrap-reply.json");
  const registryPath = join(serverDir, "registry.json");
  const mountsPath = join(serverDir, "mounts.json");
  writeFileSync(replyPath, JSON.stringify({
    content: [{ type: "text", text: "bootstrap" }],
    api: "openai-completions", provider: "local", model: "bootstrap",
    usage: { input: 1, output: 1, cacheRead: 0, cacheWrite: 0, totalTokens: 2, cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0, total: 0 } },
    stopReason: "stop", timestamp: 0
  }));
  writeFileSync(registryPath, JSON.stringify({ entries: [{ keyId: "bootstrap", matcher: { type: "any" }, reply: { type: "file", path: replyPath } }] }));
  writeFileSync(mountsPath, JSON.stringify({}));
  const child = spawn(MOCK, ["--port", "0", "--registry", registryPath, "--capture-dir", captureDir, "--mounts-file", mountsPath], {
    env, cwd: runDir, detached: true, stdio: ["ignore", "pipe", "pipe"]
  });
  let output = "";
  child.stdout.on("data", (c) => { output += String(c); });
  child.stderr.on("data", (c) => { output += String(c); });
  let port;
  const deadline = Date.now() + 30000;
  for (;;) {
    const match = output.match(/listening on http:\/\/127\.0\.0\.1:(\d+)/);
    if (match) { port = Number(match[1]); break; }
    if (child.exitCode !== null) throw new Error(`mock server exited ${child.exitCode}: ${output}`);
    if (Date.now() > deadline) throw new Error(`mock server not ready: ${output}`);
    await new Promise((r) => setTimeout(r, 50));
  }
  return { child, captureDir, baseUrl: `http://127.0.0.1:${port}` };
}

function findJsonl(dir) {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) return findJsonl(path);
    return entry.name.endsWith(".jsonl") ? [path] : [];
  });
}

function quote(value) {
  return `'${String(value).replaceAll("'", "'\\''")}'`;
}

async function main() {
  const cfg = parseArgv();
  const stamp = `${Date.now().toString(36)}${process.pid.toString(36)}`;
  const runDir = join(cfg.artifactsRoot, `${cfg.label}-${stamp}`);
  mkdirSync(runDir, { recursive: true });
  const summary = { label: cfg.label, runDir, playbook: cfg.playbook, prompt: cfg.prompt, status: "running" };
  const work = join(runDir, "project");
  mkdirSync(work, { recursive: true });
  const env = isolatedEnv(runDir);

  const procs = [];
  try {
    // 1. FSM daemon (real use-fsm binaries, untouched).
    const daemon = await startDaemon(runDir, env);
    procs.push(daemon.child);
    summary.daemon = { fsmData: daemon.fsmData, pid: daemon.child.pid };
    env.FSM_DATA_DIR = daemon.fsmData;

    // 2. Register the workflows under test.
    for (const yaml of ["workflow.yaml", "worker.yaml"]) {
      const r = runSync(join(FSM, "mcp-server-fsm"), ["register-skill", join(here, yaml)], { env, cwd: work });
      writeFileSync(join(runDir, `${yaml}.registration.txt`), (r.stdout ?? "") + (r.stderr ?? ""));
      if (r.status !== 0) throw new Error(`register-skill ${yaml} exited ${r.status}`);
    }

    // 3. Mock server + playbook mount.
    env.FSMPB_ROOT_PLAYBOOK = resolve(cfg.playbook);
    const mock = await startMock(runDir, env);
    procs.push(mock.child);
    summary.mock = { baseUrl: mock.baseUrl, captureDir: mock.captureDir };
    const mountCommand = [
      process.execPath, MOUNT, "--run", runDir,
      "--cache-dir", join(runDir, "mock-cache")
    ].map(quote).join(" ");
    const reg = runSync(MOCK, ["add", mountCommand, "--name", "contract", "--server-url", mock.baseUrl], { env, cwd: runDir, encoding: "utf8", timeout: 30000 });
    writeFileSync(join(runDir, "mount-registration.txt"), (reg.stdout ?? "") + (reg.stderr ?? ""));
    if (reg.status !== 0) throw new Error(`mount registration exited ${reg.status}: ${reg.stderr}`);

    // 4. Pi agent dir: provider points at the mock.
    const agentDir = join(runDir, "pi-agent");
    mkdirSync(agentDir, { recursive: true });
    writeFileSync(join(agentDir, "models.json"), JSON.stringify({
      providers: {
        contract: {
          baseUrl: `${mock.baseUrl}/contract/v1`,
          api: "openai-completions",
          apiKey: "contract",
          models: [{ id: "mock-m", name: "Mock", reasoning: false, contextWindow: 100000, maxTokens: 4096 }]
        }
      }
    }));

    // 5. fsm-compatible plugin config (env override wins over plugin dir file).
    const pluginConfig = join(runDir, "plugin-config.json");
    writeFileSync(pluginConfig, JSON.stringify({
      dataDir: daemon.fsmData,
      clientCommand: join(FSM, "mcp-server-fsm-client"),
      clientArgs: [],
      hookCommand: join(FSM, "mcp-server-fsm-hook"),
      cwd: work,
      capacity: 8,
      timeoutMs: 120000,
      modelSource: {},
      allowedAgentNames: ["general", "explore"],
      maxDepth: 3
    }, null, 2));

    // 6. Run Pi end to end with the plugin loaded.
    const sessionDir = join(runDir, "pi-sessions");
    mkdirSync(sessionDir, { recursive: true });
    const piEnv = {
      ...env,
      PI_CODING_AGENT_DIR: agentDir,
      FSM_COMPATIBLE_CONFIG: pluginConfig,
      FSM_COMPATIBLE_CLIENT: join(FSM, "mcp-server-fsm-client"),
      FSM_COMPATIBLE_HOOK: join(FSM, "mcp-server-fsm-hook"),
      FSM_DATA_DIR: daemon.fsmData,
      FSM_DUAL_DAEMON_LOG: join(runDir, "daemon-calls.jsonl")
    };
    const piArgs = [
      "--print", "--offline", "--approve", "--no-extensions", "--no-skills",
      "--no-prompt-templates", "--no-themes", "--no-context-files", "--no-mcp",
      "--thinking", "off", "--model", "contract/mock-m",
      "--session-dir", sessionDir,
      "-e", join(PLUGIN, "src/index.ts"),
      cfg.prompt
    ];
    const piStarted = Date.now();
    const pi = runSync(process.execPath, [PI_CLI, ...piArgs], { cwd: work, env: piEnv, encoding: "utf8", timeout: cfg.timeoutMs, maxBuffer: 16 * 1024 * 1024 });
    const piVersion = runSync(process.execPath, [PI_CLI, "--version"], { env: piEnv, encoding: "utf8", timeout: 30000 });
    summary.piVersion = (piVersion.stdout ?? "").trim();
    const piDuration = Date.now() - piStarted;
    writeFileSync(join(runDir, "pi.stdout"), pi.stdout ?? "");
    writeFileSync(join(runDir, "pi.stderr"), pi.stderr ?? "");
    writeFileSync(join(runDir, "pi.json"), JSON.stringify({ status: pi.status, signal: pi.signal, error: pi.error?.message ?? null, argv: ["pi", ...piArgs], durationMs: piDuration }, null, 2));
    summary.pi = { status: pi.status, signal: pi.signal, error: pi.error?.message ?? null, durationMs: piDuration };

    // 7. Evidence: session JSONL, captures, FSM store, work files.
    const sessions = findJsonl(sessionDir).sort((a, b) => statSync(a).mtimeMs - statSync(b).mtimeMs);
    if (sessions.length) writeFileSync(join(runDir, "pi-session.jsonl"), readFileSync(sessions[sessions.length - 1], "utf8"));
    summary.sessionFile = sessions.at(-1) ?? null;
    const history = runSync(join(FSM, "mcp-server-fsm"), ["store", "history"], { env, cwd: work });
    if (history.status === 0) writeFileSync(join(runDir, "fsm-history.jsonl"), history.stdout);
    else writeFileSync(join(runDir, "fsm-history.err"), history.stderr ?? "");
    const skills = runSync(join(FSM, "mcp-server-fsm"), ["store", "skills"], { env, cwd: work });
    if (skills.status === 0) writeFileSync(join(runDir, "fsm-skills.txt"), skills.stdout);
    const workFiles = readdirSync(work).sort();
    summary.workFiles = workFiles;
    summary.status = "passed";
  } catch (error) {
    summary.status = "failed";
    summary.failure = { name: error.name, message: error.message };
  } finally {
    for (const child of procs) {
      try { process.kill(-child.pid, "SIGTERM"); } catch { /* already gone */ }
    }
    try { rmSync(join(runDir, "fsmData"), { recursive: true, force: true }); } catch { /* symlink */ }
    if (!cfg.keep) {
      try { rmSync(shortBaseRef.get() ?? "", { recursive: true, force: true }); } catch { /* gone */ }
    }
    writeFileSync(join(runDir, "run.json"), JSON.stringify(summary, null, 2));
  }
  console.log(JSON.stringify(summary, null, 2));
  process.exit(summary.status === "passed" && summary.pi?.status === 0 ? 0 : 1);
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
