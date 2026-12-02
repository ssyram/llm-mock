// Oracle for the fuzz lane: every invalid operation must have produced its
// documented rejection AND left the FSM state untouched (the state re-reads
// after each rejection must show the same state), and the workflow must still
// have completed afterwards.
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";

function readJsonl(file) {
  return readFileSync(file, "utf8").split(/\r?\n/).filter(Boolean).map((line) => JSON.parse(line));
}

const PROBES = [
  { name: "fsm_fsm_try_transition", args: { target: "Bogus" }, expect: /"reason_code": "transition_unavailable"/ },
  { name: "fsm_fsm_try_transition", args: { target: "Review" }, expect: /"reason_code": "self_check_required"/ },
  { name: "fsm_fsm_submit_self_check", args: { target: "Bogus" }, expect: /"status": "invalid_target"/ },
  { name: "fsm_fsm_set_const_var", args: { key: "session_id" }, expect: /reserved \(intrinsic\)/ },
  { name: "fsm_fsm_set_var", args: { key: "base" }, expect: /is const and cannot be reassigned/ },
  { name: "fsm_fsm_enter", args: { name: "DoesNotExist" }, expect: /FSM skill 'DoesNotExist' not found/ },
  { name: "agent", args: { subagent_type: "bogus" }, expect: /Unknown agent type "bogus"/ },
  { name: "agent_send", args: { target: "nobody" }, expect: /No Agent named "nobody" is addressable/ },
  { name: "agent_status", args: { target: "nobody" }, expect: /No Agent named "nobody" is addressable/ },
  { name: "fsm_fsm_get_var_committed", args: { key: "missing" }, expect: /"value": null/ }
];

export function checkFuzz(runDir) {
  const failures = [];
  const ok = (name, condition, detail = "") => {
    if (!condition) failures.push(`${name}${detail ? `: ${detail}` : ""}`);
  };

  const pi = JSON.parse(readFileSync(join(runDir, "pi.json"), "utf8"));
  ok("pi exit 0", pi.status === 0, `status=${pi.status}`);
  ok("final message", readFileSync(join(runDir, "pi.stdout"), "utf8").includes("Fuzz lane complete"));

  const entries = readJsonl(join(runDir, "pi-session.jsonl"));
  const messages = entries.filter((e) => e.type === "message").map((e) => e.message);
  const calls = [];
  const receipts = new Map();
  for (const m of messages) {
    if (m.role === "assistant") {
      for (const b of m.content ?? []) if (b.type === "toolCall") calls.push({ id: b.id, name: b.name, args: b.arguments });
    } else if (m.role === "toolResult") {
      const text = typeof m.content === "string" ? m.content : (m.content ?? []).map((b) => b.text ?? "").join("\n");
      receipts.set(m.toolCallId, text);
    }
  }
  const receiptOf = (i) => receipts.get(calls[i]?.id) ?? "";

  // Walk the call list and match probes sequentially; FSM probes are each
  // followed by a state re-read that must show the state unchanged.
  const callAfter = (i) => calls[i + 1];
  let cursor = calls.findIndex((c) => c.name === "fsm_fsm_enter") + 1;
  for (const [index, probe] of PROBES.entries()) {
    const call = calls[cursor];
    ok(`probe ${index + 1} call`, call && call.name === probe.name
      && (probe.args.target === undefined || call.args.target === probe.args.target)
      && (probe.args.key === undefined || call.args.key === probe.args.key)
      && (probe.args.name === undefined || call.args.name === probe.args.name)
      && (probe.args.subagent_type === undefined || call.args.subagent_type === probe.args.subagent_type),
      `got ${call ? `${call.name} ${JSON.stringify(call.args)}` : "nothing"} at ${cursor}`);
    if (call) ok(`probe ${index + 1} rejection`, probe.expect.test(receipts.get(call.id) ?? ""), (receipts.get(call.id) ?? "").slice(0, 90));
    cursor += 1;
    const reReadsState = !["agent", "agent_send", "agent_status", "fsm_fsm_get_var_committed"].includes(probe.name);
    if (reReadsState) {
      const state = callAfter(cursor - 1);
      ok(`probe ${index + 1} state re-read`, state && state.name === "fsm_fsm_get_state", `got ${state?.name}`);
      if (state) {
        const expectState = probe.args.key === "base" ? '"base": "35"' : '"state_id": "Compute"';
        ok(`probe ${index + 1} state unchanged`, (receipts.get(state.id) ?? "").includes(expectState), (receipts.get(state.id) ?? "").slice(0, 60));
      }
      cursor += 1;
    }
  }

  // The workflow completed: transitions in the daemon history.
  const historyPath = join(runDir, "fsm-history.jsonl");
  const history = existsSync(historyPath) ? readJsonl(historyPath) : [];
  const commits = history.filter((e) => Array.isArray(e.emit) && e.emit.includes("commit") && e.emit.includes("success"))
    .filter((e) => e.agent_id === "main").map((e) => [e.content.from, e.content.to]);
  ok("fuzz lane transitions", JSON.stringify(commits) === JSON.stringify([["Compute", "Review"], ["Review", "Done"], ["Done", "_fsm_exit"]]),
    `got ${JSON.stringify(commits)}`);

  return { ok: failures.length === 0, failures, runDir, counts: { calls: calls.length } };
}
