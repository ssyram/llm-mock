import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { join } from 'node:path';

export function createProxyFetch(sdkRoot) {
  const require = createRequire(join(sdkRoot, 'package.json'));
  assert.equal(require('undici/package.json').version, '8.10.2', 'installed SDK transport dependency pin mismatch');
  const { fetch, EnvHttpProxyAgent } = require('undici');
  const dispatcher = new EnvHttpProxyAgent();
  return { fetch: (input, init) => fetch(input, { ...init, dispatcher }), close: () => dispatcher.close() };
}
