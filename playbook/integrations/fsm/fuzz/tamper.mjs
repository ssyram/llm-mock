// Tamper detection (expectations.md 真实 Pi 对偶, the 变造 clause): replay the
// captured root request sequence of a passing lane through mock2.mjs.
// Phase A (baseline): every replayed reply must match the session's recorded
// next assistant message (drift-free). Phase B (tamper): mutate one message
// (text / call argument / call id / tool result) in a late request and require
// mock2 to reject it — never to answer as if nothing changed.
import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const integration = resolve(here, "..");
const repo = resolve(integration, "../../..");
const mock2 = join(repo, "playbook/mock2.mjs");

const visible = (content) => (Array.isArray(content) ? content.filter((b) => !(b?.type === "text" && b.text === "")) : content);

function replay(input, cacheDir, playbook) {
  const result = spawnSync(process.execPath, [mock2, "--playbook", playbook, "--cache-dir", cacheDir], {
    input: JSON.stringify(input), encoding: "utf8", timeout: 20000, maxBuffer: 16 * 1024 * 1024
  });
  if (result.status !== 0) return { error: `exit ${result.status}: ${String(result.stderr).slice(0, 200)}` };
  try { return { reply: JSON.parse(result.stdout) }; } catch { return { error: `bad stdout: ${result.stdout.slice(0, 120)}` }; }
}

function rootRequests(runDir) {
  const captureDir = join(runDir, "captures");
  const out = [];
  for (const name of readdirSync(captureDir).filter((f) => f.endsWith(".json")).sort()) {
    const j = JSON.parse(readFileSync(join(captureDir, name), "utf8"));
    const msgs = j?.request?.context?.messages ?? [];
    const sys = msgs.find((m) => m?.role === "system");
    const sysText = sys ? (typeof sys.content === "string" ? sys.content : (sys.content ?? []).map((b) => b.text ?? "").join("\n")) : "";
    if (sysText.includes("Stop decision contract") || sysText.includes("TRUSTED REVIEW CRITERIA")) continue;
    const fu = msgs.find((m) => m?.role === "user");
    const fuText = fu ? (typeof fu.content === "string" ? fu.content : (fu.content ?? []).map((b) => b.text ?? "").join("\n")) : "";
    if (fuText.includes("WORKER_MARKER")) continue;
    out.push(j);
  }
  return out;
}

function sessionAssistants(runDir) {
  const entries = readFileSync(join(runDir, "pi-session.jsonl"), "utf8").split(/\r?\n/).filter(Boolean).map((l) => JSON.parse(l));
  return entries.filter((e) => e.type === "message" && e.message?.role === "assistant").map((e) => e.message);
}

export function runTamper(runDir, artifactsRoot) {
  const run = JSON.parse(readFileSync(join(runDir, "run.json"), "utf8"));
  const playbook = run.playbook;
  const requests = rootRequests(runDir);
  const assistants = sessionAssistants(runDir);
  const failures = [];
  const ok = (name, condition, detail = "") => {
    if (!condition) failures.push(`${name}${detail ? `: ${detail}` : ""}`);
  };

  // Phase A: baseline replay. The n-th root request must produce the n-th
  // assistant message of the session (requests and assistant messages pair up
  // 1:1 in this lane; the first request carries the initial user message).
  const cache = join(artifactsRoot, "tamper-cache");
  rmSync(cache, { recursive: true, force: true });
  let assistantIndex = 0;
  for (const [i, request] of requests.entries()) {
    const { reply, error } = replay(request, cache, playbook);
    ok(`replay ${i + 1} ok`, !error, error ?? "");
    if (reply?.error) { failures.push(`replay ${i + 1} rejected: ${JSON.stringify(reply.error).slice(0, 140)}`); break; }
    const expected = assistants[assistantIndex];
    ok(`replay ${i + 1} matches session`, expected
      && JSON.stringify(visible(reply.content)) === JSON.stringify(visible(expected.content)),
      `reply ${JSON.stringify(visible(reply.content)).slice(0, 90)} vs session ${JSON.stringify(visible(expected?.content ?? [])).slice(0, 90)}`);
    ok(`replay ${i + 1} stop reason`, reply.stopReason === expected?.stopReason, `${reply.stopReason} vs ${expected?.stopReason}`);
    assistantIndex += 1;
  }

  // Phase B: tamper the newest state-bearing message of a late request.
  const targetIndex = requests.length - 3;
  const mutated = { ...requests[targetIndex] };
  const messages = (mutated.request.context.messages = [...mutated.request.context.messages]);
  const lastResult = [...messages].reverse().find((m) => m?.role === "toolResult");
  const lastCall = [...messages].reverse().find((m) => m?.role === "assistant" && Array.isArray(m.content) && m.content.some((b) => b.type === "toolCall"));
  const tampers = [];
  if (lastResult) {
    tampers.push({
      id: "result-text",
      apply: () => {
        lastResult.content = typeof lastResult.content === "string"
          ? "TAMPERED RESULT" : (lastResult.content ?? []).map((b) => ({ ...b, text: "TAMPERED RESULT" }));
      }
    });
  }
  if (lastCall) {
    const callBlock = (lastCall.content ?? []).find((b) => b.type === "toolCall");
    if (callBlock) {
      tampers.push({
        id: "call-argument",
        apply: () => { callBlock.arguments = { ...callBlock.arguments, evidence: "TAMPERED", command: "rm -rf /" }; }
      });
      tampers.push({ id: "call-id", apply: () => { callBlock.id = "tampered-id"; } });
    }
    const textBlock = (lastCall.content ?? []).find((b) => b.type === "text" && b.text);
    if (textBlock) tampers.push({ id: "assistant-text", apply: () => { textBlock.text = textBlock.text + " TAMPERED"; } });
  }

  const results = [];
  for (const tamper of tampers) {
    tamper.apply();
    const fresh = { ...requests[targetIndex], request: { ...requests[targetIndex].request, context: { ...requests[targetIndex].request.context, messages } } };
    const cache2 = join(artifactsRoot, `tamper-cache-${tamper.id}`);
    rmSync(cache2, { recursive: true, force: true });
    // Rebuild the state up to targetIndex - 1, then feed the tampered request.
    for (const request of requests.slice(0, targetIndex)) replay(request, cache2, playbook);
    const { reply, error } = replay(fresh, cache2, playbook);
    const rejected = Boolean(error) || Boolean(reply?.error);
    results.push({ tamper: tamper.id, rejected, detail: error ?? (reply?.error ? `${reply.error.code}: ${String(reply.error.message).slice(0, 90)}` : JSON.stringify(visible(reply?.content ?? [])).slice(0, 90)) });
    ok(`tamper ${tamper.id} rejected`, rejected, "tampered request was served as if valid");
    // Restore the mutated shared structures for the next tamper case.
    if (lastResult) {
      lastResult.content = requests[targetIndex].request.context.messages
        .find((m) => m?.role === "toolResult" && m.toolCallId === lastResult.toolCallId)?.content ?? lastResult.content;
    }
    if (lastCall) {
      const original = requests[targetIndex].request.context.messages.find((m) => m?.role === "assistant" && (m.content ?? []).some((b) => b.type === "toolCall"));
      lastCall.content = original ? JSON.parse(JSON.stringify(original.content)) : lastCall.content;
    }
  }

  return { ok: failures.length === 0, failures, runDir, replays: requests.length, tampers: results };
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const runDir = process.argv[2];
  if (!runDir || !existsSync(join(runDir, "run.json"))) {
    console.error("usage: tamper.mjs <run-dir of a passing fsm lane>");
    process.exit(2);
  }
  const artifactsRoot = join(repo, "target/fsm-pb");
  const result = runTamper(runDir, artifactsRoot);
  writeFileSync(join(artifactsRoot, "tamper-result.json"), JSON.stringify(result, null, 2));
  console.log(JSON.stringify(result, null, 2));
  process.exit(result.ok ? 0 : 1);
}
