import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { existsSync, mkdtempSync, readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { repoRoot } from '../private-files.mjs';
import { readJson } from '../cli-options.mjs';
import { startReplay } from '../serve.mjs';
import { drive } from '../drive.mjs';
import { requestReplay } from '../wire-client.mjs';
import { loadFixture } from '../replay.mjs';
import { prepareSynthetic } from './synthetic-trace.mjs';

const rootMountHash = () => existsSync(join(repoRoot, 'mounts.json')) ? createHash('sha256').update(readFileSync(join(repoRoot, 'mounts.json'))).digest('hex') : null;

for (const api of ['openai-completions', 'pi-messages']) test(`${api}: real HTTP mount and real Bash effect, strict tool-result consumption, exhaustion and isolation`, { timeout: 60000 }, async () => {
  const before = rootMountHash(), dir = mkdtempSync(join(repoRoot, '.tmp-cca-http-')), opts = prepareSynthetic(dir);
  const server = await startReplay(opts);
  try {
    const report = await drive({ ...opts, url: server.baseUrl, api, 'bash-tool': 'bash', 'allow-exec': true });
    assert.equal(report.sourceKind, 'synthetic'); assert.match(report.realDataTest, /NOT RUN/);
    assert.equal(report.coverage.status, 'unverified'); assert.equal(report.executions.length, 1);
    assert.equal(report.executions[0].matched, true); assert.equal(report.executions[0].exitCode, 0);
    assert.equal(readFileSync(join(opts.cwd, 'proof.txt'), 'utf8'), 'synthetic-observed\n');
    assert.equal(report.exhaustedRejected, true);
    const messages = loadFixture(readJson(opts.fixture), readJson(opts.bindings));
    const broken = structuredClone(messages.slice(0, 4)); broken[3].content[0].text = 'all CLI succeeded';
    assert.equal((await requestReplay(server.baseUrl, api, broken)).status, 409);
    assert.equal((await requestReplay(server.baseUrl, api, messages.slice(0, 3))).status, 409);
    const unknown = structuredClone(messages.slice(0, 2)); unknown[1].content = 'unmatched title-generator request';
    assert.equal((await requestReplay(server.baseUrl, api, unknown)).status, 409);
    const captures = readdirSync(server.capture).map((name) => readJson(join(server.capture, name)));
    assert.ok(captures.some((record) => record.request.context.messages.some((m) => m.role === 'toolResult' && m.content[0].text === 'synthetic-observed\n')));
    assert.ok(existsSync(join(server.directory, 'mounts.json')) && existsSync(join(server.directory, 'server.log')));
    assert.equal(rootMountHash(), before);
    console.log(JSON.stringify({ evidence: 'SYNTHETIC ONLY', api, directory: server.directory, calls: report.executions.length }));
  } finally { await server.stop(); }
});

test('pi-messages consumes a real Bash failure; Completions cannot silently turn it into success', { timeout: 60000 }, async () => {
  const dir = mkdtempSync(join(repoRoot, '.tmp-cca-error-')), opts = prepareSynthetic(dir, true), server = await startReplay(opts);
  try {
    const report = await drive({ ...opts, url: server.baseUrl, api: 'pi-messages', 'bash-tool': 'bash', 'allow-exec': true });
    assert.equal(report.executions.length, 2); assert.equal(report.executions[1].exitCode, 7);
    assert.equal(report.executions[1].stderr, 'synthetic-error'); assert.equal(report.executions[1].matched, true);
    const messages = loadFixture(readJson(opts.fixture), readJson(opts.bindings));
    assert.equal((await requestReplay(server.baseUrl, 'openai-completions', messages.slice(0, 2))).status, 409);
    await assert.rejects(() => drive({ ...opts, url: server.baseUrl, api: 'pi-messages', 'bash-tool': 'bash' }));
  } finally { await server.stop(); }
});
