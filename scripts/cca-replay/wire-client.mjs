import assert from 'node:assert/strict';
import { assistant } from './transcript.mjs';

function completionRequest(messages) {
  const tools = [], wire = messages.map((message) => {
    if (message.role === 'system') {
      assert.ok(!message.sections && !message.toolsRemoved?.length, 'Completions cannot preserve this system context');
      for (const tool of message.toolsAdded ?? []) {
        assert.ok(!tool.constrainedSampling, 'unsupported constrained tool schema');
        tools.push({ type: 'function', function: tool });
      }
      return { role: 'system', content: message.content };
    }
    if (message.role === 'toolResult') {
      assert.ok(!message.isError && message.content.every((b) => b.type === 'text'), 'Completions result projection unsupported');
      return { role: 'tool', tool_call_id: message.toolCallId, name: message.toolName,
        content: message.content.map((b) => b.text).join('\n\n') };
    }
    if (message.role !== 'assistant') return { role: message.role, content: message.content };
    const blocks = message.content;
    const unknown = blocks.filter((b) => !['text', 'thinking', 'toolCall'].includes(b.type));
    assert.equal(unknown.length, 0, 'unsupported assistant content');
    return { role: 'assistant', content: blocks.filter((b) => b.type === 'text').map((b) => b.text).join('\n\n') || null,
      ...(blocks.some((b) => b.type === 'thinking') ? { reasoning_content: blocks.filter((b) => b.type === 'thinking').map((b) => b.thinking).join('') } : {}),
      tool_calls: blocks.filter((b) => b.type === 'toolCall').map((b) => ({ id: b.id, type: 'function',
        function: { name: b.name, arguments: JSON.stringify(b.arguments) } })) };
  });
  return { model: 'trace-model', stream: true, messages: wire, ...(tools.length ? { tools } : {}) };
}

export async function requestReplay(url, api, messages, options = {}) {
  assert.ok(['openai-completions', 'pi-messages'].includes(api), 'unsupported driver API');
  const parsedUrl = new URL(url);
  assert.ok(parsedUrl.protocol === 'http:' && parsedUrl.hostname === '127.0.0.1' && !parsedUrl.username && !parsedUrl.password, 'driver requires loopback URL');
  const body = api === 'pi-messages' ? { model: 'trace-model', context: { messages }, options: {} } : completionRequest(messages);
  const path = api === 'pi-messages' ? 'messages' : 'v1/chat/completions';
  const response = await fetch(`${url.replace(/\/$/, '')}/${path}`, { method: 'POST',
    headers: { 'content-type': 'application/json', authorization: 'Bearer local-replay-only' },
    body: JSON.stringify(body), signal: AbortSignal.timeout(options.timeoutMs ?? 30000), redirect: 'error' });
  if (response.status !== 200) return { status: response.status, error: await response.json() };
  const text = await response.text();
  const events = text.split(/\r?\n/).filter((line) => line.startsWith('data: ')).map((line) => line.slice(6));
  const blocks = [], calls = new Map(); let reason, terminal = false;
  for (const raw of events) {
    if (raw === '[DONE]') { terminal = true; continue; }
    const event = JSON.parse(raw);
    if (api === 'pi-messages') {
      if (event.type === 'text_end') blocks[event.contentIndex] = { type: 'text', text: event.content };
      if (event.type === 'thinking_end') blocks[event.contentIndex] = { type: 'thinking', thinking: event.content };
      if (event.type === 'toolcall_end') blocks[event.contentIndex] = event.toolCall;
      if (event.type === 'done') { reason = event.reason; terminal = true; }
      assert.notEqual(event.type, 'error', 'provider stream reported error');
    } else {
      for (const choice of event.choices ?? []) {
        const delta = choice.delta ?? {};
        if (delta.content) {
          if (blocks.at(-1)?.type === 'text') blocks.at(-1).text += delta.content;
          else blocks.push({ type: 'text', text: delta.content });
        }
        for (const key of ['reasoning_content', 'reasoning', 'reasoning_text']) if (delta[key]) {
          if (blocks.at(-1)?.type === 'thinking') blocks.at(-1).thinking += delta[key];
          else blocks.push({ type: 'thinking', thinking: delta[key] });
        }
        for (const part of delta.tool_calls ?? []) {
          if (!calls.has(part.index)) { const call = { type: 'toolCall', id: '', name: '', raw: '' }; calls.set(part.index, call); blocks.push(call); }
          const call = calls.get(part.index); call.id += part.id ?? ''; call.name += part.function?.name ?? ''; call.raw += part.function?.arguments ?? '';
        }
        if (choice.finish_reason) reason = choice.finish_reason === 'tool_calls' ? 'toolUse' : choice.finish_reason;
      }
    }
  }
  for (const call of calls.values()) { call.arguments = JSON.parse(call.raw); delete call.raw; }
  assert.ok(terminal && ['toolUse', 'stop'].includes(reason), 'incomplete assistant stream');
  assert.ok(blocks.every(Boolean), 'incomplete content stream');
  return { status: 200, message: assistant({ content: blocks, stopReason: reason }) };
}
