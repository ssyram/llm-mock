import { mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { assistant } from '../transcript.mjs';
import { importTrace } from '../import-trace.mjs';

export function syntheticTrace(error = false) {
  const messages = [
    { role: 'system', content: 'Synthetic replay infrastructure; not CCA evidence.', timestamp: 0,
      toolsAdded: [{ name: 'bash', description: 'Run an approved command', parameters: { type: 'object', properties: { command: { type: 'string' } }, required: ['command'] } }] },
    { role: 'user', content: 'Run synthetic task at /recorded/work.', timestamp: 0 },
    assistant({ content: [{ type: 'toolCall', id: 'synthetic_call_1', name: 'bash', arguments: {
      command: "printf '%s\\n' 'synthetic-observed' > '/recorded/work/proof.txt'\ncat '/recorded/work/proof.txt'" } }], stopReason: 'toolUse' }),
    { role: 'toolResult', toolCallId: 'synthetic_call_1', toolName: 'bash', content: [{ type: 'text', text: 'synthetic-observed\n' }], isError: false, timestamp: 0 },
  ];
  if (error) messages.push(
    assistant({ content: [{ type: 'toolCall', id: 'synthetic_call_2', name: 'bash', arguments: { command: "printf 'synthetic-error' >&2\nexit 7" } }], stopReason: 'toolUse' }),
    { role: 'toolResult', toolCallId: 'synthetic_call_2', toolName: 'bash', content: [{ type: 'text', text: 'synthetic-error' }], isError: true, timestamp: 0 },
  );
  messages.push(assistant({ content: [{ type: 'text', text: 'Observed synthetic result, not a CCA run.' }], stopReason: 'stop' }));
  return messages;
}

export function prepareSynthetic(dir, error = false) {
  const cwd = join(dir, 'work'); mkdirSync(cwd, { mode: 0o700 });
  const source = join(dir, 'source.json'), bindings = join(dir, 'bindings.json'), out = join(dir, 'import');
  writeFileSync(source, JSON.stringify(syntheticTrace(error)), { mode: 0o600 });
  writeFileSync(bindings, JSON.stringify({ WORKDIR: { recorded: '/recorded/work', runtime: cwd, match: 'substring' } }), { mode: 0o600 });
  importTrace({ input: source, out, kind: 'synthetic', label: 'synthetic-protocol-test', bindings });
  return { cwd, fixture: join(out, 'fixture.json'), bindings: join(out, 'runtime-bindings.json') };
}
