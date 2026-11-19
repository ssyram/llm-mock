import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import { mkdirSync, openSync, closeSync, writeSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { setTimeout as delay } from 'node:timers/promises';
import { options, required, readJson, fail } from './cli-options.mjs';
import { loadFixture } from './replay.mjs';
import { privateDirectory, privateWrite, repoRoot, json } from './private-files.mjs';

const quote = (value) => `'${String(value).replaceAll("'", "'\\''")}'`;

export async function startMountedScript(opts) {
  const dir = opts.existingRunDir ?? privateDirectory(opts.runDir ?? join(repoRoot, `.tmp-cca-run-${randomUUID()}`));
  const capture = join(dir, 'capture');
  if (opts.capture !== false) mkdirSync(capture, { mode: 0o700 });
  const log = openSync(join(dir, 'server.log'), 'wx', 0o600);
  const binary = resolve(process.env.MOCK_SERVER_BIN ?? join(repoRoot, 'target/debug/mock-llm-server'));
  const child = spawn(binary, ['--port', '0', '--mounts-file', join(dir, 'mounts.json'),
    ...(opts.capture === false ? [] : ['--capture-dir', capture])],
    { cwd: dir, stdio: ['ignore', 'pipe', log] });
  let address, startupError, output = '';
  child.on('error', (error) => { startupError = error; });
  child.stdout.on('data', (chunk) => {
    writeSync(log, chunk); output += chunk.toString();
    address = output.match(/listening on (http:\/\/127\.0\.0\.1:\d+)/)?.[1];
  });
  let closed = false;
  child.once('close', () => { closed = true; closeSync(log); });
  const stop = async () => {
    if (closed) return;
    child.kill('SIGTERM');
    for (let i = 0; i < 100 && !closed; i++) await delay(20);
    if (!closed) child.kill('SIGKILL');
    for (let i = 0; i < 100 && !closed; i++) await delay(20);
    assert.ok(closed, 'server failed to stop');
  };
  try {
    for (let i = 0; i < 500 && !address && !closed && !startupError; i++) await delay(20);
    assert.ok(address && !startupError && !closed, 'isolated server failed to start; inspect private log');
    const added = await fetch(`${address}/__admin/scripts`, { method: 'POST', headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ name: opts.name, command: opts.command }), signal: AbortSignal.timeout(10000) });
    assert.equal(added.status, 201, 'failed to mount script');
    const info = { directory: dir, baseUrl: `${address}/${opts.name}`, pid: child.pid };
    privateWrite(join(dir, 'run.json'), json(info));
    return { ...info, child, stop, capture };
  } catch (error) { await stop(); throw error; }
}

export async function startReplay(opts) {
  required(opts, ['fixture']);
  loadFixture(readJson(opts.fixture), readJson(opts.bindings, {}));
  const command = `${quote(process.execPath)} ${quote(join(repoRoot, 'scripts/mock-scripts/cca-replay.mjs'))} --fixture ${quote(resolve(opts.fixture))}`
    + (opts.bindings ? ` --bindings ${quote(resolve(opts.bindings))}` : '');
  return startMountedScript({ ...opts, name: 'cca-replay', command });
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  process.umask(0o077);
  try {
    const opts = options(process.argv.slice(2), ['fixture', 'bindings']);
    const server = await startReplay(opts); console.log(json({ directory: server.directory, baseUrl: server.baseUrl, pid: server.pid }));
    for (const signal of ['SIGINT', 'SIGTERM']) process.once(signal, () => { void server.stop(); });
  } catch (error) { fail(error); }
}
