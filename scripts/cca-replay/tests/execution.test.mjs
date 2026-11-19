import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { repoRoot } from '../private-files.mjs';
import { executeBash } from '../bash-execution.mjs';
import { startReplay } from '../serve.mjs';
import { drive } from '../drive.mjs';
import { prepareSynthetic } from './synthetic-trace.mjs';

test('Bash adapter preserves UTF-8 split across OS reads and refuses execution without authorization', async () => {
  const cwd = mkdtempSync(join(repoRoot, '.tmp-cca-utf8-'));
  const command = `${JSON.stringify(process.execPath)} -e 'process.stdout.write(Buffer.from([228]));setTimeout(()=>process.stdout.write(Buffer.from([184,173])),20)'`;
  const call = { id: 'utf8-only', name: 'bash', arguments: { command } };
  await assert.rejects(() => executeBash(call, { cwd, 'bash-tool': 'bash' }));
  const observed = await executeBash(call, { cwd, 'bash-tool': 'bash', 'allow-exec': true });
  assert.equal(observed.result.content[0].text, '中');
  assert.equal(observed.execution.exitCode, 0);
});

test('driver fails on genuinely unexpected tool output and retains the observed execution before assertion', { timeout: 60000 }, async () => {
  const dir = mkdtempSync(join(repoRoot, '.tmp-cca-mismatch-')), prepared = prepareSynthetic(dir);
  const fixture = JSON.parse(readFileSync(prepared.fixture)); fixture.messages[3].content[0].text = 'pretend-success\n';
  const modified = join(dir, 'mismatch-fixture.json');
  writeFileSync(modified, JSON.stringify(fixture), { flag: 'wx', mode: 0o600 });
  const opts = { ...prepared, fixture: modified }, server = await startReplay(opts), events = [];
  try {
    await assert.rejects(() => drive({ ...opts, url: server.baseUrl, api: 'pi-messages', 'bash-tool': 'bash',
      'allow-exec': true, record: (event) => events.push(event) }), /real tool result differs/);
    const observed = events.find((event) => event.type === 'execution');
    assert.equal(observed.result.content[0].text, 'synthetic-observed\n');
    assert.equal(observed.execution.matched, false);
    assert.equal(readFileSync(join(prepared.cwd, 'proof.txt'), 'utf8'), 'synthetic-observed\n');
  } finally { await server.stop(); }
});
