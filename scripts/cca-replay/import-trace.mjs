import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { isDeepStrictEqual } from 'node:util';
import { bindingSpec, templatize } from './bindings.mjs';
import { fromOcExport } from './oc-export.mjs';
import { assistant, semanticTranscript, validateTranscript } from './transcript.mjs';
import { options, required, readJson, fail } from './cli-options.mjs';
import { privateDirectory, privateWrite, json } from './private-files.mjs';

export function parseTrace(raw, prefix) {
  let value, format;
  try { value = JSON.parse(raw); format = 'unified-json'; }
  catch { value = raw.split(/\r?\n/).filter((line) => line.trim()).map((line) => JSON.parse(line)); format = 'unified-jsonl'; }
  if (!Array.isArray(value) && value.info && Array.isArray(value.messages)) {
    assert.ok(Array.isArray(prefix), 'OC needs recorded request context');
    const firstUser = prefix.findIndex((message) => message.role === 'user');
    const systems = firstUser < 0 ? prefix : prefix.slice(0, firstUser);
    const messages = fromOcExport(value, systems);
    if (firstUser >= 0) {
      assert.ok(prefix.slice(firstUser).every((message) => message.role === 'user'), 'prefix must be an initial request');
      assert.ok(isDeepStrictEqual(semanticTranscript(prefix, 'pi-messages'), semanticTranscript(messages.slice(0, prefix.length), 'pi-messages')), 'OC initial request/user mismatch');
    }
    return { messages, format: 'oc-export' };
  }
  assert.ok(!prefix, 'prefix is only accepted for OC exports');
  const rows = Array.isArray(value) ? value : value.messages;
  assert.ok(Array.isArray(rows), 'expected unified Message corpus');
  const messages = rows.map((row) => row.message ?? row).map((message) => message.role === 'assistant' ? assistant(message) : message);
  return { messages, format };
}

export function importTrace(opts) {
  required(opts, ['input', 'out', 'kind', 'label']);
  assert.ok(['real', 'synthetic'].includes(opts.kind), 'kind must be real/synthetic');
  const raw = readFileSync(opts.input), prefixRaw = opts.prefix ? readFileSync(opts.prefix) : undefined;
  const prefixValue = prefixRaw ? JSON.parse(prefixRaw) : undefined;
  const prefix = prefixValue?.request?.context?.messages ?? prefixValue?.context?.messages ?? prefixValue?.messages ?? prefixValue;
  const parsed = parseTrace(raw.toString('utf8'), prefix);
  const counts = validateTranscript(parsed.messages), spec = bindingSpec(readJson(opts.bindings, {}));
  const messages = templatize(parsed.messages, spec);
  const hash = (bytes) => createHash('sha256').update(bytes).digest('hex');
  const fixture = { schema: 'cca-replay/v1', replayable: true,
    source: { kind: opts.kind, label: opts.label, format: parsed.format, sha256: hash(raw),
      ...(prefixRaw ? { prefixSha256: hash(prefixRaw) } : {}), importedAt: new Date().toISOString(),
      provenance: 'caller-attested; import does not establish a new model run',
      usageProjection: parsed.format === 'oc-export' ? 'OC accounting retained in original source; unified usage is zero, not a claimed billing conversion' : 'zero defaults only where unified usage metadata is absent' },
    bindings: Object.keys(spec), counts, messages };
  const dir = privateDirectory(opts.out);
  privateWrite(join(dir, 'source.trace'), raw);
  if (prefixRaw) privateWrite(join(dir, 'source-prefix.json'), prefixRaw);
  if (opts.bindings) privateWrite(join(dir, 'source-bindings.json'), readFileSync(opts.bindings));
  privateWrite(join(dir, 'fixture.json'), json(fixture));
  privateWrite(join(dir, 'runtime-bindings.json'), json(Object.fromEntries(Object.entries(spec).map(([key, item]) => [key, item.runtime]))));
  return { directory: dir, sourceKind: opts.kind, counts };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try { console.log(json(importTrace(options(process.argv.slice(2), ['input', 'out', 'kind', 'label', 'prefix', 'bindings'])))); }
  catch (error) { fail(error); }
}
