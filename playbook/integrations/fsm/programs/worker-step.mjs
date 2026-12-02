import { readFileSync } from "node:fs";

// Worker step program: deterministic function of the transcript prefix. One
// assistant emission per invocation, indexed by the count of assistant
// messages already in the transcript. The child runs in its own worktree; it
// reports through files (product.txt, worker.sent) and then holds in a long
// sleep: per DESIGN.md Step 4, no message may be delivered to the busy root
// and the completion notification must not fire mid-run.

const envelope = JSON.parse(readFileSync(0, "utf8"));
const transcript = JSON.parse(readFileSync(envelope.transcript, "utf8"));
const messages = transcript?.request?.context?.messages ?? [];
const pointer = envelope.pointer ?? 0;

const isAssistant = (m) => m?.role === "assistant" && Array.isArray(m?.content);
const isToolResult = (m) => m?.role === "toolResult";
const textOf = (m) => typeof m?.content === "string" ? m.content
  : (m?.content ?? []).map((b) => b?.text ?? "").join("\n");

const assistantCount = messages.filter(isAssistant).length;

// The host prepends "Work in <dir>." to the prompt (OC's workdir instruction:
// the child's tools still run in the parent dir, the model is told where to
// work). Obey it like a real model: absolute paths for every file operation.
const firstUser = messages.find((m) => m?.role === "user");
const promptText = firstUser ? textOf(firstUser) : "";
const work = /Your (?:workspace|working directory): (\S+)/.exec(promptText)?.[1]
  ?? /Work in (\S+)\.?/.exec(promptText)?.[1] ?? ".";

function reply(content, stopReason = "toolUse") {
  return { assistant: { content, stopReason } };
}
function call(id, name, args) {
  return { type: "toolCall", id, name, arguments: args };
}

const STEPS = [
  { name: "fsm_fsm_get_state", args: {} },
  { name: "bash", args: { command: `printf 42 > ${JSON.stringify(`${work}/product.txt`)}`, description: "Write the product artifact" } },
  { name: "fsm_fsm_set_const_var", args: { key: "product", value: "42" } },
  { name: "fsm_fsm_submit_self_check", args: { target: "Done", checks: [{ property: "product artifact prepared", satisfied: true, evidence: "product.txt written with 42 and product committed as const" }] } },
  { name: "fsm_fsm_try_transition", args: { target: "Done", evidence: "Hard check reads committed product 42" } },
  { name: "fsm_fsm_get_state", args: {} },
  { name: "fsm_fsm_submit_self_check", args: { target: "_fsm_exit", checks: [{ property: "worker result reported", satisfied: true, evidence: "product.txt published in the worktree" }] } },
  { name: "fsm_fsm_try_transition", args: { target: "_fsm_exit", evidence: "Worker terminal state reached" } },
  { name: "bash", args: { command: `touch ${JSON.stringify(`${work}/worker.sent`)}`, description: "Publish the report marker" } },
  { name: "bash", args: { command: "sleep 300", description: "Hold: the root finishes the run while the worker stays alive" } },
];

const step = STEPS[assistantCount];
if (!step) {
  process.stdout.write(JSON.stringify({ result: "terminal", values: { done: true } }));
  process.exit(0);
}

const entry = reply([call(`worker-${assistantCount}`, step.name, step.args)]);
if (isAssistant(messages[pointer]) && isToolResult(messages[pointer + 1])) entry.pointer = pointer + 2;
else if (isAssistant(messages[pointer])) entry.pointer = pointer + 1;
process.stdout.write(JSON.stringify(entry));
