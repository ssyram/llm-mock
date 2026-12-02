import { readFileSync } from "node:fs";

// Judge step program: deterministic function of the transcript prefix.
// Two judge kinds reach this program:
// - stop judge: system prompt contains "Stop decision contract" and an
//   "Authoritative Stop facts" JSON line; verdict via StructuredOutput
//   {action, reason}.
// - soft reviewer: system prompt contains "TRUSTED REVIEW CRITERIA"; the
//   program first reads the review artifact named in the evidence, then
//   verdicts on its ACTUAL content via StructuredOutput
//   {checks, overall_passed, blocking_issues, summary}.

const envelope = JSON.parse(readFileSync(0, "utf8"));
const transcript = JSON.parse(readFileSync(envelope.transcript, "utf8"));
const messages = transcript?.request?.context?.messages ?? [];
const pointer = envelope.pointer ?? 0;

const isAssistant = (m) => m?.role === "assistant" && Array.isArray(m?.content);
const toolCalls = (m) => (m?.content ?? []).filter((b) => b?.type === "toolCall");
const isToolResult = (m) => m?.role === "toolResult";
const textOf = (m) => typeof m?.content === "string" ? m.content
  : (m?.content ?? []).map((b) => b?.text ?? "").join("\n");

const system = messages.find((m) => m?.role === "system");
const systemText = system ? textOf(system) : "";
const firstUser = messages.find((m) => m?.role === "user");
const firstUserText = firstUser ? textOf(firstUser) : "";

function reply(content, stopReason = "toolUse") {
  return { assistant: { content, stopReason } };
}
function call(id, name, args) {
  return { type: "toolCall", id, name, arguments: args };
}

function emit(entry) {
  if (isAssistant(messages[pointer]) && isToolResult(messages[pointer + 1])) entry.pointer = pointer + 2;
  else if (isAssistant(messages[pointer])) entry.pointer = pointer + 1;
  process.stdout.write(JSON.stringify(entry));
  process.exit(0);
}

if (systemText.includes("Stop decision contract")) {
  const facts = /Authoritative Stop facts:\s*(\{.*\})/.exec(systemText)?.[1] ?? "{}";
  let parsed = {};
  try { parsed = JSON.parse(facts); } catch { /* keep defaults */ }
  const stoppable = parsed.legal_pause === true || !parsed.fsm_name || parsed.state_id === "S_default";
  const verdict = stoppable
    ? { action: "wait_for_async_work", reason: "The FSM is at a legal pause with no outstanding async work; stopping is acceptable." }
    : { action: "continue_work", reason: `The workflow ${parsed.fsm_name ?? ""} is still at state ${parsed.state_id ?? ""}; complete the remaining gates and the _fsm_exit transition before stopping.` };
  emit(reply([call("judge-stop-verdict", "StructuredOutput", verdict)]));
}

if (systemText.includes("TRUSTED REVIEW CRITERIA")) {
  const artifact = /"expanded_paths":\s*\[\s*"([^"]+)"/.exec(firstUserText)?.[1];
  const readDone = messages.some((m) => isAssistant(m) && toolCalls(m).some((c) => c.name === "read"));
  if (!readDone) {
    emit(reply([call("judge-review-read", "read", { filePath: artifact ?? "arithmetic.txt" })]));
  }
  const receipt = messages.find((m) => isToolResult(m) && m.toolCallId === "judge-review-read");
  const content = receipt ? textOf(receipt) : "";
  const fileBody = /<content>\n([\s\S]*?)\n<\/content>/.exec(content)?.[1] ?? "";
  const lines = fileBody.split("\n").filter((l) => l && !/^\(End of file/.test(l));
  const value = lines.map((l) => l.replace(/^\d+:\s*/, "").trim()).join("").trim();
  const passed = value === "42";
  emit(reply([call("judge-review-verdict", "StructuredOutput", {
    checks: [{ criterion: "The artifact arithmetic.txt must contain the value 42 and nothing else", passed, reason: passed ? "Read the artifact; it contains exactly 42." : `Inspected content was ${JSON.stringify(value)}.` }],
    overall_passed: passed,
    blocking_issues: passed ? [] : ["arithmetic.txt does not contain exactly 42"],
    summary: passed ? "Approved: artifact inspected and contains exactly 42." : "Rejected: artifact content is not 42."
  })]));
}

// Unknown judge shape: fail loudly rather than guess.
throw new Error(`judge-step: unrecognized judge session (system head: ${systemText.slice(0, 120).replace(/\n/g, " ")})`);
