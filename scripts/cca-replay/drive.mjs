import assert from 'node:assert/strict';
import { isAbsolute, relative, resolve } from 'node:path';
import { appendFileSync, realpathSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { isDeepStrictEqual } from 'node:util';
import { options, required, readJson, fail } from './cli-options.mjs';
import { loadFixture } from './replay.mjs';
import { semanticTranscript } from './transcript.mjs';
import { requestReplay } from './wire-client.mjs';
import { executeBash } from './bash-execution.mjs';
import { operationCoverage } from './coverage.mjs';
import { privateDirectory, privateWrite, repoRoot, json } from './private-files.mjs';

export async function drive(opts) {
  required(opts, ['url', 'fixture', 'cwd', 'bash-tool']);
  assert.ok(opts['allow-exec'], 'explicit --allow-exec required');
  const fixture = readJson(opts.fixture), messages = loadFixture(fixture, readJson(opts.bindings, {}));
  const cwd = realpathSync(resolve(opts.cwd)), rel = relative(repoRoot, cwd);
  assert.ok(!rel.startsWith('..') && !isAbsolute(rel), 'tool working directory must stay inside repository');
  const api = opts.api ?? 'openai-completions', actual = [], executions = [];
  let cursor = 0;
  while (cursor < messages.length) {
    while (cursor < messages.length && ['system', 'user'].includes(messages[cursor].role)) actual.push(structuredClone(messages[cursor++]));
    assert.equal(messages[cursor]?.role, 'assistant', 'expected next recorded assistant');
    const received = await requestReplay(opts.url, api, actual);
    opts.record?.({ type: 'response', cursor, received });
    assert.equal(received.status, 200, 'replay rejected actual transcript');
    const expected = messages[cursor++], response = received.message;
    assert.ok(isDeepStrictEqual(semanticTranscript([response], api), semanticTranscript([expected], api)), 'assistant differed from recorded response');
    assert.equal(response.stopReason, expected.stopReason, 'assistant stopReason mismatch');
    actual.push(response);
    const calls = response.content.filter((block) => block.type === 'toolCall');
    const results = new Map();
    for (const call of calls) {
      const { result, execution } = await executeBash(call, { ...opts, cwd });
      opts.record?.({ type: 'execution', execution, result });
      assert.ok(!results.has(call.id), 'duplicate host tool execution');
      results.set(call.id, { result, execution }); executions.push(execution);
    }
    for (let i = 0; i < calls.length; i++) {
      const recorded = messages[cursor++];
      assert.equal(recorded?.role, 'toolResult', 'missing recorded result');
      const observed = results.get(recorded.toolCallId);
      assert.ok(observed, 'unknown result call ID');
      assert.ok(isDeepStrictEqual(semanticTranscript([observed.result], api), semanticTranscript([recorded], api)), 'real tool result differs from trace');
      observed.execution.matched = true; actual.push(observed.result); results.delete(recorded.toolCallId);
    }
  }
  const exhausted = await requestReplay(opts.url, api, actual);
  assert.equal(exhausted.status, 409, 'exhausted trace must reject instead of always done');
  const coverage = operationCoverage(readJson(opts.coverage), executions);
  return { sourceKind: fixture.source.kind, realDataTest: fixture.source.kind === 'real' ? 'replayed caller-attested trace' : 'NOT RUN: synthetic infrastructure test only',
    api, assistants: actual.filter((m) => m.role === 'assistant').length, executions, coverage,
    exhaustedRejected: true, messages: actual };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  process.umask(0o077);
  try {
    const opts = options(process.argv.slice(2), ['url', 'fixture', 'bindings', 'cwd', 'bash-tool', 'command-key', 'api', 'coverage', 'out'], ['allow-exec']);
    required(opts, ['out']); const dir = privateDirectory(opts.out), events = `${dir}/events.jsonl`;
    privateWrite(events, '');
    opts.record = (event) => appendFileSync(events, JSON.stringify(event) + '\n');
    const report = await drive(opts); privateWrite(`${dir}/report.json`, json(report));
    console.log(json({ directory: dir, sourceKind: report.sourceKind, executions: report.executions.length, coverage: report.coverage.status, realDataTest: report.realDataTest }));
  } catch (error) { fail(error); }
}
