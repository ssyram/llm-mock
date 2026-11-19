import test from 'node:test';
import assert from 'node:assert/strict';
import { sdkContext, sdkOptions } from '../context.mjs';
import { defaultSdk } from '../pi-upstream.mjs';
import { assistant } from '../../cca-replay/transcript.mjs';

const tool = (name) => ({ name, description: `synthetic ${name}`, parameters: { type: 'object', properties: {} } });
const input = (messages, api = 'pi-messages') => ({ api, model: 'test', request: { model: 'test', context: { messages }, options: {} } });
const user = { role: 'user', content: [{ text: 'synthetic task' }], timestamp: 0 };

test('native SDK system/tool deltas retain ordered guards, section removal and tool replacement', async () => {
  const { getCurrentSystemPrompt, getCurrentTools } = await import(`${defaultSdk}/../pi-ai/dist/utils/transcript.js`);
  const messages = [{ role: 'system', content: [{ text: 'base guard' }], sections: { safety: '<s>guard</s>', obsolete: 'delete' },
    toolsAdded: [tool('bash'), tool('obsolete')], timestamp: 0 }, user,
  { role: 'system', content: 'later guard', sections: { obsolete: null, task: 'new task guard' },
    toolsRemoved: [{ name: 'obsolete' }], toolsAdded: [{ ...tool('bash'), description: 'replacement' }, tool('agent')], timestamp: 0 }];
  const converted = sdkContext(input(messages));
  assert.equal(converted.messages[0].content[0].type, 'text');
  assert.equal(converted.messages[1].content[0].type, 'text');
  assert.equal(getCurrentSystemPrompt(converted.messages), 'base guard\n\nlater guard\n\n<s>guard</s>\n\nnew task guard');
  assert.deepEqual(getCurrentTools(converted.messages).map(({ name, description }) => [name, description]), [['bash', 'replacement'], ['agent', 'synthetic agent']]);
  assert.equal(messages[0].content[0].type, undefined, 'original must remain unchanged');
});

test('exact IDs recover Completions tool names; pi-messages retains actual error bit and record metadata', () => {
  const call = assistant({ content: [{ type: 'toolCall', id: 'exact-original-ID', name: 'bash', arguments: { command: 'false' } }], stopReason: 'toolUse' });
  const result = { role: 'toolResult', toolCallId: 'exact-original-ID', toolName: 'bash', isError: true,
    content: [{ text: 'synthetic failure' }], timestamp: 0, details: { exitCode: 7 } };
  const converted = sdkContext(input([user, call, result]));
  assert.equal(converted.messages[2].isError, true); assert.deepEqual(converted.messages[2].details, { exitCode: 7 });
  assert.equal(converted.messages[2].toolCallId, 'exact-original-ID');
  assert.throws(() => sdkContext(input([user, call, result], 'openai-completions')));
  const success = { ...result, isError: false, toolName: '' };
  const decodedHistory = { ...call, stopReason: 'stop' };
  const normalized = sdkContext(input([user, decodedHistory, success], 'openai-completions'));
  assert.equal(normalized.messages[2].toolName, 'bash');
  assert.equal(normalized.messages[1].stopReason, 'toolUse');
  assert.equal(decodedHistory.stopReason, 'stop', 'wire source remains unchanged');
  assert.throws(() => sdkContext(input([user, call, { ...success, toolCallId: 'changed' }])));
});

test('unsupported context, roles, grammar tools and forced options reject before provider invocation', () => {
  for (const change of [
    { role: 'custom', content: 'guard', timestamp: 0 },
    { role: 'system', content: '', toolsAdded: [{ ...tool('bash'), constrainedSampling: { mode: 'grammar' } }], timestamp: 0 },
    { role: 'system', content: '', sections: { 1: 'reorders' }, timestamp: 0 },
    { role: 'user', content: 'task', timestamp: 0, hiddenGuard: 'do not drop' },
    { role: 'user', content: [{ type: 'file', path: 'unknown' }], timestamp: 0 },
  ]) assert.throws(() => sdkContext(input([change, user])));
  const request = input([user]);
  for (const toolChoice of [{ type: 'function', name: 'bash' }, { type: 'function', function: { name: 'bash' } }, 'any', 'Required', null, true]) {
    request.request.options = { toolChoice }; assert.throws(() => sdkOptions(request, { timeoutMs: 1000 }));
  }
  request.request.options = { unknownOption: true }; assert.throws(() => sdkOptions(request, { timeoutMs: 1000 }));
  request.request.options = { reasoning: 'low', cacheRetention: 'none', maxTokens: 100 };
  const options = sdkOptions(request, { timeoutMs: 1000 });
  assert.equal(options.reasoning, 'low'); assert.equal(options.maxRetries, 0); assert.equal(options.maxTokens, 100);
});

test('auto, none and required string tool choices pass unchanged without mutating the source', () => {
  for (const toolChoice of ['auto', 'none', 'required']) {
    const request = input([user]); request.request.options = { toolChoice };
    const before = structuredClone(request);
    assert.equal(sdkOptions(request, { timeoutMs: 1000 }).toolChoice, toolChoice);
    assert.deepEqual(request, before);
  }
});
