import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, mkdirSync, readFileSync, readdirSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { sdkContext } from '../context.mjs';
import { bridgeVersion, recordForward, sha256 } from '../record.mjs';
import { assistant } from '../../cca-replay/transcript.mjs';
import { repoRoot } from '../../cca-replay/private-files.mjs';

const originals = process.env.CCA_REQUIRED_CAPTURE_PAIRS;
const cases = [
  { id: '96eee359-daa2-4a9d-a2d3-d22d5ba775e2', hash: '67d2cb7ebd8c059b3d73d80903b8647efec913d75b4698fbb9b0e7be6e3c752d', keys: ['action', 'reason'] },
  { id: 'cce55278-9c49-4409-a7a0-520ef404d72e', hash: '4e9792507314273258f50c341b7c5f1fed2cafdf9e953c9f031af2ae4c0aeb6c', keys: ['checks', 'overall_passed', 'blocking_issues', 'summary'] },
];
function setup() {
  const root = mkdtempSync(join(repoRoot, '.tmp-cca-required-test-')), records = join(root, 'records');
  mkdirSync(records, { mode: 0o700 });
  return { records, timeoutMs: 1000, testOnly: true };
}
for (const original of cases) test(`private original ${original.id}: offline conversion and caller preserve required`, { skip: !originals }, async () => {
  const raw = readFileSync(join(resolve(originals), original.id, 'request.json'), 'utf8');
  assert.equal(sha256(raw), original.hash, 'must test the unmodified actual request');
  const input = JSON.parse(raw), before = structuredClone(input), expected = sdkContext(input);
  assert.equal(input.api, 'openai-completions'); assert.equal(input.request.options.toolChoice, 'required');
  const tool = expected.messages.flatMap((message) => message.toolsAdded ?? []).find(({ name }) => name === 'StructuredOutput');
  assert.deepEqual(tool.parameters.required, original.keys);
  const config = setup(); let received = false;
  const response = await recordForward(input, config, async () => ({
    identity: { provider: 'injected-synthetic-offline-only', model: 'no-provider-call' },
    complete: async (context, options) => {
      received = true; assert.deepEqual(context, expected); assert.equal(options.toolChoice, 'required');
      assert.equal(options.maxTokens, input.request.options.maxTokens); assert.equal(options.sessionId, input.request.options.sessionId);
      return { assistant: assistant({ content: [{ type: 'text', text: 'synthetic offline test only' }], stopReason: 'stop' }), usageEvents: [], responseStatuses: [] };
    },
  }));
  assert.ok(received); assert.equal(response.role, 'assistant'); assert.deepEqual(input, before);
  const directory = join(config.records, readdirSync(config.records)[0]);
  const pair = JSON.parse(readFileSync(join(directory, 'pair.json'), 'utf8'));
  assert.equal(pair.kind, 'synthetic'); assert.equal(pair.bridgeVersion, bridgeVersion);
  assert.equal(pair.requestHash, original.hash); assert.deepEqual(pair.responseStatuses, []);
});

test('required does not bypass grammar, forced-function, or unknown-option rejection before caller initialization', async () => {
  const base = { api: 'openai-completions', model: 'test', request: { model: 'test', context: { messages: [
    { role: 'user', content: 'synthetic boundary test', timestamp: 0 },
  ] }, options: { toolChoice: 'required' } } };
  const grammar = structuredClone(base);
  grammar.request.context.messages.unshift({ role: 'system', content: '', timestamp: 0, toolsAdded: [
    { name: 'StructuredOutput', description: 'synthetic', parameters: { type: 'object' }, constrainedSampling: { mode: 'grammar' } },
  ] });
  const forced = structuredClone(base); forced.request.options.toolChoice = { type: 'function', function: { name: 'StructuredOutput' } };
  const unknown = structuredClone(base); unknown.request.options.unknownOption = true;
  for (const input of [grammar, forced, unknown]) {
    const config = setup(); let invoked = false;
    const response = await recordForward(input, config, async () => { invoked = true; throw new Error('must not initialize'); });
    assert.equal(invoked, false); assert.equal(response.error.status, 422); assert.equal(response.error.code, 'unsupported_context');
    const directory = join(config.records, readdirSync(config.records)[0]);
    assert.deepEqual(readdirSync(directory).sort(), ['failure.json', 'request.json']);
    const failure = JSON.parse(readFileSync(join(directory, 'failure.json'), 'utf8'));
    assert.equal(failure.stage, 'conversion'); assert.equal(failure.bridgeVersion, bridgeVersion); assert.deepEqual(failure.responseStatuses, []);
  }
});
