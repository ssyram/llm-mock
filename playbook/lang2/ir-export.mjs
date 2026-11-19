// 通用真实 compiled-IR 导出：--compile-observations 的唯一实现。纯 parse+compile
//（loadUnit 递归编译 import 闭包），不执行任何外部脚本、不创建观察文件、不按
// 文件名分流、不含派生期望字段；units/params/vars/blocks/groups/labels 全部为
// 真实 unit 原生结构，按 path 稳定排序。
import { loadUnit, resolveImport } from "./load-unit.mjs";

const canonical = (error) => ({
	class: error.code === "playbook_ref_error" || error.code === "playbook_invalid" ? error.code : "playbook_invalid",
	message: error.message,
});

export function exportIR(rootPath, cache = new Map()) {
	const root = loadUnit(rootPath, cache);
	const closure = [];
	const visited = new Set();
	const walk = (unit) => {
		if (visited.has(unit.path)) return;
		visited.add(unit.path);
		for (const block of unit.blocks) {
			if (block.kind !== "import") continue;
			try {
				walk(loadUnit(resolveImport(unit, block.path), cache));
			} catch {
				// 目标装载失败已在 loadUnit 闭包编译期抛出；此处不可达，保守跳过
			}
		}
	};
	walk(root);
	for (const path of [...visited].sort()) {
		const unit = cache.get(path);
		closure.push({
			path,
			front: { params: unit.front.params, vars: unit.front.vars },
			blocks: unit.blocks,
			groups: unit.groups,
			labels: unit.labels,
		});
	}
	return { accepted: true, ir: { schemaVersion: 1, root: root.path, units: closure } };
}

export function exportOutcome(rootPath, cache = new Map()) {
	try {
		return exportIR(rootPath, cache);
	} catch (error) {
		return { accepted: false, error: canonical(error) };
	}
}
