import assert from 'node:assert/strict';

export const zeroUsage = () => ({ input: 0, output: 0, cacheRead: 0, cacheWrite: 0, totalTokens: 0,
  cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0, total: 0 } });

export function assistant(message, api = 'pi-messages', model = 'trace-model') {
  return { api, provider: 'trace-replay', model, usage: zeroUsage(), timestamp: 0, ...message, role: 'assistant' };
}

export function validateTranscript(messages) {
  assert.ok(Array.isArray(messages) && messages.length > 1, 'complete transcript required');
  const pending = new Map(), ids = new Set();
  let users = 0, calls = 0, results = 0;
  for (const message of messages) {
    assert.ok(['system', 'user', 'assistant', 'toolResult'].includes(message?.role), 'unknown message role');
    assert.ok(typeof message.content === 'string' || Array.isArray(message.content), 'invalid content');
    assert.ok(Number.isInteger(message.timestamp) && message.timestamp >= 0, 'message timestamp required');
    if (message.role !== 'toolResult') assert.equal(pending.size, 0, 'missing tool result before next message');
    if (message.role === 'user') users++;
    if (message.role === 'assistant') {
      assert.ok(users > 0 && Array.isArray(message.content), 'assistant requires user and block content');
      assert.ok(['stop', 'toolUse'].includes(message.stopReason), 'non-finalized assistant');
      const tools = message.content.filter((block) => block.type === 'toolCall');
      assert.equal(message.stopReason === 'toolUse', tools.length > 0, 'stopReason/toolCall mismatch');
      for (const block of tools) {
        assert.ok(typeof block.id === 'string' && block.id && !ids.has(block.id), 'missing/duplicate tool call ID');
        assert.ok(typeof block.name === 'string' && block.name && block.arguments && typeof block.arguments === 'object' && !Array.isArray(block.arguments), 'invalid tool call');
        ids.add(block.id); pending.set(block.id, block.name); calls++;
      }
    }
    if (message.role === 'toolResult') {
      assert.ok(pending.has(message.toolCallId), 'orphan/duplicate tool result');
      assert.equal(pending.get(message.toolCallId), message.toolName, 'orphan/mismatched tool result');
      assert.equal(typeof message.isError, 'boolean', 'tool result needs isError');
      assert.ok(Array.isArray(message.content), 'tool result needs block content');
      pending.delete(message.toolCallId); results++;
    }
    const blocks = semanticContent(message.content, message.role);
    const allowed = message.role === 'assistant' ? ['text', 'thinking', 'toolCall'] : message.role === 'system' ? ['text'] : ['text', 'image'];
    assert.ok(blocks.every((block) => allowed.includes(block.type)), 'content block invalid for role');
  }
  assert.equal(pending.size, 0, 'unfinished tool calls');
  assert.ok(users > 0 && messages.at(-1).role === 'assistant' && messages.at(-1).stopReason === 'stop', 'terminal assistant required');
  return { messages: messages.length, users, calls, results, assistants: messages.filter((m) => m.role === 'assistant').length };
}

function semanticContent(content, role) {
  if (typeof content === 'string') return [{ type: 'text', text: content }];
  assert.ok(Array.isArray(content), 'invalid content');
  return content.map((block) => {
    const type = block.type ?? (role !== 'assistant' && typeof block.text === 'string' ? 'text' : role !== 'assistant' && block.mimeType ? 'image' : undefined);
    if (type === 'text') { assert.equal(typeof block.text, 'string', 'invalid text'); return { type, text: block.text }; }
    if (type === 'thinking') { assert.equal(typeof block.thinking, 'string', 'invalid thinking'); return { type, thinking: block.thinking }; }
    if (type === 'image') { assert.ok(typeof block.data === 'string' && typeof block.mimeType === 'string', 'invalid image'); return { type, data: block.data, mimeType: block.mimeType }; }
    if (type === 'toolCall') return { type, id: block.id, name: block.name, arguments: block.arguments };
    throw new Error('unsupported content block');
  });
}

export function semanticTranscript(messages, api) {
  const calls = new Map();
  return messages.map((message) => {
    const result = { role: message.role, content: semanticContent(message.content, message.role) };
    for (const block of result.content) if (block.type === 'toolCall') calls.set(block.id, block.name);
    if (message.role === 'system') {
      if (message.sections) result.sections = Object.entries(message.sections);
      if (message.toolsAdded?.length) result.toolsAdded = message.toolsAdded;
      if (message.toolsRemoved?.length) result.toolsRemoved = message.toolsRemoved;
    }
    if (message.role === 'toolResult') {
      result.toolCallId = message.toolCallId;
      result.toolName = message.toolName || (api === 'openai-completions' ? calls.get(message.toolCallId) : undefined);
      result.isError = message.isError;
    }
    return result;
  });
}
