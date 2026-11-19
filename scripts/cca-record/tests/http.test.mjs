import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, mkdirSync, readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { privateWrite, repoRoot, json } from '../../cca-replay/private-files.mjs';
import { startMountedScript } from '../../cca-replay/serve.mjs';
import { requestReplay } from '../../cca-replay/wire-client.mjs';
import { executeBash } from '../../cca-replay/bash-execution.mjs';
import { readPairs, assemble } from '../assemble.mjs';

for (const api of ['openai-completions', 'pi-messages']) test(`${api}: HTTP record contract + real host tool, synthetic model explicitly labeled`, { timeout: 60000 }, async () => {
  const root = mkdtempSync(join(repoRoot, '.tmp-cca-record-http-')), records = join(root, 'records'); mkdirSync(records, { mode: 0o700 });
  const command = api === 'pi-messages' ? "printf 'synthetic-error' >&2; exit 7" : "printf 'synthetic-success'";
  const script = join(root, 'synthetic-caller.mjs');
  privateWrite(script, `import{readFileSync}from'node:fs';
import{recordForward}from${JSON.stringify(pathToFileURL(join(repoRoot, 'scripts/cca-record/record.mjs')).href)};
import{assistant}from${JSON.stringify(pathToFileURL(join(repoRoot, 'scripts/cca-replay/transcript.mjs')).href)};
const input=JSON.parse(readFileSync(0));
const result=await recordForward(input,${JSON.stringify({ records, timeoutMs: 5000, testOnly: true })},async()=>({identity:{provider:'synthetic-test'},complete:async(context)=>({assistant:assistant({content:context.messages.some(m=>m.role==='toolResult')?[{type:'text',text:'synthetic-terminal'}]:[{type:'toolCall',id:'synthetic-exact-ID',name:'bash',arguments:{command:${JSON.stringify(command)}}}],stopReason:context.messages.some(m=>m.role==='toolResult')?'stop':'toolUse'}),usageEvents:[]})}));
process.stdout.write(JSON.stringify(result));\n`);
  const server = await startMountedScript({ name: 'record-test', command: `${JSON.stringify(process.execPath)} ${JSON.stringify(script)}`, capture: false });
  try {
    const messages = [{ role: 'system', content: 'synthetic guard', timestamp: 0, toolsAdded: [{ name: 'bash', description: 'synthetic tool',
      parameters: { type: 'object', properties: { command: { type: 'string' } }, required: ['command'] } }] },
    { role: 'user', content: 'synthetic task', timestamp: 0 }];
    const first = await requestReplay(server.baseUrl, api, messages); assert.equal(first.status, 200);
    const observed = await executeBash(first.message.content[0], { cwd: root, 'bash-tool': 'bash', 'allow-exec': true });
    assert.equal(observed.execution.exitCode, api === 'pi-messages' ? 7 : 0);
    messages.push(first.message, observed.result);
    const final = await requestReplay(server.baseUrl, api, messages); assert.equal(final.status, 200); assert.equal(final.message.stopReason, 'stop');
    const pairs = readPairs(records); assert.equal(pairs.length, 2); assert.ok(pairs.every(({ pair }) => pair.kind === 'synthetic'));
    const terminal = pairs.find(({ pair }) => pair.wireAssistant.stopReason === 'stop').pair;
    const normalizedResult = terminal.request.request.context.messages.at(-1);
    assert.equal(normalizedResult.isError, api === 'pi-messages'); assert.equal(normalizedResult.toolCallId, 'synthetic-exact-ID');
    assert.ok(terminal.request.request.context.messages[0].toolsAdded.length === 1);
    assert.equal(assemble({ records, terminal: terminal.id, out: join(root, 'fixture'), label: 'synthetic-http-contract' }).pairs, 2);
    if (api === 'pi-messages') {
      const invalid = await requestReplay(server.baseUrl, api, [{ role: 'user', content: [{ type: 'text', text: 'no timestamp normalizes in wire' }], timestamp: 0 },
        { ...first.message, stopReason: 'toolUse' }]);
      assert.equal(invalid.status, 422);
      const failureDirs = readdirSync(records).filter((id) => !pairs.some(({ pair }) => pair.id === id));
      assert.equal(failureDirs.length, 1);
      assert.equal(JSON.parse(readFileSync(join(records, failureDirs[0], 'failure.json'))).stage, 'conversion');
    }
    privateWrite(join(root, 'http-evidence.json'), json({ api, model: 'synthetic-only', actualHostExit: observed.execution.exitCode, records }));
  } finally { await server.stop(); }
});
