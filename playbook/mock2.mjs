#!/usr/bin/env node
// next-language 挂载入口：与 v1 mock.mjs 同契约（stdin 统一 JSON → stdout
// AssistantMessage / {"error":{...}}）。文件即函数；Response 原子；前缀
// continuation 缓存（--no-cache / PLAYBOOK2_CACHE=0 关闭）。
import { readFileSync, statSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import * as cache from "./lang2/cache.mjs";
import { continuationOf, freshSession, handleRequest, restoreSession } from "./lang2/interp.mjs";
import { randomUUID } from "node:crypto";
import { keySpaceOf } from "./lang2/cache-space.mjs";
import { loadUnit } from "./lang2/load-unit.mjs";
import { exportOutcome } from "./lang2/ir-export.mjs";
import { compactionSubjectOf, systemTextOf } from "./lang2/mount-reply.mjs";
import { DEFAULT_JUDGE_TIMEOUT_MS } from "./judge-exec.mjs";

const usage = "Usage: node mock2.mjs --playbook <file.md> [--playbook <file2.md>...] [--judge-timeout-ms <n>] [--cache-dir <dir>] [--no-cache]";

const here = dirname(fileURLToPath(import.meta.url));
const args = process.argv.slice(2);
const playbooks = [];
let judgeTimeoutMs = DEFAULT_JUDGE_TIMEOUT_MS;
let cacheDir = resolve(here, "../target/test-artifacts/playbook2-cache");
let cacheOn = process.env.PLAYBOOK2_CACHE !== "0";
let compileOnly = false;
let observationPath = null;
for (let i = 0; i < args.length; i += 1) {
	if (args[i] === "--playbook" && args[i + 1]) { playbooks.push(args[i + 1]); i += 1; }
	else if (args[i] === "--judge-timeout-ms" && args[i + 1]) { judgeTimeoutMs = Number(args[i + 1]); i += 1; }
	else if (args[i] === "--cache-dir" && args[i + 1]) { cacheDir = args[i + 1]; i += 1; }
	else if (args[i] === "--no-cache") cacheOn = false;
	else if (args[i] === "--compile") compileOnly = true;
	else if (args[i] === "--compile-observations" && args[i + 1]) { observationPath = args[i + 1]; i += 1; }
	else { process.stderr.write(`mock2: 未知参数 ${args[i]}\n${usage}\n`); process.exit(1); }
}
if (observationPath) {
	const outcome = exportOutcome(resolve(process.cwd(), observationPath), new Map());
	process.stdout.write(JSON.stringify(outcome));
	process.exit(0);
}

if (!playbooks.length) { process.stderr.write(`mock2: 至少一个 --playbook\n${usage}\n`); process.exit(1); }

const requestId = () => randomUUID();

const configError = (message) => {
	process.stdout.write(JSON.stringify({ error: { status: 422, code: "playbook_invalid", message } }));
	process.exit(0);
};

const unitCache = new Map();
const opts = {
	judgeTimeoutMs,
	loadUnit: (path) => loadUnit(path, unitCache),
	cwdOf: (unit) => dirname(unit.path),
	evalContext: (unit, input, visibleCount) => ({
		playbookPath: unit.path, judgeCwd: dirname(unit.path), judgeTimeoutMs,
		messages: input?.request?.context?.messages ?? [], index: visibleCount - 1,
	}),
	systemText: (input, visibleCount) => systemTextOf(input, (input?.request?.context?.messages ?? []).slice(0, visibleCount)),
	compactionSubject: (input, visibleCount) => compactionSubjectOf(input, (input?.request?.context?.messages ?? []).slice(0, visibleCount)),
};

const rootPaths = playbooks.map((p) => resolve(process.cwd(), p));
for (const path of rootPaths) {
	try {
		statSync(path);
	} catch {
		configError(`playbook 文件不存在: ${path}`);
	}
}
try {
	for (const path of rootPaths) opts.loadUnit(path);
} catch (error) {
	configError(`${error.message}`);
}

if (compileOnly) {
	process.stdout.write(JSON.stringify({ ok: true, roots: rootPaths.map((path) => ({ path, blocks: unitCache.get(path).blocks.length, labels: Object.keys(unitCache.get(path).labels) })) }));
	process.exit(0);
}

let input;
try {
	input = JSON.parse(readFileSync(0, "utf8"));
} catch (error) {
	process.stderr.write(`mock2: cannot parse stdin JSON: ${error}\n`);
	process.exit(1);
}

const rootUnits = new Map(rootPaths.map((path) => [path, unitCache.get(path)]));
const messages = input?.request?.context?.messages ?? [];
const keySpace = keySpaceOf([...unitCache.values()], input);

let session = null;
let leasedKey = null;
if (cacheOn) {
	const hit = cache.restore(cacheDir, keySpace, messages);
	if (hit) {
		let fresh = true;
		for (const [path, hash] of Object.entries(hit.continuation.unitHashes ?? {})) {
			try {
				if (opts.loadUnit(path).hash !== hash) { fresh = false; break; }
			} catch { fresh = false; break; }
		}
		if (fresh) {
			const units = new Map(rootUnits);
			for (const path of hit.continuation.unitPaths ?? []) {
				if (!units.has(path)) units.set(path, opts.loadUnit(path));
			}
			session = restoreSession(hit.continuation, units, opts);
			leasedKey = hit.key;
		}
	}
}
if (!session) session = freshSession(rootUnits, opts);

const lease = cacheOn && leasedKey ? cache.acquire(cacheDir, leasedKey, { requestId: requestId() }) : null;
let outcome;
try {
	outcome = handleRequest(session, input);
	if (outcome.error) {
		process.stderr.write(`mock2: ${outcome.error.code}: ${outcome.error.message}\n`);
		process.stdout.write(JSON.stringify({ error: outcome.error }));
		process.exitCode = 0;
		outcome = null;
	}
	if (outcome) {
		if (cacheOn) {
			cache.save(cacheDir, keySpace, messages, continuationOf(session), session.executedVolatile.length > 0, { emitted: outcome.reply?.content });
			cache.scheduleCleanup(cacheDir);
		}
		process.stdout.write(JSON.stringify(outcome.reply));
	}
} finally {
	if (cacheOn) cache.release(lease);
}
