// next-language 块词法：Markdown 正文 → 有序块列表（冻结块集合 + v1 围栏/锚点
// 输入兼容）。块外 prose/标题只定位不产出。
import { parseCaseList, parseCases } from "../parse-cases.mjs";
import { parseMapping, parseYamlValue, PlaybookError } from "../parse-yaml.mjs";

const FENCE = /^(?:```|~~~)([^\n]*)$/;
const ANCHOR = /^<a id="([^"]+)"><\/a>$/;
const SAY = new Set(["say", "assistant"]);
const PROGRAMS = new Set(["segment", "aggregator"]);
const MATCHERS = new Set(["system", "compaction"]);

function mappingBody(body, kind, index) {
	const where = `${kind} block #${index}`;
	const { mapping } = parseMapping(body, where);
	return mapping;
}

function programBlock(body, kind, index) {
	const where = `${kind} block #${index}`;
	const mapping = mappingBody(body, kind, index);
	const command = mapping.command;
	if (typeof command !== "string" || !command.trim()) {
		throw new PlaybookError(`${where}: command 必须是非空字符串`, 0, where);
	}
	for (const key of Object.keys(mapping)) {
		if (!["command", "with", "save", "cases", "volatile"].includes(key)) {
			throw new PlaybookError(`${where}: 外接块只允许 command/with/save/cases/volatile，出现 ${key}`, 0, where);
		}
	}
	if (mapping.with !== undefined && (typeof mapping.with !== "object" || mapping.with === null || Array.isArray(mapping.with))) {
		throw new PlaybookError(`${where}: with 必须是 mapping`, 0, where);
	}
	if (mapping.save !== undefined) {
		if (typeof mapping.save !== "object" || mapping.save === null || Array.isArray(mapping.save)) {
			throw new PlaybookError(`${where}: save 必须是 mapping{局部vars名: values字段名}`, 0, where);
		}
		for (const [v, field] of Object.entries(mapping.save)) {
			if (typeof field !== "string") throw new PlaybookError(`${where}: save.${v} 必须是 values 字段名`, 0, where);
		}
	}
	const cases = mapping.cases === undefined ? undefined : parseCaseList(mapping.cases, kind, `block #${index}`);
	return { kind, command: command.trim(), with: mapping.with ?? {}, save: mapping.save ?? {}, cases, volatile: mapping.volatile === true };
}

export function parseBlocks(body) {
	const blocks = [];
	const lines = body.split(/\r?\n/);
	let i = 0;
	let index = 0;
	while (i < lines.length) {
		const line = lines[i];
		const fence = FENCE.exec(line.trim());
		if (!fence) {
			const anchor = ANCHOR.exec(line.trim());
			if (anchor) blocks.push({ kind: "label", name: anchor[1], line: i + 1, index: index++ });
			i += 1;
			continue;
		}
		const info = fence[1].trim();
		const head = info.split(/\s+/);
		const name = head[0];
		const arg = head.slice(1).join(" ");
		let close = -1;
		for (let j = i + 1; j < lines.length; j += 1) {
			if (/^(?:```|~~~)\s*$/.test(lines[j])) { close = j; break; }
		}
		if (close === -1) throw new PlaybookError(`unclosed fence \`\`\`${info} (opened at line ${i + 1})`, 0, "parse-blocks");
		const text = lines.slice(i + 1, close).join("\n");
		blocks.push(makeBlock(name, arg, text, i + 1, index));
		index += 1;
		i = close + 1;
	}
	return blocks;
}

function makeBlock(name, arg, text, line, index) {
	const where = `\`\`\`${name} block #${index} (line ${line})`;
	if (SAY.has(name)) return { kind: "say", text, line, index };
	if (name === "label") {
		const trimmed = text.trim();
		if (!trimmed || trimmed.includes("\n")) throw new PlaybookError(`${where}: label 体必须是单行 NAME`, 0, where);
		return { kind: "label", name: trimmed, line, index };
	}
	if (name === "call") {
		if (!arg) throw new PlaybookError(`${where}: call 需要工具名`, 0, where);
		return { kind: "call", tool: arg, params: mappingBody(text, `call ${arg}`, index), line, index };
	}
	if (name === "expect") {
		const mapping = mappingBody(text, "expect", index);
		for (const key of Object.keys(mapping)) {
			if (!["exit_code", "contains"].includes(key)) throw new PlaybookError(`${where}: expect 只允许 exit_code/contains`, 0, where);
		}
		if (mapping.exit_code !== undefined && !Number.isInteger(mapping.exit_code)) {
			throw new PlaybookError(`${where}: exit_code 必须是非负整数`, 0, where);
		}
		return { kind: "expect", exitCode: mapping.exit_code, contains: mapping.contains, line, index };
	}
	if (name === "toolResult" || name === "user") {
		return { kind: name, cases: parseCases(text, name, `block #${index}`), line, index };
	}
	if (name === "import") {
		const mapping = mappingBody(text, "import", index);
		if (typeof mapping.path !== "string" || !mapping.path.trim()) throw new PlaybookError(`${where}: import 需要 path`, 0, where);
		if (mapping.with !== undefined && (typeof mapping.with !== "object" || mapping.with === null)) {
			throw new PlaybookError(`${where}: with 必须是 mapping`, 0, where);
		}
		return { kind: "import", path: mapping.path, with: mapping.with ?? {}, line, index };
	}
	if (name === "goto") {
		const mapping = mappingBody(text, "goto", index);
		if (typeof mapping.to !== "string" || !mapping.to) throw new PlaybookError(`${where}: goto 需要 to: label`, 0, where);
		return { kind: "goto", to: mapping.to, line, index };
	}
	if (name === "internal" || PROGRAMS.has(name)) return { ...programBlock(text, name === "internal" ? "segment" : name, index), line, index };
	if (name === "match" && MATCHERS.has(arg)) {
		return { kind: arg === "system" ? "matchSystem" : "matchCompaction", cases: parseCases(text, `match ${arg}`, `block #${index}`), line, index };
	}
	if (name === "end") return { kind: "end", line, index };
	if (name === "response" || name === "/response") return { kind: name === "response" ? "responseOpen" : "responseClose", line, index };
	if (name === "reply") throw new PlaybookError(`${where}: reply 已并入 say`, 0, where);
	throw new PlaybookError(`unknown fence \`\`\`${name}（冻结块集合之外）`, 0, where);
}

export { parseYamlValue };
