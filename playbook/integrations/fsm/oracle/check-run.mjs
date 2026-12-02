// End-state oracle for the FSM integration lane: reads a run directory and
// asserts the observable effects the playbook promised — the root tool-call
// sequence, the receipt shapes, the daemon-side transitions (root AND worker),
// the review verdict, the work files, and the request/capture inventory.
// A deviation at the receipt layer OR the state layer fails here.
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";

const ROOT_CALLS = [
  "fsm_fsm_enter", "bash", "fsm_fsm_try_transition", "fsm_fsm_set_const_var", "fsm_fsm_submit_self_check",
  "fsm_fsm_try_transition", "fsm_fsm_get_state", "fsm_fsm_dispatch_subagent", "agent", "agent_list",
  "agent_status", "bash", "bash", "fsm_fsm_submit_self_check", "fsm_fsm_try_transition",
  "fsm_fsm_get_var_committed", "fsm_fsm_submit_self_check", "fsm_fsm_try_transition", "agent_send"
];

function readJsonl(file) {
  return readFileSync(file, "utf8").split(/\r?\n/).filter(Boolean).map((line) => JSON.parse(line));
}

export function checkRun(runDir) {
  const failures = [];
  const ok = (name, condition, detail = "") => {
    if (!condition) failures.push(`${name}${detail ? `: ${detail}` : ""}`);
  };

  const run = JSON.parse(readFileSync(join(runDir, "run.json"), "utf8"));
  ok("runner status", run.status === "passed", run.failure?.message ?? "");
  const pi = JSON.parse(readFileSync(join(runDir, "pi.json"), "utf8"));
  ok("pi exit 0", pi.status === 0, `status=${pi.status} err=${pi.error ?? ""}`);
  const stdout = readFileSync(join(runDir, "pi.stdout"), "utf8");
  ok("final message", stdout.includes("Computed result: 42; worker product 42"), stdout.slice(0, 120));

  // 1. Root session: exact call sequence and receipt text shapes.
  const sessionFile = join(runDir, "pi-session.jsonl");
  const entries = existsSync(sessionFile) ? readJsonl(sessionFile) : [];
  const files = { piJson: existsSync(join(runDir, "pi.json")), piStdout: existsSync(join(runDir, "pi.stdout")) };
  ok("pi evidence present", files.piJson && files.piStdout, "run did not reach the Pi phase");
  const messages = entries.filter((e) => e.type === "message").map((e) => e.message);
  const calls = [];
  const receipts = new Map();
  let lastAssistant = null;
  for (const m of messages) {
    if (m.role === "assistant") {
      lastAssistant = m;
      for (const b of m.content ?? []) if (b.type === "toolCall") calls.push({ name: b.name, id: b.id, args: b.arguments });
    } else if (m.role === "toolResult" && lastAssistant) {
      const text = typeof m.content === "string" ? m.content : (m.content ?? []).map((b) => b.text ?? "").join("\n");
      receipts.set(m.toolCallId, { text, isError: m.isError === true });
    }
  }
  ok("root call sequence", JSON.stringify(calls.map((c) => c.name)) === JSON.stringify(ROOT_CALLS),
    `got ${JSON.stringify(calls.map((c) => c.name))}`);
  const receiptOf = (i) => receipts.get(calls[i]?.id)?.text ?? "";
  ok("enter receipt", /"fsm_name": "Sum42"/.test(receiptOf(0)) && /"base": "35"/.test(receiptOf(0)));
  ok("blocked probe", /"reason_code": "transition_unavailable"/.test(receiptOf(2)) && /"status": "blocked"/.test(receiptOf(2)));
  ok("const var", /"ok": true/.test(receiptOf(3)));
  ok("self-check ready", /"status": "ready"/.test(receiptOf(4)));
  ok("hard gate accept", /"current_state": "Review"/.test(receiptOf(5)) && /"status": "accept"/.test(receiptOf(5)));
  ok("dispatch ok", /"ok": true/.test(receiptOf(7)));
  ok("agent start", /session_id: ses_/.test(receiptOf(8)) && /name: worker/.test(receiptOf(8)));
  ok("roster self row", /\tself\t/.test(receiptOf(9)) && /worker/.test(receiptOf(9)));
  ok("agent status running", /name: worker/.test(receiptOf(10)) && /relation: child/.test(receiptOf(10)) && /status: running/.test(receiptOf(10)));
  ok("soft gate accept", /"current_state": "Done"/.test(receiptOf(14)) && /"status": "accept"/.test(receiptOf(14)));
  ok("finish flag committed", /"value": "yes"/.test(receiptOf(15)));
  ok("fsm exit", /"current_state": "S_default"/.test(receiptOf(17)) && /"status": "accept"/.test(receiptOf(17)));
  ok("agent_send accepted", /Accepted for/.test(receiptOf(18)));
  for (const [id, r] of receipts) ok(`receipt ${id} not error`, !r.isError);

  // 2. Stop-block: the pause's pure say was followed by a stop continuation
  // whose text is the judge's reason, and the flow continued. The block
  // reason is recorded as a custom_message entry (the provider request renders
  // it as a user message).
  const customs = entries.filter((e) => e.type === "custom_message" && e.customType === "fsm-compatible:stop");
  ok("stop blocked with judge reason", customs.length >= 1 && customs.some((e) => String(e.content).includes("still at state Compute")),
    `custom stop messages: ${customs.length}`);

  // 3. Daemon-side state: root and worker transitions in fsm-history.
  const historyPath = join(runDir, "fsm-history.jsonl");
  const history = existsSync(historyPath) ? readJsonl(historyPath) : [];
  const commits = history.filter((e) => Array.isArray(e.emit) && e.emit.includes("commit") && e.emit.includes("success"));
  const rootCommits = commits.filter((e) => e.agent_id === "main").map((e) => [e.content.from, e.content.to]);
  ok("root transitions", JSON.stringify(rootCommits) === JSON.stringify([["Compute", "Review"], ["Review", "Done"], ["Done", "_fsm_exit"]]),
    `got ${JSON.stringify(rootCommits)}`);
  const workerCommits = commits.filter((e) => e.agent_id !== "main" && String(e.agent_id).startsWith("ses_")).map((e) => [e.content.from, e.content.to]);
  ok("worker claimed dispatched FSM and finished it",
    JSON.stringify(workerCommits) === JSON.stringify([["Work", "Done"], ["Done", "_fsm_exit"]]),
    `got ${JSON.stringify(workerCommits)}`);
  const review = history.filter((e) => Array.isArray(e.emit) && e.emit.includes("review"));
  ok("soft review passed", review.length === 1 && review[0].content?.decision === "pass", JSON.stringify(review.map((e) => e.content?.decision)));

  // 4. Work files: the gated artifacts exist with exact content.
  const work = join(runDir, "project");
  ok("arithmetic.txt", existsSync(join(work, "arithmetic.txt")) && readFileSync(join(work, "arithmetic.txt"), "utf8") === "42");
  const worktreesRoot = join(work, ".opencode/worktrees");
  const worktrees = existsSync(worktreesRoot)
    ? readdirSync(worktreesRoot, { withFileTypes: true }).filter((d) => d.isDirectory()).map((d) => join(worktreesRoot, d.name))
    : [];
  ok("one worktree", worktrees.length === 1, `got ${worktrees.length}`);
  const product = worktrees.map((d) => join(d, "product.txt")).filter(existsSync);
  ok("worker product.txt", product.length === 1 && readFileSync(product[0], "utf8") === "42");
  ok("worker.sent", worktrees.some((d) => existsSync(join(d, "worker.sent"))));

  // 5. Request inventory: every family served, no mount errors in captures.
  const captureDir = join(runDir, "captures");
  const captureFiles = readdirSync(captureDir).filter((f) => f.endsWith(".json"));
  const kinds = { root: 0, worker: 0, "stop-judge": 0, "review-judge": 0 };
  for (const f of captureFiles) {
    const j = JSON.parse(readFileSync(join(captureDir, f), "utf8"));
    const msgs = j?.request?.context?.messages ?? [];
    const sys = msgs.find((m) => m?.role === "system");
    const sysText = sys ? (typeof sys.content === "string" ? sys.content : (sys.content ?? []).map((b) => b.text ?? "").join("\n")) : "";
    const fu = msgs.find((m) => m?.role === "user");
    const fuText = fu ? (typeof fu.content === "string" ? fu.content : (fu.content ?? []).map((b) => b.text ?? "").join("\n")) : "";
    if (sysText.includes("Stop decision contract")) kinds["stop-judge"] += 1;
    else if (sysText.includes("TRUSTED REVIEW CRITERIA")) kinds["review-judge"] += 1;
    else if (fuText.includes("WORKER_MARKER")) kinds.worker += 1;
    else kinds.root += 1;
  }
  ok("request families", kinds.root >= 20 && kinds.worker >= 10 && kinds["stop-judge"] >= 1 && kinds["review-judge"] >= 1, JSON.stringify(kinds));

  return { ok: failures.length === 0, failures, runDir, counts: { rootCalls: calls.length, captureFiles: captureFiles.length, kinds } };
}
