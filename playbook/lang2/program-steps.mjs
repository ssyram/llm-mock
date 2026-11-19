// 外接程序步骤（segment/aggregator 在 advance 内的执行体）与统一
// cases 裁决跳转；帧上下文由 advance 传入，不读全局态。
import { evaluateCases, describeCases } from "../case-matcher.mjs";
import { applySave, buildEnvelope, runProgram } from "./external.mjs";
import { safeRefs } from "./refs.mjs";
import { buildReply } from "./mount-reply.mjs";

const fail = (code, message) => ({ error: { status: 422, code, message } });

function visibleContext(input, count) {
	const context = input?.request?.context ?? {};
	return { ...context, messages: (context.messages ?? []).slice(0, count) };
}

export function evalCasesPass(session, block, subject, label, unit, input) {
	const outcome = evaluateCases(block, subject, subject, session.opts.evalContext(unit, input, session.readerPos));
	if (outcome.error) return outcome;
	if (outcome.noMatch) {
		return fail("playbook_mismatch", `${label}: 全不匹配 ${describeCases(block)}，subject=${JSON.stringify(String(subject).slice(0, 80))}`);
	}
	if (outcome.case.pass) session.pc.block = unit.labels[outcome.case.pass.to].index;
	return null;
}

function executeProgram(session, block, role, input, results, unit, frame) {
	const resolvedWith = safeRefs(block.with, frame, `${role} #${block.index}`);
	if (resolvedWith.error) return resolvedWith;
	const envelope = buildEnvelope(role, {
		context: visibleContext(input, session.readerPos), with: resolvedWith.value, reader: session.reader,
		results, location: { file: unit.path, blockIndex: block.index },
	});
	const outcome = runProgram(block, envelope, { cwd: session.opts.cwdOf(unit), timeoutMs: session.opts.timeoutMs });
	if (outcome.error) return outcome;
	if (block.volatile) session.executedVolatile.push(`${unit.path}#${block.index}`);
	if (outcome.output.reader !== undefined) session.reader = outcome.output.reader;
	const saveBad = applySave(frame, block, outcome.output, unit.path);
	return saveBad ?? outcome;
}

function evaluateResult(session, block, role, output, unit, input) {
	if (output.result === undefined && (Object.hasOwn(output, "values") || Object.hasOwn(output, "reader"))) return null;
	if (!block.cases) return fail("playbook_invalid", `${role} #${block.index}: result 或空输出需要 cases`);
	return evalCasesPass(session, block, output.result, `${role} #${block.index}`, unit, input);
}

export function runProgramBlock(session, block, role, input, results, unit, frame) {
	const outcome = executeProgram(session, block, role, input, results, unit, frame);
	if (outcome.error) return outcome;
	return evaluateResult(session, block, role, outcome.output, unit, input);
}

export function runSegment(session, block, input, unit, frame) {
	const outcome = executeProgram(session, block, "segment", input, null, unit, frame);
	if (outcome.error) return outcome;
	if (outcome.output.assistant) {
		session.lastReply = outcome.output.assistant.content;
		session.pendingEcho = true;
		return { reply: { ...buildReply(input, { text: null, calls: [] }), content: outcome.output.assistant.content, stopReason: outcome.output.assistant.stopReason ?? "toolUse" } };
	}
	const bad = evaluateResult(session, block, "segment", outcome.output, unit, input);
	return bad ?? {};
}
