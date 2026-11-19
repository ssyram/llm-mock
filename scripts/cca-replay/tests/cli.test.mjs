import test from 'node:test';
import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import { mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';
import { repoRoot } from '../private-files.mjs';
import { prepareSynthetic } from './synthetic-trace.mjs';

const run = (script, args) => spawnSync(process.execPath, [join(repoRoot, 'scripts/cca-replay', script), ...args],
  { cwd: repoRoot, encoding: 'utf8', timeout: 30000 });

test('documented importer, launcher, driver and publisher CLIs run end-to-end without provider requests', { timeout: 60000 }, async () => {
  const dir = mkdtempSync(join(repoRoot, '.tmp-cca-cli-')), prepared = prepareSynthetic(dir), imported = join(dir, 'cli-import');
  const result = run('import-trace.mjs', ['--input', join(dir, 'source.json'), '--bindings', join(dir, 'bindings.json'),
    '--out', imported, '--kind', 'synthetic', '--label', 'synthetic-command-line-only']);
  assert.equal(result.status, 0, result.stderr);
  const fixture = join(imported, 'fixture.json'), bindings = join(imported, 'runtime-bindings.json');
  const server = spawn(process.execPath, [join(repoRoot, 'scripts/cca-replay/serve.mjs'), '--fixture', fixture, '--bindings', bindings],
    { cwd: repoRoot, stdio: ['ignore', 'pipe', 'pipe'] });
  let output = '', stderr = '', info, closed = false;
  server.stdout.on('data', (chunk) => { output += chunk.toString(); try { info = JSON.parse(output); } catch {} });
  server.stderr.on('data', (chunk) => { stderr += chunk.toString(); });
  server.once('close', () => { closed = true; });
  try {
    for (let i = 0; i < 500 && !info && !closed; i++) await delay(20);
    assert.ok(info?.baseUrl, `launcher did not start: ${stderr}`);
    const manifest = join(dir, 'coverage.json');
    writeFileSync(manifest, JSON.stringify({ required: ['synthetic-proof-write'], operations: [
      { name: 'synthetic-proof-write', call: 0, tool: 'bash', commandIncludes: 'proof.txt', expectedExitCode: 0, outputIncludes: 'synthetic-observed' },
    ] }), { mode: 0o600 });
    const evidence = join(dir, 'driver');
    const driven = run('drive.mjs', ['--url', info.baseUrl, '--fixture', fixture, '--bindings', bindings,
      '--cwd', prepared.cwd, '--bash-tool', 'bash', '--command-key', 'command', '--allow-exec', '--api', 'openai-completions',
      '--coverage', manifest, '--out', evidence]);
    assert.equal(driven.status, 0, driven.stderr);
    const report = JSON.parse(readFileSync(join(evidence, 'report.json')));
    assert.equal(report.coverage.status, 'passed'); assert.equal(report.exhaustedRejected, true);
    assert.equal(report.sourceKind, 'synthetic'); assert.match(report.realDataTest, /NOT RUN/);
    assert.ok(readFileSync(join(evidence, 'events.jsonl'), 'utf8').includes('synthetic-observed'));
    const published = run('publish-sample.mjs', ['--fixture', fixture, '--out', join(dir, 'structural.json')]);
    assert.equal(published.status, 0, published.stderr);
    assert.equal(JSON.parse(readFileSync(join(dir, 'structural.json'))).replayable, false);
    const repeated = run('publish-sample.mjs', ['--fixture', fixture, '--out', join(dir, 'structural.json')]);
    assert.notEqual(repeated.status, 0, 'existing sample must never be overwritten');
    console.log(JSON.stringify({ evidence: 'SYNTHETIC CLI ONLY', directory: dir, serverDirectory: info.directory }));
  } finally {
    server.kill('SIGTERM');
    for (let i = 0; i < 250 && !closed; i++) await delay(20);
    if (!closed) server.kill('SIGKILL');
    assert.ok(closed, 'launcher and its child should shut down');
  }
});
