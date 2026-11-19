import assert from 'node:assert/strict';
import { isDeepStrictEqual } from 'node:util';
import { materialize } from './bindings.mjs';
import { assistant, semanticTranscript, validateTranscript } from './transcript.mjs';

export function loadFixture(fixture, values = {}) {
  assert.ok(fixture.schema === 'cca-replay/v1' && fixture.replayable === true, 'not an executable trace fixture');
  assert.ok(['real', 'synthetic'].includes(fixture.source?.kind), 'missing source provenance');
  const messages = materialize(fixture.messages, values);
  validateTranscript(messages);
  return messages;
}

export function replay(input, fixture, values = {}) {
  const api = input.api;
  assert.ok(['pi-messages', 'openai-completions'].includes(api), 'unsupported replay protocol');
  const expected = loadFixture(fixture, values), actual = input.request?.context?.messages;
  assert.ok(Array.isArray(actual), 'missing transcript');
  if (api === 'openai-completions') assert.ok(!expected.some((m) => m.role === 'toolResult' && m.isError), 'Completions cannot attest error results');
  const index = actual.length;
  assert.ok(index < expected.length && expected[index].role === 'assistant', 'trace exhausted or not an assistant boundary');
  assert.ok(isDeepStrictEqual(semanticTranscript(actual, api), semanticTranscript(expected.slice(0, index), api)), 'transcript mismatch');
  return { ...assistant(expected[index]), api, model: input.model ?? input.request.model };
}
