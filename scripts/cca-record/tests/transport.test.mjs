import test from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { failureMetadata } from '../failure-metadata.mjs';
import { defaultSdk } from '../pi-upstream.mjs';

test('recording per-request fetch honors existing HTTP proxy settings without contacting a provider', async () => {
  const requests = [], proxy = createServer((request, response) => {
    requests.push(request.url); response.end('local-proxy-evidence');
  });
  proxy.listen(0, '127.0.0.1'); await once(proxy, 'listening');
  const proxyUrl = `http://127.0.0.1:${proxy.address().port}`;
  const env = { ...process.env, HTTP_PROXY: proxyUrl, http_proxy: proxyUrl, HTTPS_PROXY: proxyUrl, https_proxy: proxyUrl, NO_PROXY: '', no_proxy: '' };
  try {
    const source = `import {createProxyFetch} from ${JSON.stringify(new URL('../proxy-fetch.mjs', import.meta.url).href)};`
      + `const transport=createProxyFetch(${JSON.stringify(defaultSdk)});try{const r=await transport.fetch("http://cca-record-forward.invalid/probe");process.stdout.write(await r.text())}finally{await transport.close()}`;
    const child = spawn(process.execPath, ['--input-type=module', '-e', source], { env, stdio: ['ignore', 'pipe', 'pipe'] });
    let stdout = '', stderr = ''; child.stdout.on('data', (data) => { stdout += data; });
    child.stderr.on('data', (data) => { stderr += data; });
    const [code] = await once(child, 'close');
    assert.equal(code, 0, stderr); assert.equal(stdout, 'local-proxy-evidence');
    assert.deepEqual(requests, ['http://cca-record-forward.invalid/probe']);
  } finally { await new Promise((resolve) => proxy.close(resolve)); }
});

test('failure classifier emits only fixed metadata, never raw errors/tokens', () => {
  assert.deepEqual(failureMetadata({ errorMessage: 'fetch failed secret-credential', stopReason: 'error' }), { category: 'transport-failed', stopReason: 'error' });
  assert.deepEqual(failureMetadata(new Error('Read-only credential storage cannot modify auth.json secret')), { category: 'credential-refresh-blocked' });
  assert.deepEqual(failureMetadata(new Error('private data')), { category: 'unclassified-upstream-failure' });
});
