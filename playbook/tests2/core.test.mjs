// Response 原子性/批语义/affine/label 编译约束的挂载级测试（真实 spawn mock2.mjs）。
import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { callsOf, errorOf, session, textOf } from "./helpers/run-mock2.mjs";

function fixture(name, text) {
	const dir = mkdtempSync(join(tmpdir(), "pb2-"));
	const path = join(dir, name);
	writeFileSync(path, text);
	return { path, dir };
}

test("空 say 保留为独立 Response；无 say 的 call 用隐式空 say；相邻 call 同回复", () => {
	const { path } = fixture("a.md", [
		"```user", "- any: true", "```",
		"```say", "```",
		"```call bash", "command: echo one", "```",
		"```call bash", "command: echo two", "```",
		"```say", "收尾", "```",
	].join("\n"));
	const s = session({ playbook: path });
	s.pushUser("go");
	const first = s.call().reply;
	assert.equal(first.stopReason, "toolUse");
	assert.deepEqual(callsOf(first).map((c) => c.arguments.command), ["echo one", "echo two"]);
	assert.equal(textOf(first), "");
	s.pushToolResults(first, {});
	const second = s.call().reply;
	assert.equal(second.stopReason, "stop");
	assert.equal(textOf(second), "收尾");
});

test("缺省 toolResult=otherwise 预测；乱序回执按 callId 归属；缺结果 playbook_state", () => {
	const { path } = fixture("a.md", [
		"```user", "- any: true", "```",
		"```call bash", "command: echo a", "```",
		"```expect", "contains: out", "```",
		"```call bash", "command: echo b", "```",
		"```say", "两步完成", "```",
	].join("\n"));
	const s = session({ playbook: path });
	s.pushUser("go");
	const reply = s.call().reply;
	const ids = callsOf(reply).map((c) => c.id);
	s.messages.push({ role: "assistant", content: reply.content });
	s.messages.push({ role: "toolResult", toolCallId: ids[1], toolName: "bash", content: [{ type: "text", text: "out:b" }] });
	const partial = s.call();
	assert.equal(errorOf(partial), "playbook_state");
	s.messages.push({ role: "toolResult", toolCallId: ids[0], toolName: "bash", content: [{ type: "text", text: "out:a" }] });
	const done = s.call().reply;
	assert.equal(done.stopReason, "stop");
});

test("AFFINE 按 Response：两个独立 Response 各持一个 to 合法", () => {
	const { path } = fixture("a.md", [
		"```user", "- any: true", "```",
		"```call bash", "command: echo a", "```",
		"```toolResult", "- contains: out", "  pass:", "    to: mid", "```",
		"```label", "mid", "```",
		"```say", "mid!", "```",
		"```call bash", "command: echo b", "```",
		"```toolResult", "- contains: out", "  pass:", "    to: end-label", "```",
		"```label", "end-label", "```",
		"```end", "```",
	].join("\n"));
	const s = session({ playbook: path });
	s.pushUser("go");
	const first = s.call().reply;
	s.pushToolResults(first, {});
	const mid = s.call().reply;
	assert.equal(textOf(mid), "mid!");
	s.pushToolResults(mid, {});
	const done = s.call();
	assert.equal(errorOf(done), "playbook_exhausted");
});

test("AFFINE：单 Response 两个 to 块（同目标）编译拒", () => {
	const { path } = fixture("a.md", [
		"```user", "- any: true", "```",
		"```call bash", "command: echo a", "```",
		"```toolResult", "- contains: out", "  pass:", "    to: same", "```",
		"```call bash", "command: echo b", "```",
		"```toolResult", "- contains: out", "  pass:", "    to: same", "```",
		"```label", "same", "```",
	].join("\n"));
	const s = session({ playbook: path });
	s.pushUser("go");
	const rejected = s.call();
	assert.equal(errorOf(rejected), "playbook_invalid");
	assert.match(rejected.reply.error?.message ?? "", /AFFINE/);
});

test("label 编译约束：重复/未知目标/工具列表内部拒绝", () => {
	const dup = fixture("dup.md", ["```label", "x", "```", "```label", "x", "```"].join("\n"));
	assert.equal(errorOf(session({ playbook: dup.path }).call()), "playbook_invalid");
	const unknown = fixture("u.md", ["```user", "- any: true", "```", "```goto", "to: nowhere", "```"].join("\n"));
	const su = session({ playbook: unknown.path });
	su.pushUser("go");
	assert.equal(errorOf(su.call()), "playbook_invalid");
	const interior = fixture("i.md", [
		"```user", "- any: true", "```",
		"```call bash", "command: echo a", "```",
		"```label", "inside", "```",
		"```call bash", "command: echo b", "```",
	].join("\n"));
	const si = session({ playbook: interior.path });
	si.pushUser("go");
	assert.equal(errorOf(si.call()), "playbook_invalid");
});

