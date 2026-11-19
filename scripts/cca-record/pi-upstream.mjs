import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { createProxyFetch } from './proxy-fetch.mjs';

export const defaultSdk = join(homedir(), '.pi/agent/install/releases/1.4.0/node_modules/@earendil-works/pi-coding-agent');
export const defaultProfiles = join(homedir(), '.pi/agent/extensions/provider-profiles/index.ts');

export async function createUpstream(config) {
  const root = config.sdkRoot ?? defaultSdk;
  assert.equal(JSON.parse(readFileSync(join(root, 'package.json'))).version, '1.4.0', 'SDK pin mismatch');
  const load = (path) => import(pathToFileURL(join(root, 'dist/core', path)).href);
  const [{ ModelRuntime }, { ModelRegistry }, { ReadOnlyAuthStorage }, { InMemoryCodingAgentModelsStore }] = await Promise.all([
    load('model-runtime.js'), load('model-registry.js'), load('auth-storage.js'), load('models-store.js'),
  ]);
  const runtime = await ModelRuntime.create({ credentials: new ReadOnlyAuthStorage(),
    modelsStore: new InMemoryCodingAgentModelsStore(), allowModelNetwork: false });
  const registry = new ModelRegistry(runtime);
  if (!registry.find(config.provider, config.model)) {
    const { createExtensionRuntime, loadExtensions } = await load('extensions/loader.js');
    const extensions = createExtensionRuntime();
    extensions.registerNativeProvider = (provider) => { if (provider.id === config.provider) runtime.registerNativeProvider(provider); };
    const loaded = await loadExtensions([config.profiles ?? defaultProfiles], config.cwd, undefined, extensions);
    assert.equal(loaded.errors.length, 0, 'provider extension failed');
    assert.equal(extensions.pendingProviderRegistrations.length, 0, 'legacy provider registration unsupported');
    await runtime.refresh({ allowNetwork: false });
  }
  const model = registry.find(config.provider, config.model);
  assert.ok(model && registry.hasConfiguredAuth(model), 'explicit upstream model/auth unavailable');
  assert.equal(model.api, 'openai-codex-responses', 'usage observer currently supports Codex Responses only');
  return {
    identity: { provider: model.provider, model: model.id, api: model.api, sdkVersion: '1.4.0' },
    async complete(context, options) {
      const usageEvents = [], responseStatuses = [], transport = createProxyFetch(root);
      try {
      const stream = registry.streamSimple(model, context, { ...options, fetch: transport.fetch,
        onResponse: (response) => { responseStatuses.push(response.status); }, onProviderStreamEvent: (event) => {
        const raw = event?.response?.usage;
        if (!raw) return;
        const usage = {};
        for (const key of ['input_tokens', 'output_tokens', 'total_tokens']) if (Number.isFinite(raw[key])) usage[key] = raw[key];
        for (const [key, names] of [['input_tokens_details', ['cached_tokens', 'cache_write_tokens']], ['output_tokens_details', ['reasoning_tokens']]]) {
          if (raw[key]) usage[key] = Object.fromEntries(names.filter((name) => Number.isFinite(raw[key][name])).map((name) => [name, raw[key][name]]));
        }
        usageEvents.push({ event: event.type, usage });
      } });
      const assistant = await stream.result();
      return { assistant, usageEvents, responseStatuses };
      } finally { await transport.close(); }
    },
  };
}
