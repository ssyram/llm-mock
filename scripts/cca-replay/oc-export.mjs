import assert from 'node:assert/strict';
import { assistant } from './transcript.mjs';

export function fromOcExport(document, prefix) {
  assert.ok(document.info && Array.isArray(document.messages), 'invalid OC export');
  assert.ok(Array.isArray(prefix) && prefix.length && prefix.every((m) => m.role === 'system'), 'OC needs actual system/tools prefix');
  const finalAssistant = document.messages.filter((entry) => entry.info?.role === 'assistant').at(-1);
  assert.equal(finalAssistant?.info.finish, 'stop', 'OC export needs an observed terminal stop');
  const messages = structuredClone(prefix);
  const structural = new Set(['step-start', 'step-finish']);
  for (const entry of document.messages) {
    assert.ok(entry.info && Array.isArray(entry.parts), 'invalid OC message entry');
    const { info, parts } = entry;
    assert.ok(!info.error && ['user', 'assistant'].includes(info.role), 'unsupported OC message');
    if (info.role === 'assistant') assert.ok(['stop', 'tool-calls'].includes(info.finish), 'unfinished/unsupported OC finish reason');
    let blocks = [], tools = [];
    const timestamp = info.time?.created ?? 0;
    const flush = () => {
      if (!blocks.length) return;
      if (info.role === 'user') messages.push({ role: 'user', content: blocks, timestamp });
      else messages.push(assistant({ content: blocks, stopReason: tools.length ? 'toolUse' : 'stop', timestamp,
        provider: info.providerID ?? 'oc-export', model: info.modelID ?? 'unknown' }));
      for (const part of tools) {
        assert.ok(typeof (part.state.status === 'error' ? part.state.error : part.state.output) === 'string', 'OC result must be observed text');
        messages.push({ role: 'toolResult', toolCallId: part.callID, toolName: part.tool,
          content: [{ type: 'text', text: part.state.status === 'error' ? part.state.error : part.state.output }],
          isError: part.state.status === 'error', timestamp: part.state.time?.end ?? timestamp });
      }
      blocks = []; tools = [];
    };
    for (const part of parts) {
      if (structural.has(part.type)) continue;
      assert.ok(!part.synthetic && !part.ignored, 'synthetic/ignored OC part is not a model transcript');
      if (part.type === 'tool') {
        assert.equal(info.role, 'assistant', 'user tool part');
        assert.ok(['completed', 'error'].includes(part.state?.status), 'OC tool is unfinished');
        assert.ok(!part.state.attachments?.length, 'OC attachments require an explicit adapter');
        blocks.push({ type: 'toolCall', id: part.callID, name: part.tool, arguments: part.state.input });
        tools.push(part);
      } else {
        if (tools.length) flush();
        assert.ok(typeof part.text === 'string', 'unsupported OC part');
        if (part.type === 'text') blocks.push({ type: 'text', text: part.text });
        else if (part.type === 'reasoning' && info.role === 'assistant') blocks.push({ type: 'thinking', thinking: part.text });
        else throw new Error('unsupported OC part type');
      }
    }
    flush();
  }
  return messages;
}
