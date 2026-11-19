// next-language 编译期检查：goto/pass 目标合法性、label 落点、AFFINE 按
// Response、save 只写 vars、{{}} 引用静态形态、import with 键集合。
import { PlaybookError } from "../parse-yaml.mjs";
import { walkRefForm } from "./refs.mjs";

function labelTargets(unit) {
	return unit.labels;
}

function checkControlTargets(unit) {
	for (const block of unit.blocks) {
		const target = block.kind === "goto" ? block.to : null;
		if (!target) continue;
		if (!Object.prototype.hasOwnProperty.call(unit.labels, target)) {
			throw new PlaybookError(`goto 目标未知 label: ${target}（block #${block.index}）`, 0, unit.source);
		}
	}
	for (const group of unit.groups) {
		for (const slot of group.slots) {
			if (!slot.toolResult) continue;
			for (const item of slot.toolResult.cases) {
				if (!item.pass) continue;
				if (!Object.prototype.hasOwnProperty.call(unit.labels, item.pass.to)) {
					throw new PlaybookError(`pass 目标未知 label: ${item.pass.to}（toolResult #${slot.toolResult.index}）`, 0, unit.source);
				}
			}
		}
	}
	for (const group of unit.groups) {
		if (!group.aggregation) continue;
		for (const item of group.aggregation.cases ?? []) {
			if (item.pass && !Object.prototype.hasOwnProperty.call(unit.labels, item.pass.to)) {
				throw new PlaybookError(`pass 目标未知 label: ${item.pass.to}（aggregator #${group.aggregation.index}）`, 0, unit.source);
			}
		}
	}
	for (const kind of ["user", "matchSystem", "matchCompaction", "segment", "aggregator"]) {
		for (const block of unit.blocks.filter((b) => b.kind === kind)) {
			for (const item of block.cases ?? []) {
				if (item.pass && !Object.prototype.hasOwnProperty.call(unit.labels, item.pass.to)) {
					throw new PlaybookError(`pass 目标未知 label: ${item.pass.to}（${kind} #${block.index}）`, 0, unit.source);
				}
			}
		}
	}
}

// label 落点：前邻非 label 块属同一 Response run（call/expect/toolResult）且向后
// 扫过 label 后先遇到属于该 run 的 call ⇒ 把多 call 消息从中间拆开（工具列表
// 内部）→ 拒。紧随 expect/toolResult/aggregator、后接 run 收尾块的 label 是
// 合法 resultEntry；前邻非 run 成员时是普通 responseStart 入口。
function checkLabelPlacement(unit) {
	const blocks = unit.blocks;
	for (const [name, entry] of Object.entries(unit.labels)) {
		const idx = entry.index;
		let prev = idx - 1;
		while (prev >= 0 && blocks[prev].kind === "label") prev -= 1;
		const prevKind = prev >= 0 ? blocks[prev].kind : null;
		if (prevKind !== "call" && prevKind !== "expect" && prevKind !== "toolResult") continue;
		let next = idx + 1;
		while (next < blocks.length && blocks[next].kind === "label") next += 1;
		let probe = next;
		while (probe < blocks.length) {
			const kind = blocks[probe].kind;
			if (kind === "label") { probe += 1; continue; }
			if (kind === "call") {
				throw new PlaybookError(`label ${name} 落在工具列表内部（block #${blocks[idx].index}）`, 0, unit.source);
			}
			if (kind === "aggregator") {
				throw new PlaybookError(`label ${name} 落在 aggregation 内部（block #${blocks[idx].index}）`, 0, unit.source);
			}
			break;
		}
	}
}

function checkAffine(unit) {
	for (const group of unit.groups) {
		const holders = group.slots.filter((slot) => slot.toolResult && slot.toolResult.cases.some((item) => item.pass));
		if (group.aggregation) {
			if (holders.length) {
				throw new PlaybookError(`AFFINE: 有 aggregator 的 Response 内局部 toolResult 禁 pass.to（toolResult #${holders[0].toolResult.index}）`, 0, unit.source);
			}
			continue;
		}
		if (holders.length > 1) {
			throw new PlaybookError(`AFFINE: 单个 Response 至多一个 toolResult 块可声明 pass.to（#${holders[0].toolResult.index} 与 #${holders[1].toolResult.index}）`, 0, unit.source);
		}
	}
}

function checkSaveAndRefs(unit) {
	for (const block of unit.blocks) {
		if (block.kind !== "segment" && block.kind !== "aggregator") continue;
		walkRefForm(block.with, unit, `${block.kind} #${block.index}`);
		for (const name of Object.keys(block.save)) {
			if (Object.prototype.hasOwnProperty.call(unit.params, name)) {
				throw new PlaybookError(`save 只能写 vars，${name} 是 params（${block.kind} #${block.index}）`, 0, unit.source);
			}
			if (!Object.prototype.hasOwnProperty.call(unit.vars, name)) {
				throw new PlaybookError(`save 目标 ${name} 不在 front matter vars 中（${block.kind} #${block.index}）`, 0, unit.source);
			}
		}
	}
	for (const block of unit.blocks) {
		if (block.kind === "say") walkRefForm(block.text, unit, `say #${block.index}`);
		if (block.kind === "call") walkRefForm(block.params, unit, `call ${block.tool} #${block.index}`);
		if (block.kind === "import") {
			for (const value of Object.values(block.with)) walkRefForm(value, unit, `import #${block.index}`);
		}
	}
}

export function compileChecks(unit) {
	checkControlTargets(unit);
	checkLabelPlacement(unit);
	checkAffine(unit);
	checkSaveAndRefs(unit);
	return unit;
}
