// next-language Response 分组：把 say/call/expect/toolResult/aggregator 归并为
// 原子 Response 组，label 归一为 responseStart / resultEntry 两类入口。
// v1 response 围栏仅作显式分组边界（输入兼容）。
import { PlaybookError } from "../parse-yaml.mjs";

const GROUP_OPENERS = new Set(["say", "call", "responseOpen"]);

function slotOf(blocks, i) {
	const block = blocks[i];
	if (block.kind !== "expect" && block.kind !== "toolResult") return -1;
	for (let j = i - 1; j >= 0; j -= 1) {
		const kind = blocks[j].kind;
		if (kind === "call") return j;
		if (kind === "expect" || kind === "toolResult" || kind === "label") continue;
		return -1;
	}
	return -1;
}

export function groupResponses(blocks, source) {
	const groups = [];
	let current = null;
	const groupOf = new Array(blocks.length).fill(-1);

	const openGroup = (sayBlock) => {
		current = { say: sayBlock ? { text: sayBlock.text, index: sayBlock.index } : null, slots: [], aggregation: null, first: -1, last: -1 };
	};
	const closeGroup = () => {
		if (current && (current.first !== -1 || current.say !== null)) groups.push(current);
		current = null;
	};

	for (let i = 0; i < blocks.length; i += 1) {
		const block = blocks[i];
		const attach = slotOf(blocks, i);
		if (attach !== -1) {
			if (!current) throw new PlaybookError(`${block.kind} 块必须紧跟自己的 call（block #${block.index}）`, 0, source);
			const slot = current.slots.find((s) => s.call.index === blocks[attach].index);
			if (!slot) throw new PlaybookError(`${block.kind} 块没有可附着的 call（block #${block.index}）`, 0, source);
			if (block.kind === "expect") {
				if (slot.expect) throw new PlaybookError(`call #${slot.call.index} 已有 expect`, 0, source);
				slot.expect = block;
			} else {
				if (slot.toolResult) throw new PlaybookError(`call #${slot.call.index} 已有 toolResult（一个 call 至多一个）`, 0, source);
				slot.toolResult = block;
			}
			current.last = i;
			groupOf[i] = groups.length;
			continue;
		}
		if (block.kind === "aggregator") {
			if (!current || current.first === -1) throw new PlaybookError(`aggregator 必须挂靠在含 call 的 Response 后（block #${block.index}）`, 0, source);
			if (current.aggregation) throw new PlaybookError(`一个 Response 至多一个 aggregator（block #${block.index}）`, 0, source);
			current.aggregation = block;
			current.last = i;
			groupOf[i] = groups.length;
			continue;
		}
		if (block.kind === "call") {
			if (!current) openGroup(null);
			if (current.first === -1) current.first = i;
			current.slots.push({ call: block, expect: null, toolResult: null });
			current.last = i;
			groupOf[i] = groups.length;
			continue;
		}
		if (block.kind === "say" || block.kind === "responseOpen") {
			closeGroup();
			if (block.kind === "say") openGroup(block);
			else openGroup(null);
			current.first = -1;
			groupOf[i] = groups.length;
			continue;
		}
		if (block.kind === "responseClose") {
			closeGroup();
			continue;
		}
		if (block.kind === "label") continue;
		closeGroup();
	}
	closeGroup();

	const labels = {};
	for (let i = 0; i < blocks.length; i += 1) {
		const block = blocks[i];
		if (block.kind !== "label") continue;
		if (Object.prototype.hasOwnProperty.call(labels, block.name)) {
			throw new PlaybookError(`重复 label: ${block.name}（block #${block.index}）`, 0, source);
		}
		let position = "responseStart";
		let groupIdx = -1;
		let prev = i - 1;
		while (prev >= 0 && blocks[prev].kind === "label") prev -= 1;
		if (prev >= 0) {
			const kind = blocks[prev].kind;
			if (kind === "call" || kind === "expect" || kind === "toolResult" || kind === "aggregator") {
				position = "resultEntry";
				groupIdx = groupOf[prev] ?? -1;
			}
		}
		labels[block.name] = { index: i, position, groupIdx };
	}
	return { groups, labels, groupOf };
}

export function groupWithOpenCalls(blocks, groups, groupOf, blockIndex) {
	const groupIdx = groupOf[blockIndex];
	if (groupIdx === -1) return null;
	return groups[groupIdx] ?? null;
}
