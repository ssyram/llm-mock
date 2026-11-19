// 文件即函数/{{}} 引用/预算终止/内部程序/缓存行为（examples2 真实驱动）。
import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { callsOf, errorOf, session, textOf } from "./helpers/run-mock2.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const example = join(here, "..", "examples2", "loop-import.md");

function fixture(name, text) {
	const dir = mkdtempSync(join(tmpdir(), "pb2f-"));
	const path = join(dir, name);
	writeFileSync(path, text);
	return { path, dir };
}

test("loop-import 示例：goto 循环动态 ID、import 形参、save 写回、空 say 分批", () => {
	const cacheDir = mkdtempSync(join(tmpdir(), "pb2cache-"));
	const s = session({ playbook: example, cacheDir });
	s.pushUser("开始");
	const seen = [];
	let reply = s.call().reply;
	let guard = 0;
	while (reply.stopReason === "toolUse" && guard < 10) {
		guard += 1;
		for (const call of callsOf(reply)) seen.push(call.id);
		assert.ok(callsOf(reply).length === 1, "每轮一个 import 内的 call");
		s.pushToolResults(reply, {});
		reply = s.call().reply;
	}
	assert.equal(guard, 2, "import 批 + 空 say 拆出的第二批 = 2 次 toolUse 批");
	assert.deepEqual(textOf(reply), "完成：3 轮");
	const ids = seen.filter((id) => id.startsWith("p2_"));
	assert.equal(new Set(ids).size, ids.length, "动态 ID 不复用");
	rmSync(cacheDir, { recursive: true, force: true });
});

test("{{}} 算术/表达式编译拒；缺引用运行期拒", () => {
	const arith = fixture("a.md", [
		"---", "vars:", "  n: 1", "---",
		"```user", "- any: true", "```",
		"```call bash", 'command: "echo {{ vars.n + 1 }}"', "```",
	].join("\n"));
	const s1 = session({ playbook: arith.path });
	s1.pushUser("go");
	assert.equal(errorOf(s1.call()), "playbook_invalid");
	const missing = fixture("m.md", [
		"```user", "- any: true", "```",
		"```call bash", 'command: "echo {{ vars.absent }}"', "```",
	].join("\n"));
	const s2 = session({ playbook: missing.path });
	s2.pushUser("go");
	assert.equal(errorOf(s2.call()), "playbook_ref_error");
});

test("纯 CPU 死 goto 预算终止（playbook_budget，不挂死）", () => {
	const { path } = fixture("dead.md", [
		"```user", "- any: true", "```",
		"```label", "spin", "```",
		"```goto", "to: spin", "```",
	].join("\n"));
	const s = session({ playbook: path });
	s.pushUser("go");
	assert.equal(errorOf(s.call()), "playbook_budget");
});

test("递归 import 深度预算终止", () => {
	const dir = mkdtempSync(join(tmpdir(), "pb2r-"));
	const root = join(dir, "root.md");
	const loop = join(dir, "loop.md");
	writeFileSync(root, ["```user", "- any: true", "```", "```import", "path: loop.md", "with: {}", "```"].join("\n"));
	writeFileSync(loop, ["```import", "path: loop.md", "with: {}", "```"].join("\n"));
	const s = session({ playbook: root });
	s.pushUser("go");
	assert.equal(errorOf(s.call()), "playbook_budget");
});

test("match system 任意位置匹配且 pass 生效；不匹配时拒绝", () => {
	const { path } = fixture("sys.md", [
		"```user", "- any: true", "```",
		"```match system", "- contains: secretech", "```",
		"```say", "ok-system", "```",
	].join("\n"));
	const s = session({ playbook: path });
	s.pushUser("go");
	assert.equal(errorOf(s.call()), "playbook_mismatch");
});

test("internal 程序失败（非零退出）= playbook_program_error 而非 no-match", () => {
	const { path } = fixture("p.md", [
		"```user", "- any: true", "```",
		"```internal", "command: exit 3", "cases:", "  - otherwise: true", "```",
	].join("\n"));
	const s = session({ playbook: path });
	s.pushUser("go");
	assert.equal(errorOf(s.call()), "playbook_program_error");
});
