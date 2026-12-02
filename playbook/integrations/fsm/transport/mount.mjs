import { readFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const integration = resolve(here, "..");
const args = process.argv.slice(2);
const arg = (name) => {
  const i = args.indexOf(name);
  return i >= 0 ? args[i + 1] : null;
};
const runDir = arg("--run");
const cacheDir = arg("--cache-dir") ?? resolve(runDir, "mock-cache");

// Mount command for mock-llm-server: stdin request JSON → route to one
// playbook → mock2.mjs → stdout reply. Routing is a deterministic function of
// the request: judge sessions by their system prompts, the worker child by
// its first user marker, everything else is the root session (the runner may
// override which playbook serves the root via FSMPB_ROOT_PLAYBOOK, e.g. the
// fuzz lane). Title generation is host-internal and gets a fixed reply
// without a playbook.
const rootPlaybook = process.env.FSMPB_ROOT_PLAYBOOK ?? resolve(integration, "fsm.md");
function route(request) {
  const messages = request?.request?.context?.messages ?? [];
  const textOf = (m) => typeof m?.content === "string" ? m.content
    : (m?.content ?? []).map((b) => b?.text ?? "").join("\n");
  const system = messages.find((m) => m?.role === "system");
  const systemText = system ? textOf(system) : "";
  if (systemText.includes("Stop decision contract")) return { playbook: "judge.md" };
  if (systemText.includes("TRUSTED REVIEW CRITERIA")) return { playbook: "judge.md" };
  if (/title generator/i.test(systemText.slice(0, 300))) {
    return { fixed: { content: [{ type: "text", text: "FSM integration session" }], stopReason: "stop" } };
  }
  const firstUser = messages.find((m) => m?.role === "user");
  if (firstUser && textOf(firstUser).includes("WORKER_MARKER")) return { playbook: "worker.md" };
  return { playbook: rootPlaybook };
}

try {
  if (!runDir) throw new Error("usage: mount.mjs --run DIR [--cache-dir DIR]");
  const input = JSON.parse(readFileSync(0, "utf8"));
  const target = route(input);
  if (target.fixed) {
    process.stdout.write(JSON.stringify(target.fixed));
    process.exit(0);
  }
  const mock2 = resolve(here, "../../../mock2.mjs");
  const playbook = target.playbook.startsWith("/") ? target.playbook : resolve(integration, target.playbook);
  const result = spawnSync(process.execPath, [mock2, "--playbook", playbook, "--cache-dir", cacheDir], {
    input: JSON.stringify(input),
    env: { ...process.env },
    encoding: "utf8",
    timeout: 30000,
    maxBuffer: 16 * 1024 * 1024
  });
  if (result.error || result.status !== 0) {
    throw new Error(`playback failed (${target.playbook}): ${result.error?.message ?? result.stderr}`);
  }
  process.stdout.write(result.stdout);
} catch (error) {
  process.stdout.write(JSON.stringify({ error: { status: 422, code: "fsm_mount_error", message: error.message } }));
}
