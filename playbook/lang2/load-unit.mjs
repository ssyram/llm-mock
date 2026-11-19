// next-language 装载器：文件 → unit（front matter + 块 + Response 分组 + 编译
// 检查）。按绝对路径缓存；import 按"相对所属文件"解析。
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { compileChecks } from "./compile-checks.mjs";
import { PlaybookError } from "../parse-yaml.mjs";
import { parseBlocks } from "./parse-blocks.mjs";
import { parseFront } from "./parse-front.mjs";
import { groupResponses } from "./parse-response.mjs";

const loading = new Set();

export function loadUnit(absPath, cache = new Map()) {
	const cached = cache.get(absPath);
	if (cached) return cached;
	const text = readFileSync(absPath, "utf8");
	const { params, vars, body } = parseFront(text);
	const blocks = parseBlocks(body);
	const { groups, labels, groupOf } = groupResponses(blocks, absPath);
	const unit = {
		path: absPath, source: absPath, hash: createHash("sha256").update(text).digest("hex"),
		params, vars, blocks, groups, labels, groupOf,
		front: { params, vars },
	};
	compileChecks(unit);
	cache.set(absPath, unit);
	if (loading.has(absPath)) return unit;
	loading.add(absPath);
	try {
		for (const block of unit.blocks) {
			if (block.kind !== "import") continue;
			const target = loadUnit(resolve(absPath, "..", block.path), cache);
			for (const key of Object.keys(block.with)) {
				if (!Object.prototype.hasOwnProperty.call(target.params, key)) {
					throw new PlaybookError(`import with 键 ${key} 不是 ${target.path} 的形参（import #${block.index}）`, 0, absPath);
				}
			}
		}
	} finally {
		loading.delete(absPath);
	}
	return unit;
}

export function resolveImport(fromUnit, relPath) {
	return resolve(fromUnit.path, "..", relPath);
}

export function bindFrame(unit, withValues) {
	const params = { ...unit.params };
	for (const [key, value] of Object.entries(withValues ?? {})) {
		if (!Object.prototype.hasOwnProperty.call(unit.params, key)) {
			const error = new Error(`import with 键 ${key} 不是 ${unit.path} 的形参`);
			error.code = "playbook_invalid";
			throw error;
		}
		params[key] = value;
	}
	return { path: unit.path, params, vars: { ...unit.vars } };
}
