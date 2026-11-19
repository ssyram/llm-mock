import assert from 'node:assert/strict';
import { createHash, randomUUID } from 'node:crypto';
import { realpathSync } from 'node:fs';
import { join } from 'node:path';
import { privateDirectory, privateWrite, json } from '../cca-replay/private-files.mjs';
import { sdkContext, sdkOptions } from './context.mjs';
import { failureMetadata } from './failure-metadata.mjs';

export const bridgeVersion = 'cca-record-forward/1.1.0';
export const sha256 = (value) => createHash('sha256').update(value).digest('hex');
export const safeError = (code, status = 502) => ({ error: { status, code, message: `record-forward ${code}; inspect private metadata` } });

export async function recordForward(input, config, createCaller) {
  const id = randomUUID(), directory = privateDirectory(join(realpathSync(config.records), id));
  const snapshot = { api: input.api, model: input.model, sessionSignal: input.sessionSignal ?? null, request: input.request };
  const source = json(snapshot), requestHash = sha256(source);
  let prefixHash;
  privateWrite(join(directory, 'request.json'), source);
  const startedAt = new Date().toISOString();
  let stage = 'conversion', observedFailure, responseStatuses = [];
  try {
    const context = sdkContext(input), options = sdkOptions(input, config);
    prefixHash = sha256(json(context.messages)); stage = 'initialization';
    const caller = await createCaller(config); stage = 'upstream';
    const completed = await caller.complete(context, options);
    const { assistant, usageEvents } = completed;
    responseStatuses = completed.responseStatuses ?? [];
    observedFailure = failureMetadata(assistant);
    assert.ok(assistant?.role === 'assistant' && Array.isArray(assistant.content));
    assert.ok(['stop', 'toolUse'].includes(assistant.stopReason), 'upstream failed or truncated');
    assert.ok(assistant.usage && Number.isFinite(assistant.usage.totalTokens), 'missing SDK usage');
    const wireAssistant = { ...assistant, api: input.api, model: input.model ?? input.request.model, provider: 'record-forward' };
    const completeUsage = usageEvents.some(({ usage }) => ['input_tokens', 'output_tokens', 'total_tokens'].every((key) => Number.isFinite(usage[key])));
    const pair = { schema: 'cca-record-pair/v1', bridgeVersion, id, kind: config.testOnly ? 'synthetic' : 'real',
      provenance: config.testOnly ? 'injected-test-caller' : 'installed-pi-sdk-native-provider', startedAt, completedAt: new Date().toISOString(),
      requestHash, prefixHash, upstream: caller.identity, responseStatuses, request: snapshot, assistant, wireAssistant,
      accounting: { sdkUsage: assistant.usage, tokenSource: completeUsage ? 'observed-provider-usage-event' : 'unobserved-or-partial-SDK-values-not-attested',
        costSource: 'SDK-catalog-calculation-not-billed-charge', usageEvents } };
    privateWrite(join(directory, 'pair.json'), json(pair));
    return wireAssistant;
  } catch (error) {
    privateWrite(join(directory, 'failure.json'), json({ id, bridgeVersion, requestHash, prefixHash, startedAt, failedAt: new Date().toISOString(), stage,
      status: 'failed-no-success-pair', diagnostics: observedFailure ?? failureMetadata(error), responseStatuses,
      errorDetails: 'omitted-to-avoid-credential-disclosure' }));
    return stage === 'conversion' ? safeError('unsupported_context', 422) : safeError('upstream_failed');
  }
}
