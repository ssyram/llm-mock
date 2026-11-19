import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

export function options(argv, names, flags = []) {
  const result = {};
  for (let i = 0; i < argv.length; i++) {
    const key = argv[i].replace(/^--/, '');
    assert.ok(argv[i].startsWith('--') && [...names, ...flags].includes(key) && !Object.hasOwn(result, key), 'unknown/duplicate argument');
    if (flags.includes(key)) result[key] = true;
    else { assert.ok(argv[i + 1] && !argv[i + 1].startsWith('--'), 'missing argument value'); result[key] = argv[++i]; }
  }
  return result;
}

export function required(opts, keys) {
  for (const key of keys) assert.ok(opts[key], `missing --${key}`);
}

export function readJson(path, fallback) {
  return path ? JSON.parse(readFileSync(path, 'utf8')) : fallback;
}

export function fail(error) {
  const safe = error instanceof SyntaxError ? 'invalid JSON input' : error.code ? `I/O failure (${error.code})` : 'validation failed; inspect private inputs and documented contract';
  process.stderr.write(`${safe}\n`);
  process.exitCode = 1;
}
