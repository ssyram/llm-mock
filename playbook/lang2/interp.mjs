// next-language 会话编排：transcript 与流推进交错游走——每个历史消息都要求
// 流先到达可消费它的位置（user 块/待决批/已产出 assistant），逐条核对后消
// 费；transcript 耗尽后推进到下一次产出并返回 reply。
import { absorbToolResult, absorbUser } from "./absorb.mjs";
import { advance } from "./advance.mjs";
import { deepEqual } from "../transcript-check.mjs";

const fail = (code, message) => ({ error: { status: 422, code, message } });

// 宿主回放已知投影差异（expectations.md 明列）：空 say 的空 text 块在宿主
// assistant 回显中可能被丢弃。比对前双方去掉空文本块；其余（id/参数/非空
// 文本）仍逐字严格。
const projection = (content) => (Array.isArray(content) ? content.filter((b) => !(b?.type === "text" && b.text === "")) : content);

export function freshSession(rootUnits, opts) {
	return {
		roots: [...rootUnits.keys()],
		units: rootUnits,
		frames: [],
		pc: { frame: 0, block: 0 },
		readerPos: 0,
		callSeq: 0,
		steps: 0,
		reader: null,
		pending: null,
		completedGroups: [],
		lastBatch: null,
		lastReply: null,
		segment: null,
		selectedRoot: null,
		ended: false,
		executedVolatile: [],
		state: "advance",
		opts,
	};
}

function advanceUntil(session, input) {
	const outcome = advance(session, input);
	if (outcome.error) {
		if (outcome.error.code === "playbook_state" && outcome.error.message.includes("等待新 user 输入")) {
			return { awaitingUser: true };
		}
		return { error: outcome.error };
	}
	return { emitted: true, reply: outcome.reply };
}

export function handleRequest(session, input) {
	const messages = input?.request?.context?.messages ?? [];
	while (session.readerPos < messages.length) {
		const message = messages[session.readerPos];
		if (message.role === "system") {
			session.readerPos += 1;
			continue;
		}
		if (message.role === "user") {
			if (!session.selectedRoot) {
				const bad = absorbUser(session, message, input, session.opts);
				if (bad) return bad;
				session.readerPos += 1;
				continue;
			}
			const stop = advanceUntil(session, input);
			if (stop.error) return stop;
			if (stop.emitted) return fail("playbook_mismatch", "流不在 user 块却推进到了产出：user 输入与剧本结构不一致");
			const bad = absorbUser(session, message, input, session.opts);
			if (bad) return bad;
			session.readerPos += 1;
			continue;
		}
		if (message.role === "assistant") {
			if (!session.pendingEcho) {
				const stop = advanceUntil(session, input);
				if (stop.error) return stop;
				if (!stop.emitted) return fail("playbook_state", "流停在 user 块/已结束，但 transcript 还有未产出的历史 assistant");
			}
			if (!session.lastReply || !deepEqual(projection(session.lastReply), projection(message.content))) {
				return fail("playbook_segment_drift", `历史 assistant 与播放器续行不一致（message ${session.readerPos}）`);
			}
			session.pendingEcho = false;
			session.readerPos += 1;
			continue;
		}
		if (message.role === "toolResult") {
			if (session.segment) {
				session.readerPos += 1;
				continue;
			}
			const bad = absorbToolResult(session, message, input);
			if (bad) return bad;
			session.readerPos += 1;
			continue;
		}
		return fail("playbook_state", `transcript 出现未预期角色 ${JSON.stringify(message.role)}`);
	}
	if (session.pending) {
		const waiting = session.pending.entries.filter((e) => !e.got).map((e) => e.id);
		return fail("playbook_state", `批未完成（awaiting toolResult for ${waiting.join(", ")}），宿主发来模型请求——不隐式重试`);
	}
	if (session.ended) {
		return { error: { status: 422, code: "playbook_exhausted", message: "会话已结束（根 EOF/end），不再产出回复" } };
	}
	const stop = advanceUntil(session, input);
	if (stop.error) return stop;
	if (stop.awaitingUser) return fail("playbook_state", "流在 user 块等待新 user 输入，宿主却请求模型回复");
	return { reply: stop.reply };
}

export function continuationOf(session) {
	const { opts, units, ...rest } = session;
	const unitHashes = {};
	for (const [path, unit] of units) unitHashes[path] = unit.hash;
	return { ...rest, units: null, unitPaths: [...units.keys()], unitHashes };
}

export function restoreSession(continuation, units, opts) {
	return { ...continuation, units, opts };
}
