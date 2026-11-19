import assert from 'node:assert/strict';
import { mkdirSync, realpathSync, writeFileSync } from 'node:fs';
import { dirname, isAbsolute, relative, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { execFileSync } from 'node:child_process';

export const repoRoot = realpathSync(fileURLToPath(new URL('../../', import.meta.url)));
export const json = (value) => JSON.stringify(value, null, 2) + '\n';

export function privateDirectory(path) {
  const target = resolve(path), rel = relative(repoRoot, target);
  assert.ok(rel && !rel.startsWith('..') && !isAbsolute(rel), 'private directory must be inside repository');
  const parent = realpathSync(dirname(target));
  const parentRel = relative(repoRoot, parent);
  assert.ok(!parentRel.startsWith('..') && !isAbsolute(parentRel), 'private directory parent escapes repository');
  try { execFileSync('git', ['check-ignore', '-q', '--', `${rel}/probe`], { cwd: repoRoot, stdio: 'ignore' }); }
  catch { throw new Error('private directory must be git-ignored'); }
  mkdirSync(target, { mode: 0o700 });
  return target;
}

export function privateWrite(path, content) {
  writeFileSync(path, content, { mode: 0o600, flag: 'wx' });
}
