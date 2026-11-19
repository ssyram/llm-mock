import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdtempSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { repoRoot } from '../private-files.mjs';
import { importTrace, parseTrace } from '../import-trace.mjs';
import { bindingSpec, templatize, materialize } from '../bindings.mjs';
import { validateTranscript } from '../transcript.mjs';
import { loadFixture, replay } from '../replay.mjs';
import { sanitizedSample } from '../publish-sample.mjs';
import { operationCoverage } from '../coverage.mjs';
import { syntheticTrace, prepareSynthetic } from './synthetic-trace.mjs';

const temporary = () => mkdtempSync(join(repoRoot, '.tmp-cca-corpus-'));

test('unified JSON/JSONL import retains original bytes, pairing, provenance and private permissions', () => {
  const dir = temporary(), opts = prepareSynthetic(dir), fixture = JSON.parse(readFileSync(opts.fixture));
  const original = readFileSync(join(dir, 'source.json'));
  assert.equal(fixture.source.kind, 'synthetic');
  assert.equal(fixture.source.sha256, createHash('sha256').update(original).digest('hex'));
  assert.deepEqual(readFileSync(join(dir, 'import/source.trace')), original);
  assert.equal(fixture.counts.calls, 1); assert.equal(fixture.counts.results, 1);
  assert.equal(statSync(join(dir, 'import')).mode & 0o777, 0o700);
  assert.equal(statSync(opts.fixture).mode & 0o777, 0o600);
  const jsonl = syntheticTrace().map((message) => JSON.stringify({ capturedAt: 5, message })).join('\n');
  assert.deepEqual(parseTrace(jsonl).messages, syntheticTrace());
  assert.throws(() => importTrace({ input: join(dir, 'source.json'), out: join(dir, 'import'), kind: 'synthetic', label: 'never overwrite' }));
  assert.throws(() => importTrace({ input: join(dir, 'source.json'), out: join(repoRoot, 'not-ignored-corpus'), kind: 'synthetic', label: 'must reject' }));
});

test('explicit literal binding is required, unused/overlapping values and unknown runtime tokens fail', () => {
  const spec = bindingSpec({ TASK: { recorded: 'task-old', runtime: 'task-new', match: 'exact' }, PATH: { recorded: '/old/work', runtime: '/new/work', match: 'substring' } });
  const template = templatize(['task-old', 'cat /old/work/proof', 'task-old suffix'], spec);
  assert.deepEqual(materialize(template, { TASK: 'task-new', PATH: '/new/work' }), ['task-new', 'cat /new/work/proof', 'task-old suffix']);
  assert.throws(() => materialize(template, { TASK: 'task-new' }));
  assert.throws(() => templatize(['nothing'], spec));
  assert.throws(() => bindingSpec({ A: { recorded: '/a', runtime: '/x', match: 'substring' }, B: { recorded: '/a/b', runtime: '/z', match: 'substring' } }));
});

test('strict prefix replay rejects changed/missing results, unknown inputs, wrong IDs and exhaustion', () => {
  const messages = syntheticTrace(), fixture = { schema: 'cca-replay/v1', replayable: true, source: { kind: 'synthetic' }, messages };
  const invoke = (prefix) => replay({ api: 'pi-messages', model: 'test', request: { context: { messages: prefix } } }, fixture);
  assert.equal(invoke(messages.slice(0, 2)).stopReason, 'toolUse');
  assert.equal(invoke(messages.slice(0, 4)).stopReason, 'stop');
  for (const length of [0, 1, 3, 5]) assert.throws(() => invoke(messages.slice(0, length)));
  for (const modify of [(m) => { m[1].content = 'unknown'; }, (m) => { m[3].content[0].text = 'made-up success'; },
    (m) => { m[3].isError = true; }, (m) => { m[3].toolCallId = 'wrong'; }, (m) => { m[2].content[0].arguments.command = 'true'; }]) {
    const prefix = structuredClone(messages.slice(0, 4)); modify(prefix); assert.throws(() => invoke(prefix));
  }
  assert.throws(() => validateTranscript(messages.filter((m) => m.role !== 'toolResult')));
  const orphan = [messages[1], { role: 'toolResult', content: [], isError: false, timestamp: 0 }, messages.at(-1)];
  assert.throws(() => validateTranscript(orphan));
  const invalidRole = structuredClone(messages); invalidRole[1].content = [{ type: 'thinking', thinking: 'invalid user reasoning' }];
  assert.throws(() => validateTranscript(invalidRole));
  const sample = sanitizedSample(fixture), sampleText = JSON.stringify(sample);
  assert.equal(sample.replayable, false); assert.ok(!sampleText.includes('/recorded/work') && !sampleText.includes('synthetic-observed'));
  assert.throws(() => loadFixture(sample));
});

test('OC completed tool export requires real system context and retains tool arguments and observed output', () => {
  const messages = syntheticTrace(), call = messages[2].content[0];
  const document = { info: { id: 'oc-synthetic-only' }, messages: [
    { info: { role: 'user' }, parts: [{ type: 'text', text: messages[1].content }] },
    { info: { role: 'assistant', finish: 'tool-calls' }, parts: [{ type: 'step-start' }, { type: 'tool', callID: call.id, tool: call.name,
      state: { status: 'completed', input: call.arguments, output: messages[3].content[0].text } }, { type: 'step-finish' }] },
    { info: { role: 'assistant', finish: 'stop' }, parts: [{ type: 'text', text: messages[4].content[0].text }] },
  ] };
  assert.throws(() => parseTrace(JSON.stringify(document)));
  const parsed = parseTrace(JSON.stringify(document), [messages[0]]);
  assert.equal(parsed.format, 'oc-export'); assert.equal(validateTranscript(parsed.messages).calls, 1);
  assert.deepEqual(parseTrace(JSON.stringify(document), messages.slice(0, 2)).messages, parsed.messages);
  const changedPrefix = structuredClone(messages.slice(0, 2)); changedPrefix[1].content = 'another session';
  assert.throws(() => parseTrace(JSON.stringify(document), changedPrefix));
  const unfinished = structuredClone(document); delete unfinished.messages[2].info.finish;
  assert.throws(() => parseTrace(JSON.stringify(unfinished), [messages[0]]));
  assert.deepEqual(parsed.messages[2].content[0], call);
  assert.equal(parsed.messages[3].content[0].text, 'synthetic-observed\n');
  document.messages[1].parts[1].state.status = 'running';
  assert.throws(() => parseTrace(JSON.stringify(document), [messages[0]]));
  document.messages[1].parts[1] = { type: 'file', url: 'private' };
  assert.throws(() => parseTrace(JSON.stringify(document), [messages[0]]));
});

test('operation labels require actual executions and matched observed results, not generic success', () => {
  assert.equal(operationCoverage(undefined, []).status, 'unverified');
  const manifest = { required: ['parent-defined-operation'], operations: [{ name: 'parent-defined-operation', call: 0, tool: 'bash', commandIncludes: 'observed-subcommand', expectedExitCode: 7 }] };
  assert.throws(() => operationCoverage(manifest, []));
  const executions = [{ name: 'bash', command: 'actual observed-subcommand', matched: false, exitCode: 7 }];
  assert.throws(() => operationCoverage(manifest, executions)); executions[0].matched = true;
  assert.equal(operationCoverage(manifest, executions).status, 'passed');
  assert.equal(operationCoverage(manifest, executions).assertions[0].exitCode, 7);
  manifest.operations[0].expectedExitCode = 0;
  assert.throws(() => operationCoverage(manifest, executions));
});
