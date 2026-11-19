// next-language 外接程序执行器：segment/aggregator 共用。envelope 组
// 装、stdout 四键校验（result|assistant 互斥 + values + reader）、save 应用。
import { runExternalProgram } from "../program-exec.mjs";

const programError = (message) => ({ error: { status: 422, code: "playbook_program_error", message } });

export function buildEnvelope(role, { context, with: withValues, reader, results, location }) {
	return { role, context, with: withValues ?? {}, reader: reader ?? null, results: results ?? null, location };
}

const CONTENT_TOOLS = (blocks) => Array.isArray(blocks) && blocks.some((b) => b?.type === "toolCall");

export function parseProgramOutput(stdout, role, where) {
	let value;
	try {
		value = JSON.parse(stdout);
	} catch (error) {
		return programError(`program stdout 必须是单 JSON 对象: ${error}（${where}）`);
	}
	if (value === null || typeof value !== "object" || Array.isArray(value)) {
		return programError(`program stdout 必须是 JSON 对象（${where}）`);
	}
	const keys = Object.keys(value);
	const allowed = ["result", "values", "reader", "assistant"];
	for (const key of keys) {
		if (!allowed.includes(key)) return programError(`program stdout 出现协议外键 ${key}（${where}；协议无栈/PC 通道）`);
	}
	if (keys.includes("result") && keys.includes("assistant")) {
		return programError(`result 与 assistant 互斥（${where}）`);
	}
	if (keys.includes("assistant")) {
		if (role !== "segment") return programError(`assistant 仅 segment 可返回（${where}）`);
		const assistant = value.assistant;
		if (assistant === null || typeof assistant !== "object" || !CONTENT_TOOLS(assistant.content)) {
			return programError(`segment assistant.content 必须含至少一个 toolCall（${where}；纯文本请用 result）`);
		}
		for (const block of assistant.content) {
			if (block?.type === "toolCall") {
				if (typeof block.id !== "string" || !block.id) return programError(`segment toolCall id 非空（${where}）`);
				if (block.id.startsWith("p2_")) return programError(`segment toolCall id 不得用保留前缀 p2_（${where}）`);
			}
		}
	}
	if (keys.includes("result") && typeof value.result !== "string") {
		return programError(`result 必须是字符串（${where}）`);
	}
	if (keys.includes("values") && (typeof value.values !== "object" || value.values === null || Array.isArray(value.values))) {
		return programError(`values 必须是 mapping（${where}）`);
	}
	return { output: value };
}

export function runProgram(block, envelope, opts) {
	const where = `${block.kind} #${block.index}`;
	const outcome = runExternalProgram(block.command, envelope, { cwd: opts.cwd, timeoutMs: opts.timeoutMs });
	if (outcome.error) return outcome;
	return parseProgramOutput(outcome.stdout, block.kind, where);
}

export function applySave(frame, block, output, unitSource) {
	if (!output.values) return null;
	for (const [localName, fieldName] of Object.entries(block.save)) {
		if (!Object.prototype.hasOwnProperty.call(output.values, fieldName)) {
			return programError(`save 声明的 values 字段 ${fieldName} 缺失（${block.kind} #${block.index}，${unitSource}）`);
		}
		frame.vars[localName] = output.values[fieldName];
	}
	return null;
}
