import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { mkdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { options, required, fail } from '../cca-replay/cli-options.mjs';
import { privateDirectory, privateWrite, json } from '../cca-replay/private-files.mjs';
import { requestReplay } from '../cca-replay/wire-client.mjs';
import { executeBash } from '../cca-replay/bash-execution.mjs';
import { startReplay } from '../cca-replay/serve.mjs';
import { drive } from '../cca-replay/drive.mjs';
import { readPairs, assemble } from './assemble.mjs';

process.umask(0o077);
try {
  const opts = options(process.argv.slice(2), ['url', 'records', 'out', 'resume-first', 'marker'], ['allow-exec', 'allow-real']);
  required(opts, ['url', 'records', 'out']);
  assert.ok(opts['allow-exec'] && opts['allow-real'], 'explicit real call and tool execution authorization required');
  const directory = privateDirectory(opts.out), cwd = join(directory, 'capture-work'); mkdirSync(cwd, { mode: 0o700 });
  const marker = opts.marker ?? `real-capture-${randomUUID()}`;
  assert.ok(/^real-capture-[a-f0-9-]{36}$/.test(marker), 'proof marker format required');
  const command = `printf '%s\\n' '${marker}' > marker.txt; cat marker.txt`;
  let messages = [
    { role: 'system', content: 'You are validating a real recording bridge. Follow the user exactly. Use only the declared bash tool. Never invent tool output. Do not run extra commands.',
      toolsAdded: [{ name: 'bash', description: 'Execute a Bash command in an isolated working directory and return its actual stdout/stderr.',
        parameters: { type: 'object', properties: { command: { type: 'string' } }, required: ['command'], additionalProperties: false } }], timestamp: 0 },
    { role: 'user', content: `First make exactly one bash tool call with command exactly: ${command}\nAfter the actual tool result arrives, reply with exactly its marker text and no other words.`, timestamp: 0 },
  ];
  const existing = readPairs(opts.records), before = new Set(existing.map(({ pair }) => pair.id));
  let first;
  if (opts['resume-first']) {
    const saved = existing.find(({ pair }) => pair.id === opts['resume-first'])?.pair;
    assert.ok(saved && saved.kind === 'real' && saved.request.api === 'openai-completions', 'resume requires actual captured first pair');
    messages = structuredClone(saved.request.request.context.messages); before.delete(saved.id);
    first = { status: 200, message: saved.wireAssistant };
  } else first = await requestReplay(opts.url, 'openai-completions', messages, { timeoutMs: 190000 });
  assert.equal(first.status, 200, 'real first call failed; no automatic retry');
  privateWrite(join(directory, 'first-wire-response.json'), json(first.message));
  assert.equal(first.message.stopReason, 'toolUse');
  const calls = first.message.content.filter((block) => block.type === 'toolCall');
  assert.equal(calls.length, 1, 'expected one genuine model toolCall');
  assert.equal(calls[0].name, 'bash'); assert.equal(calls[0].arguments.command, command, 'refuse unexpected command');
  const observed = await executeBash(calls[0], { cwd, 'bash-tool': 'bash', 'allow-exec': true });
  privateWrite(join(directory, 'actual-capture-execution.json'), json(observed));
  assert.equal(observed.execution.exitCode, 0); assert.equal(observed.execution.stdout, `${marker}\n`);
  assert.equal(readFileSync(join(cwd, 'marker.txt'), 'utf8'), `${marker}\n`);
  messages.push(first.message, observed.result);
  const second = await requestReplay(opts.url, 'openai-completions', messages, { timeoutMs: 190000 });
  assert.equal(second.status, 200, 'real second call failed; no automatic retry');
  privateWrite(join(directory, 'final-wire-response.json'), json(second.message));
  assert.equal(second.message.stopReason, 'stop');
  assert.equal(second.message.content.filter((block) => block.type === 'text').map((block) => block.text).join('').trim(), marker);
  const pairs = readPairs(opts.records).filter(({ pair }) => !before.has(pair.id));
  assert.equal(pairs.length, 2, 'expected exactly two newly captured requests');
  assert.ok(pairs.every(({ pair }) => pair.kind === 'real' && pair.provenance === 'installed-pi-sdk-native-provider'));
  const terminal = pairs.find(({ pair }) => pair.wireAssistant.stopReason === 'stop').pair.id;
  const fixtureDir = join(directory, 'fixture');
  const imported = assemble({ records: opts.records, terminal, out: fixtureDir, label: 'real-model-bash-capture-facility-proof' });
  const replayWork = join(directory, 'replay-work'); mkdirSync(replayWork, { mode: 0o700 });
  const fixture = join(fixtureDir, 'fixture.json'), replay = await startReplay({ fixture });
  let report;
  try {
    report = await drive({ fixture, cwd: replayWork, url: replay.baseUrl, api: 'openai-completions', 'bash-tool': 'bash', 'allow-exec': true,
      record: (event) => privateWrite(join(directory, `replay-event-${randomUUID()}.json`), json(event)) });
    assert.equal(readFileSync(join(replayWork, 'marker.txt'), 'utf8'), `${marker}\n`);
    privateWrite(join(directory, 'replay-report.json'), json(report));
  } finally { await replay.stop(); }
  const summary = { status: 'passed', scope: 'real-capture-facility-only-not-CCA', api: 'openai-completions', directory,
    originalToolId: calls[0].id, terminal, modelCalls: 2, resumedFirstPair: opts['resume-first'] ?? null,
    actualBashCaptureExecutions: 1, actualBashReplayExecutions: report.executions.length,
    replayMatched: report.executions.every((execution) => execution.matched), exhaustedRejected: report.exhaustedRejected,
    businessCoverage: report.coverage.status, imported, replayDirectory: replay.directory,
    usage: pairs.map(({ pair }) => ({ id: pair.id, upstream: pair.upstream, accounting: pair.accounting })) };
  privateWrite(join(directory, 'proof.json'), json(summary));
  console.log(json({ status: summary.status, scope: summary.scope, directory, terminal, modelCalls: 2, actualBashExecutions: 2, replayMatched: true }));
} catch (error) { fail(error); }
