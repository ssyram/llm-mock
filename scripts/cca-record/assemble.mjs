import assert from 'node:assert/strict';
import { readFileSync, readdirSync, existsSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { isDeepStrictEqual } from 'node:util';
import { options, required, readJson, fail } from '../cca-replay/cli-options.mjs';
import { privateDirectory, privateWrite, json } from '../cca-replay/private-files.mjs';
import { importTrace } from '../cca-replay/import-trace.mjs';
import { semanticTranscript, validateTranscript } from '../cca-replay/transcript.mjs';
import { sdkContext } from './context.mjs';
import { sha256 } from './record.mjs';

export function readPairs(records) {
  return readdirSync(records).filter((name) => /^[a-f0-9-]{36}$/.test(name)).flatMap((name) => {
    const path = join(records, name, 'pair.json');
    if (!existsSync(path)) return [];
    const raw = readFileSync(path), pair = JSON.parse(raw);
    assert.ok(pair.schema === 'cca-record-pair/v1' && pair.id === name, 'invalid pair');
    assert.equal(sha256(readFileSync(join(records, name, 'request.json'))), pair.requestHash, 'request snapshot changed');
    assert.equal(sha256(json(pair.request)), pair.requestHash, 'pair request changed');
    assert.equal(sha256(json(sdkContext(pair.request).messages)), pair.prefixHash, 'prefix changed');
    return [{ pair, raw, requestRaw: readFileSync(join(records, name, 'request.json')) }];
  });
}
const same = (left, right, api) => isDeepStrictEqual(semanticTranscript(left, api), semanticTranscript(right, api));

export function assemble(opts) {
  required(opts, ['records', 'terminal', 'out', 'label']);
  const records = readPairs(opts.records), selected = records.find(({ pair }) => pair.id === opts.terminal);
  assert.ok(selected, 'terminal successful pair not found');
  const terminal = selected.pair, api = terminal.request.api;
  assert.equal(terminal.wireAssistant.stopReason, 'stop', 'terminal must have observed final stop');
  const messages = sdkContext(terminal.request).messages, chain = [];
  const explicit = opts.chain ? opts.chain.split(',') : undefined;
  for (let index = 0; index < messages.length; index++) {
    if (messages[index].role !== 'assistant') continue;
    const matches = records.filter(({ pair }) => pair.request.api === api && pair.request.model === terminal.request.model
      && same(sdkContext(pair.request).messages, messages.slice(0, index), api)
      && same([pair.wireAssistant], [messages[index]], api)
      && (!explicit || explicit.includes(pair.id)));
    assert.equal(matches.length, 1, 'missing/ambiguous parent; select exact pair IDs using --chain');
    chain.push(matches[0]);
    messages[index] = structuredClone(matches[0].pair.wireAssistant);
  }
  chain.push(selected); messages.push(structuredClone(terminal.wireAssistant)); validateTranscript(messages);
  if (explicit) assert.ok(explicit.length === chain.length && chain.every(({ pair }) => explicit.includes(pair.id)), 'unused/duplicate chain ID');
  const kinds = new Set(chain.map(({ pair }) => pair.kind));
  assert.equal(kinds.size, 1, 'mixed provenance');
  const kind = terminal.kind;
  assert.ok(['real', 'synthetic'].includes(kind));
  if (kind === 'real') assert.ok(chain.every(({ pair }) => pair.provenance === 'installed-pi-sdk-native-provider'), 'not native capture');
  const staging = privateDirectory(`${opts.out}-source`), originals = join(staging, 'selected-pairs.json');
  privateWrite(originals, json(chain.map(({ pair }) => pair)));
  privateWrite(join(staging, 'trace.json'), json(messages));
  const imported = importTrace({ input: join(staging, 'trace.json'), out: opts.out, kind, label: opts.label, bindings: opts.bindings });
  const manifest = { schema: 'cca-capture-assembly/v1', kind, terminal: terminal.id,
    selection: 'explicit-terminal/full-semantic-prefix/exact-tool-IDs/unique-parent',
    selected: chain.map(({ pair, raw }) => ({ id: pair.id, requestHash: pair.requestHash, prefixHash: pair.prefixHash, pairHash: sha256(raw), upstream: pair.upstream })),
    initialRequestHash: chain[0].pair.requestHash, accounting: 'actual SDK usage and observed provider usage retained in capture-pairs.json' };
  privateWrite(join(opts.out, 'capture-pairs.json'), json(chain.map(({ pair, raw, requestRaw }) => ({ pair, originalPair: raw.toString('utf8'), originalRequest: requestRaw.toString('utf8') }))));
  privateWrite(join(opts.out, 'source-prefix.json'), chain[0].requestRaw);
  privateWrite(join(opts.out, 'capture-manifest.json'), json(manifest));
  const fixturePath = join(opts.out, 'fixture.json'), fixture = readJson(fixturePath);
  fixture.source.capture = { manifest: 'capture-manifest.json', provenance: kind === 'real' ? 'native-sdk-capture-chain' : 'synthetic-injected-test-chain', initialRequestHash: manifest.initialRequestHash,
    accounting: 'capture-pairs.json; SDK cost is not billed charge; see observed usage event evidence' };
  writeFileSync(fixturePath, json(fixture), { mode: 0o600 });
  return { ...imported, terminal: terminal.id, pairs: chain.length };
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  process.umask(0o077);
  try { console.log(json(assemble(options(process.argv.slice(2), ['records', 'terminal', 'out', 'label', 'bindings', 'chain'])))); }
  catch (error) { fail(error); }
}
