import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, mkdirSync, readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { recordForward } from '../record.mjs';
import { assemble, readPairs } from '../assemble.mjs';
import { repoRoot } from '../../cca-replay/private-files.mjs';
import { assistant } from '../../cca-replay/transcript.mjs';

const input = (messages) => ({ api: 'pi-messages', keyId: 'must-not-be-recorded', model: 'wire-model',
  request: { model: 'wire-model', context: { messages }, options: {} } });
const user = { role: 'user', content: 'synthetic task', timestamp: 0 };
const setup = () => {
  const root = mkdtempSync(join(repoRoot, '.tmp-cca-pairs-')), records = join(root, 'records'); mkdirSync(records, { mode: 0o700 });
  return { root, records, timeoutMs: 5000, testOnly: true };
};
const caller = (message, observed = true) => async () => ({ identity: { provider: 'injected-synthetic', model: 'fake' },
  complete: async () => ({ assistant: message, usageEvents: observed ? [{ event: 'response.completed', usage: { total_tokens: 2 } }] : [] }) });

test('paired records exclude credentials, preserve upstream/wire identity and label usage source accurately', async () => {
  const config = setup(), actual = assistant({ api: 'upstream-api', provider: 'synthetic-upstream', model: 'synthetic-model',
    content: [{ type: 'text', text: 'synthetic final' }], stopReason: 'stop' });
  const wire = await recordForward(input([user]), config, caller(actual, false));
  assert.equal(wire.api, 'pi-messages'); assert.equal(wire.model, 'wire-model');
  const [{ pair }] = readPairs(config.records);
  assert.equal(pair.kind, 'synthetic'); assert.equal(pair.assistant.api, 'upstream-api');
  assert.equal(pair.accounting.tokenSource, 'unobserved-or-partial-SDK-values-not-attested');
  const directory = join(config.records, pair.id);
  assert.equal(statSync(directory).mode & 0o777, 0o700);
  for (const name of ['request.json', 'pair.json']) {
    assert.equal(statSync(join(directory, name)).mode & 0o777, 0o600);
    assert.ok(!readFileSync(join(directory, name), 'utf8').includes('must-not-be-recorded'));
  }
  const assembled = assemble({ records: config.records, terminal: pair.id, out: join(config.root, 'fixture'), label: 'synthetic-unit' });
  assert.equal(assembled.sourceKind, 'synthetic');
  const prefix = JSON.parse(readFileSync(join(config.root, 'fixture/source-prefix.json')));
  assert.deepEqual(prefix.request.context.messages, [user]);
});

test('upstream failure creates metadata only, invalid input invokes no provider, and neither returns done', async () => {
  const config = setup();
  const failure = await recordForward(input([user]), config, async () => { throw new Error('secret-token-NEVER-LOG'); });
  assert.equal(failure.error.code, 'upstream_failed');
  const directory = join(config.records, readdirSync(config.records)[0]);
  const raw = readFileSync(join(directory, 'failure.json'), 'utf8');
  assert.ok(!raw.includes('secret-token')); assert.equal(readPairs(config.records).length, 0);
  let invoked = false;
  const rejected = await recordForward(input([{ ...user, role: 'unsupported' }]), config, async () => { invoked = true; });
  assert.equal(rejected.error.status, 422); assert.equal(invoked, false);
});

test('assembly uses exact full prefixes/tool IDs, isolates auxiliary branches and rejects duplicate roots or tampering', async () => {
  const config = setup();
  const tool = assistant({ content: [{ type: 'toolCall', id: 'original-call-ID', name: 'bash', arguments: { command: 'printf synthetic' } }], stopReason: 'toolUse' });
  const first = await recordForward(input([user]), config, caller(tool));
  const result = { role: 'toolResult', toolCallId: 'original-call-ID', toolName: 'bash', content: [{ type: 'text', text: 'synthetic' }], isError: false, timestamp: 0 };
  const final = assistant({ content: [{ type: 'text', text: 'synthetic final' }], stopReason: 'stop' });
  await recordForward(input([user, first, result]), config, caller(final));
  await recordForward(input([{ ...user, content: 'unrelated title request' }]), config, caller(final));
  const pairs = readPairs(config.records), terminal = pairs.find(({ pair }) => pair.request.request.context.messages.length === 3).pair.id;
  assert.ok(pairs.every(({ pair }) => pair.accounting.tokenSource === 'unobserved-or-partial-SDK-values-not-attested'), 'partial usage must not attest zero placeholders');
  const opts = { records: config.records, terminal, label: 'synthetic-branch', out: join(config.root, 'assembled') };
  assert.equal(assemble(opts).pairs, 2);
  await recordForward(input([user]), config, caller(tool));
  assert.throws(() => assemble({ ...opts, out: join(config.root, 'ambiguous') }), /ambiguous/);
  const rootId = pairs.find(({ pair }) => pair.wireAssistant.stopReason === 'toolUse').pair.id;
  assert.equal(assemble({ ...opts, chain: `${rootId},${terminal}`, out: join(config.root, 'explicit') }).pairs, 2);
  const file = join(config.records, terminal, 'request.json');
  const raw = readFileSync(file, 'utf8'); writeFileSync(file, raw.replace('synthetic task', 'tampered task'));
  assert.throws(() => readPairs(config.records), /changed/);
});
