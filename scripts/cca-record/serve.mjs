import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { mkdirSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { options, required, fail } from '../cca-replay/cli-options.mjs';
import { privateDirectory, privateWrite, repoRoot, json } from '../cca-replay/private-files.mjs';
import { startMountedScript } from '../cca-replay/serve.mjs';
import { defaultSdk, defaultProfiles } from './pi-upstream.mjs';

const quote = (value) => `'${String(value).replaceAll("'", "'\\''")}'`;
export async function startRecorder(opts) {
  required(opts, ['provider', 'model']);
  assert.equal(opts['allow-real'], true, 'explicit --allow-real required; this makes paid upstream calls');
  const directory = privateDirectory(opts.out ?? join(repoRoot, `.tmp-cca-record-${randomUUID()}`));
  const records = join(directory, 'records'); mkdirSync(records, { mode: 0o700 });
  const config = { authorizedRealCapture: true, provider: opts.provider, model: opts.model, records, cwd: repoRoot,
    sdkRoot: opts['sdk-root'] ?? defaultSdk, profiles: opts.profiles ?? defaultProfiles,
    timeoutMs: Number(opts['timeout-ms'] ?? 180000), reasoning: opts.reasoning ?? 'low' };
  assert.ok(Number.isSafeInteger(config.timeoutMs) && config.timeoutMs > 0 && config.timeoutMs <= 600000);
  const configPath = join(directory, 'forward-config.json'); privateWrite(configPath, json(config));
  const command = `${quote(process.execPath)} ${quote(join(repoRoot, 'scripts/mock-scripts/record-forward.mjs'))} --config ${quote(configPath)}`;
  const server = await startMountedScript({ existingRunDir: directory, name: 'record-forward', command, capture: false });
  const manifest = join(directory, 'manifest.json');
  privateWrite(manifest, json({ schema: 'cca-record-run/v1', ...config, directory, baseUrl: server.baseUrl, pid: server.pid,
    captureRequiresCredentials: true, replayRequiresCredentials: false, coverage: 'capture-facility-only-not-CCA',
    recordsFormat: 'records/<uuid>/request.json + pair.json (or failure.json)',
    routes: { openai: `${server.baseUrl}/v1/chat/completions`, piMessages: `${server.baseUrl}/messages` } }));
  return { ...server, records, manifest };
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  process.umask(0o077);
  try {
    const opts = options(process.argv.slice(2), ['provider', 'model', 'out', 'sdk-root', 'profiles', 'timeout-ms', 'reasoning'], ['allow-real']);
    const server = await startRecorder(opts);
    console.log(json({ directory: server.directory, baseUrl: server.baseUrl, pid: server.pid, manifest: server.manifest }));
    for (const signal of ['SIGINT', 'SIGTERM']) process.once(signal, () => { void server.stop(); });
  } catch (error) { fail(error); }
}
