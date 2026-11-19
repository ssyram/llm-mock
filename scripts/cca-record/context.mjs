import assert from 'node:assert/strict';

function fields(value, allowed) {
  assert.ok(value && typeof value === 'object' && !Array.isArray(value), 'object required');
  assert.ok(Object.keys(value).every((key) => allowed.includes(key)), 'unsupported field');
}
function blocks(content, role) {
  if (typeof content === 'string') { assert.ok(role === 'system' || role === 'user'); return content; }
  assert.ok(Array.isArray(content), 'content array required');
  return content.map((original) => {
    const block = structuredClone(original);
    if (!block.type && role !== 'assistant') {
      if (typeof block.text === 'string') block.type = 'text';
      else if (typeof block.data === 'string' && typeof block.mimeType === 'string') block.type = 'image';
    }
    if (block.type === 'text') {
      fields(block, ['type', 'text', 'textSignature']); assert.equal(typeof block.text, 'string');
    } else if (block.type === 'image') {
      assert.ok(role === 'user' || role === 'toolResult', 'image role unsupported');
      fields(block, ['type', 'data', 'mimeType']); assert.equal(typeof block.data, 'string'); assert.equal(typeof block.mimeType, 'string');
    } else if (block.type === 'thinking') {
      assert.equal(role, 'assistant'); fields(block, ['type', 'thinking', 'thinkingSignature', 'redacted']);
      assert.equal(typeof block.thinking, 'string');
    } else if (block.type === 'toolCall') {
      assert.equal(role, 'assistant'); fields(block, ['type', 'id', 'name', 'arguments', 'thoughtSignature', 'namespace']);
      assert.ok(typeof block.id === 'string' && block.id && typeof block.name === 'string' && block.name);
      assert.ok(block.arguments && typeof block.arguments === 'object' && !Array.isArray(block.arguments));
    } else assert.fail('unsupported content block');
    assert.ok(role !== 'system' || block.type === 'text', 'system text only');
    return block;
  });
}
function system(message) {
  fields(message, ['role', 'content', 'timestamp', 'sections', 'toolsAdded', 'toolsRemoved']);
  if (message.sections !== undefined) {
    assert.ok(message.sections && typeof message.sections === 'object' && !Array.isArray(message.sections));
    for (const [name, value] of Object.entries(message.sections)) {
      assert.ok(!/^\d+$/.test(name), 'integer section names reorder');
      assert.ok(value === null || typeof value === 'string');
    }
  }
  for (const tool of message.toolsAdded ?? []) {
    fields(tool, ['name', 'description', 'parameters', 'constrainedSampling']);
    assert.ok(typeof tool.name === 'string' && tool.name && typeof tool.description === 'string');
    assert.ok(tool.parameters && typeof tool.parameters === 'object' && !Array.isArray(tool.parameters));
    assert.ok(tool.constrainedSampling === undefined || tool.constrainedSampling === false, 'grammar tools unsupported');
  }
  for (const ref of message.toolsRemoved ?? []) { fields(ref, ['name']); assert.equal(typeof ref.name, 'string'); }
}
export function sdkContext(input) {
  assert.ok(['openai-completions', 'pi-messages'].includes(input.api), 'unsupported capture API');
  fields(input.request, ['model', 'context', 'options']); fields(input.request.context, ['messages']);
  assert.ok(Array.isArray(input.request.context.messages), 'messages required');
  const messages = structuredClone(input.request.context.messages), calls = new Map(), pending = new Set();
  let users = 0;
  for (const message of messages) {
    assert.ok(Number.isSafeInteger(message.timestamp) && message.timestamp >= 0, 'timestamp required');
    if (message.role === 'system') system(message);
    else if (message.role === 'user') { fields(message, ['role', 'content', 'timestamp']); users++; }
    else if (message.role === 'assistant') {
      fields(message, ['role', 'content', 'timestamp', 'api', 'provider', 'model', 'usage', 'stopReason', 'responseModel', 'responseId',
        'providerThinkingLevel', 'thinkingLevel', 'diagnostics', 'errorMessage', 'rawStopReason', 'endTurn', 'durationMs']);
      assert.ok(['stop', 'toolUse'].includes(message.stopReason), 'non-final assistant history unsupported');
    } else if (message.role === 'toolResult') {
      fields(message, ['role', 'content', 'timestamp', 'toolCallId', 'toolName', 'isError', 'details', 'usage', 'nestedCalls', 'durationMs']);
      const call = calls.get(message.toolCallId);
      assert.ok(call && pending.has(message.toolCallId), 'unmatched or repeated result');
      if (!message.toolName && input.api === 'openai-completions') message.toolName = call;
      assert.equal(message.toolName, call, 'tool name mismatch'); assert.equal(typeof message.isError, 'boolean');
      assert.ok(input.api !== 'openai-completions' || !message.isError, 'Completions cannot preserve tool errors');
      pending.delete(message.toolCallId);
    } else assert.fail('unsupported role');
    message.content = blocks(message.content, message.role);
    if (message.role === 'assistant') {
      if (input.api === 'openai-completions' && message.stopReason === 'stop' && message.content.some((block) => block.type === 'toolCall')) message.stopReason = 'toolUse';
      assert.equal(pending.size, 0, 'assistant before results');
      for (const block of message.content) if (block.type === 'toolCall') {
        assert.ok(!calls.has(block.id), 'duplicate tool ID'); calls.set(block.id, block.name); pending.add(block.id);
      }
      assert.equal(message.stopReason === 'toolUse', pending.size > 0, 'toolUse mismatch');
    } else if (message.role === 'user') assert.equal(pending.size, 0, 'user before results');
  }
  assert.ok(users > 0 && messages.at(-1)?.role !== 'assistant', 'request must end in observed input');
  assert.equal(pending.size, 0, 'missing tool results');
  return { messages };
}
export function sdkOptions(input, config) {
  const value = input.request.options ?? {};
  fields(value, ['maxTokens', 'temperature', 'sessionId', 'toolChoice', 'reasoning', 'cacheRetention']);
  const result = { maxRetries: 0, timeoutMs: config.timeoutMs, signal: AbortSignal.timeout(config.timeoutMs), transport: 'sse' };
  if (value.maxTokens !== undefined) { assert.ok(Number.isSafeInteger(value.maxTokens) && value.maxTokens > 0); result.maxTokens = value.maxTokens; }
  if (value.temperature !== undefined) { assert.ok(Number.isFinite(value.temperature)); result.temperature = value.temperature; }
  if (value.sessionId !== undefined) { assert.equal(typeof value.sessionId, 'string'); result.sessionId = value.sessionId; }
  if (value.toolChoice !== undefined) { assert.ok(['auto', 'none', 'required'].includes(value.toolChoice), 'forced tool choice unsupported'); result.toolChoice = value.toolChoice; }
  const reasoning = value.reasoning ?? config.reasoning;
  if (reasoning !== undefined) { assert.ok(['off', 'minimal', 'low', 'medium', 'high', 'xhigh', 'ultrahigh'].includes(reasoning)); result.reasoning = reasoning; }
  if (value.cacheRetention !== undefined) { assert.ok(['none', 'short', 'long'].includes(value.cacheRetention)); result.cacheRetention = value.cacheRetention; }
  return result;
}
