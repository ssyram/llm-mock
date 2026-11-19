// next-language advance：流执行（say/call 累积 → Response 原子发射；import/goto/
// segment/aggregator/match/end），带步数与深度预算。外接程序执行体在
// program-steps.mjs。
import { safeRefs } from "./refs.mjs";
import { bindFrame, resolveImport } from "./load-unit.mjs";
import { buildReply } from "./mount-reply.mjs";
import { evalCasesPass, runProgramBlock, runSegment } from "./program-steps.mjs";

const fail = (code, message) => ({ error: { status: 422, code, message } });
const RUN_TAIL = new Set(["call", "expect", "toolResult"]);
export const MAX_STEPS = 100000;
export const MAX_DEPTH = 64;

function current(session) {
	const frame = session.frames[session.pc.frame];
	const unit = session.units.get(frame.path);
	return { frame, unit };
}

function emit(session, input, accumulator, tailIndex) {
	const { unit } = current(session);
	const textBlock = accumulator.sayIndex !== null ? { type: "text", text: accumulator.text } : null;
	const content = textBlock ? [textBlock] : [];
	const calls = [];
	const entries = [];
	for (const slot of accumulator.slots) {
		content.push({ type: "toolCall", id: slot.id, name: slot.call.tool, arguments: slot.args });
		calls.push({ id: slot.id, tool: slot.call.tool, args: slot.args });
		entries.push({
			id: slot.id, tool: slot.call.tool, expect: slot.expect ?? null,
			toolResultCases: slot.toolResult ?? null, got: null,
		});
	}
	session.lastReply = content;
	session.pendingEcho = true;
	session.pc.block = tailIndex;
	if (calls.length > 0) {
		const firstSlot = accumulator.slots[0];
		const groupIdx = unit.groupOf[firstSlot.call.index] ?? -1;
		session.pending = { entries, batch: [], batchPass: null, groupId: `${unit.path}#${groupIdx}` };
	}
	return { reply: buildReply(input, { text: accumulator.sayIndex !== null ? accumulator.text : null, calls }) };
}

export function advance(session, input) {
	let accumulator = { sayIndex: null, text: "", slots: [] };
	for (let steps = 0; steps < MAX_STEPS; steps += 1) {
		session.steps += 1;
		if (session.steps > MAX_STEPS) return fail("playbook_budget", `步数预算耗尽（${MAX_STEPS}）——纯 CPU 死循环必须被终止`);
		const { unit, frame } = current(session);
		const block = unit.blocks[session.pc.block];
		if (!block) {
			if (session.frames.length > 1) {
				const returning = session.frames.pop();
				session.pc = returning.returnPc;
				continue;
			}
			if (accumulator.sayIndex !== null || accumulator.slots.length) return emit(session, input, accumulator, session.pc.block);
			return fail("playbook_exhausted", "根剧本已到 EOF（会话结束）");
		}
		switch (block.kind) {
			case "label": {
				const entry = unit.labels[block.name];
				if (entry?.position === "resultEntry" && accumulator.slots.length === 0) {
					const groupId = `${unit.path}#${entry.groupIdx}`;
					if (!session.completedGroups.includes(groupId)) {
						return fail("playbook_state", `resultEntry ${block.name} 缺历史工具事实（对应 Response 批未在会话中完成），不可凭跳转补造已执行`);
					}
				}
				session.pc.block += 1;
				break;
			}
			case "say": {
				if (accumulator.sayIndex !== null || accumulator.slots.length) return emit(session, input, accumulator, session.pc.block);
				const said = safeRefs(block.text, frame, `say #${block.index}`);
				if (said.error) return said;
				accumulator = { sayIndex: block.index, text: String(said.value), slots: [] };
				session.pc.block += 1;
				break;
			}
			case "call": {
				const args = safeRefs(block.params, frame, `call #${block.index}`);
				if (args.error) return args;
				session.callSeq += 1;
				accumulator.slots.push({ id: `p2_${session.callSeq}`, call: block, args: args.value, expect: null, toolResult: null });
				session.pc.block += 1;
				break;
			}
			case "expect":
			case "toolResult":
				if (accumulator.slots.length) {
					const slot = accumulator.slots[accumulator.slots.length - 1];
					if (block.kind === "expect") slot.expect = block;
					else if (!slot.toolResult) slot.toolResult = block;
				}
				session.pc.block += 1;
				break;
			case "aggregator": {
				if (!session.lastBatch) return fail("playbook_state", `aggregator #${block.index} 无本批 results（批未完成或重复执行）`);
				const bad = runProgramBlock(session, block, "aggregator", input, session.lastBatch, unit, frame);
				if (bad) return bad;
				session.lastBatch = null;
				session.pc.block += 1;
				break;
			}
			case "segment": {
				if (session.segment && session.segment.blockIndex !== block.index) return fail("playbook_state", "同时只允许一个活动 segment");
				const outcome = runSegment(session, block, input, unit, frame);
				if (outcome.error) return outcome;
				if (outcome.reply) {
					session.segment = { blockIndex: block.index, phase: "active" };
					return outcome;
				}
				session.segment = null;
				session.pc.block += 1;
				break;
			}
			case "user":
				if (accumulator.sayIndex !== null || accumulator.slots.length) return emit(session, input, accumulator, session.pc.block);
				session.state = "awaitingUser";
				return fail("playbook_state", "流在 user 块等待新 user 输入，宿主却请求模型回复");
			case "import": {
				if (session.frames.length >= MAX_DEPTH) return fail("playbook_budget", `import 深度超限（${MAX_DEPTH}）`);
				let nextFrame;
				try {
					const resolved = safeRefs(block.with, frame, `import #${block.index}`);
					if (resolved.error) return resolved;
					const target = session.opts.loadUnit(resolveImport(unit, block.path));
					session.units.set(target.path, target);
					nextFrame = bindFrame(target, resolved.value);
				} catch (error) {
					return fail(error.code === "playbook_ref_error" ? "playbook_ref_error" : "playbook_invalid", `import #${block.index}: ${error.message}`);
				}
				nextFrame.returnPc = { frame: session.pc.frame, block: session.pc.block + 1 };
				session.frames.push(nextFrame);
				session.pc = { frame: session.frames.length - 1, block: 0 };
				break;
			}
			case "goto":
				session.pc.block = unit.labels[block.to].index;
				break;
			case "matchSystem": {
				const bad = evalCasesPass(session, block, session.opts.systemText(input, session.readerPos), `match system #${block.index}`, unit, input);
				if (bad) return bad;
				session.pc.block += 1;
				break;
			}
			case "matchCompaction": {
				const bad = evalCasesPass(session, block, session.opts.compactionSubject(input, session.readerPos), `match compaction #${block.index}`, unit, input);
				if (bad) return bad;
				session.pc.block += 1;
				break;
			}
			case "end":
				if (session.frames.length > 1) {
					const returning = session.frames.pop();
					session.pc = returning.returnPc;
				} else {
					session.pc.block += 1;
					session.ended = true;
				}
				break;
			default:
				return fail("playbook_invalid", `未预期块类型 ${block.kind}`);
		}
		let next = current(session).unit.blocks[session.pc.block];
		while (next && next.kind === "label") {
			const skip = unit.labels[next.name];
			if (skip?.position === "resultEntry" && accumulator.slots.length === 0 && !session.completedGroups.includes(`${unit.path}#${skip.groupIdx}`)) {
				return fail("playbook_state", `resultEntry ${next.name} 缺历史工具事实，不可凭跳转补造已执行`);
			}
			session.pc.block += 1;
			next = current(session).unit.blocks[session.pc.block];
		}
		if (accumulator.sayIndex !== null || accumulator.slots.length) {
			if (!next || !RUN_TAIL.has(next.kind)) return emit(session, input, accumulator, session.pc.block);
		}
	}
	return fail("playbook_budget", "advance 步数耗尽");
}
