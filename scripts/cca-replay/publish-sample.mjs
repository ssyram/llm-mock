import assert from 'node:assert/strict';
import { realpathSync, writeFileSync } from 'node:fs';
import { dirname, isAbsolute, relative, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { options, required, readJson, fail } from './cli-options.mjs';
import { repoRoot } from './private-files.mjs';

export function sanitizedSample(fixture) {
  assert.ok(fixture.schema === 'cca-replay/v1' && ['real', 'synthetic'].includes(fixture.source?.kind), 'invalid fixture');
  const names = new Map();
  const enums = { role: ['system', 'user', 'assistant', 'toolResult'],
    type: ['text', 'thinking', 'toolCall', 'image'], stopReason: ['stop', 'toolUse'] };
  function visit(value, key = '') {
    if (typeof value === 'string') {
      if (enums[key]?.includes(value)) return value;
      if (!value.length) return '';
      if (!names.has(value)) names.set(value, `redacted-${names.size + 1}`);
      return names.get(value);
    }
    if (typeof value === 'number') return 0;
    if (Array.isArray(value)) return value.map((item) => visit(item));
    if (value && typeof value === 'object') return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, visit(v, k)]));
    return value;
  }
  return { schema: 'cca-structural-sample/v1', replayable: false,
    source: { kind: fixture.source.kind, transformation: 'all free text and numeric data replaced; keys require manual review' },
    messages: visit(fixture.messages) };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try {
    const opts = options(process.argv.slice(2), ['fixture', 'out']); required(opts, ['fixture', 'out']);
    const target = resolve(opts.out), parent = realpathSync(dirname(target)), rel = relative(repoRoot, parent);
    assert.ok(!rel.startsWith('..') && !isAbsolute(rel), 'sample destination must stay inside repository');
    writeFileSync(target, JSON.stringify(sanitizedSample(readJson(opts.fixture)), null, 2) + '\n', { flag: 'wx', mode: 0o600 });
    console.log('Non-executable structural sample created; review keys before publication.');
  } catch (error) { fail(error); }
}
