// next-language absorb：把宿主 transcript 新增消息吸收进会话——assistant 漂移
// 核对、user 匹配（含入口多根选择）、toolResult 按 callId 归属与批完结。
import { evaluateCases } from "../case-matcher.mjs";
import { resultText, bashExitCode } from "../bash-exit.mjs";
import { deepEqual } from "../transcript-check.mjs";
import { PlaybookError } from "../parse-yaml.mjs";
import { userTextOf } from "./mount-reply.mjs";

const fail = (code, message) => ({ error: { status: 422, code, message } });

function expectVerdict(slot, message) {
	const expect = slot.expect;
	if (!expect) return { verdict: null };
	if (expect.contains !== undefined && !resultText(message).includes(expect.contains)) {
		return { error: fail("playbook_mismatch", `expect contains 不符（call ${slot.id}）: ${JSON.stringify(expect.contains)}`) };
	}
	if (expect.exitCode !== undefined) {
		const exit = bashExitCode(message);
		if (!exit.ok || exit.code !== expect.exitCode) {
			return { error: fail("playbook_mismatch", `expect exit_code ${expect.exitCode} 不符（call ${slot.id}）: ${exit.ok ? `实际 ${exit.code}` : exit.reason}`) };
		}
	}
	return { verdict: "expect ok" };
}

export function absorbUser(session, message, input, opts) {
	const text = userTextOf(message);
	if (session.segment) return fail("playbook_state", "segment 进行中收到 user 输入（不支持段内向人提问）");
	if (session.pending) return fail("playbook_state", "批未完成时收到 user 输入");
	if (!session.selectedRoot) {
		const picked = selectRoot(session, message, text, input, opts);
		if (picked.error) return picked;
		return null;
	}
	const frame = session.frames[session.pc.frame];
	const unit = session.units.get(frame.path);
	const block = unit.blocks[session.pc.block];
	if (!block || block.kind !== "user") {
		return fail("playbook_mismatch", `流不在 user 块却收到 user 输入: ${JSON.stringify(text.slice(0, 80))}`);
	}
	const outcome = evaluateCases(block, text, message, opts.evalContext(unit, input, session.readerPos + 1));
	if (outcome.error) return outcome;
	if (outcome.noMatch) return fail("playbook_mismatch", `user 输入不匹配（block #${block.index}）: ${JSON.stringify(text.slice(0, 80))}`);
	session.pc.block += 1;
	if (outcome.case.pass) session.pc.block = unit.labels[outcome.case.pass.to].index;
	return null;
}

function selectRoot(session, message, text, input, opts) {
	for (const rootPath of session.roots) {
		const unit = session.units.get(rootPath);
		let firstUser = null;
		let rejected = false;
		for (const block of unit.blocks) {
			if (block.kind === "matchSystem") {
				const subject = opts.systemText(input, session.readerPos + 1);
				const outcome = evaluateCases(block, subject, subject, opts.evalContext(unit, input, session.readerPos + 1));
				if (outcome.error) return outcome;
				if (outcome.noMatch) { rejected = true; break; }
			} else if (block.kind === "matchCompaction") {
				const subject = opts.compactionSubject(input, session.readerPos + 1);
				const outcome = evaluateCases(block, subject, subject, opts.evalContext(unit, input, session.readerPos + 1));
				if (outcome.error) return outcome;
				if (outcome.noMatch) { rejected = true; break; }
			} else if (block.kind === "user") { firstUser = block; break; }
		}
		if (rejected || !firstUser) continue;
		const outcome = evaluateCases(firstUser, text, message, opts.evalContext(unit, input, session.readerPos + 1));
		if (outcome.error) return outcome;
		if (outcome.noMatch) continue;
		session.selectedRoot = rootPath;
		session.frames = [{ path: rootPath, params: { ...unit.params }, vars: { ...unit.vars } }];
		session.pc = { frame: 0, block: firstUser.index + 1 };
		if (outcome.case.pass) session.pc.block = unit.labels[outcome.case.pass.to].index;
		return {};
	}
	return fail("playbook_mismatch", `所有入口剧本都不匹配该 user 输入: ${JSON.stringify(text.slice(0, 80))}`);
}

export function absorbToolResult(session, message, input) {
	if (session.segment) return null;
	const pending = session.pending;
	if (!pending) return fail("playbook_state", `无待决调用却收到 toolResult（toolCallId ${JSON.stringify(message.toolCallId)}）`);
	const slot = pending.entries.find((e) => e.id === message.toolCallId);
	if (!slot) {
		return fail("playbook_state", `toolResult 的 toolCallId ${JSON.stringify(message.toolCallId)} 不属于当前批（${pending.entries.map((e) => e.id).join(", ")}）`);
	}
	if (slot.got) return fail("playbook_state", `toolCallId ${message.toolCallId} 重复回执`);
	if (message.toolName && message.toolName !== slot.tool) {
		return fail("playbook_state", `toolResult toolName ${JSON.stringify(message.toolName)} ≠ 批内 ${slot.tool}`);
	}
	const expectOutcome = expectVerdict(slot, message);
	if (expectOutcome.error) return expectOutcome.error;
	let verdict = expectOutcome.verdict ?? "no matcher";
	if (slot.toolResultCases) {
		const text = resultText(message);
		const unit = session.units.get(session.frames[session.pc.frame].path);
		const outcome = evaluateCases(slot.toolResultCases, text, message, session.opts.evalContext(unit, input, session.readerPos + 1));
		if (outcome.error) return outcome;
		if (outcome.noMatch) {
			return fail("playbook_mismatch", `toolResult 不匹配（call ${slot.id}）: ${JSON.stringify(text.slice(0, 80))}`);
		}
		verdict = `${outcome.case.matcher}:${outcome.case.value ?? true}`;
		if (outcome.case.pass) {
			if (pending.batchPass) return fail("playbook_state", "同一批出现第二个 pass（编译期已禁止，运行期防御）");
			pending.batchPass = outcome.case.pass.to;
		}
	} else {
		verdict = "default otherwise";
	}
	slot.got = { text: resultText(message), verdict };
	pending.batch.push({ callId: slot.id, tool: slot.tool, text: resultText(message), verdict });
	if (pending.batch.length === pending.entries.length) {
		session.lastBatch = pending.batch;
		if (pending.groupId) {
			if (!session.completedGroups.includes(pending.groupId)) session.completedGroups.push(pending.groupId);
		}
		session.pending = null;
		if (pending.batchPass) {
			const frame = session.frames[session.pc.frame];
			const unit = session.units.get(frame.path);
			session.pc.block = unit.labels[pending.batchPass].index;
		}
	}
	return null;
}
