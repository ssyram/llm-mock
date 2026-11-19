import { readFileSync } from 'node:fs';

const input = JSON.parse(readFileSync(0, 'utf8'));
const id = 'segment-read-1';
const result = input.context.messages.find(message => message.role === 'toolResult' && message.toolCallId === id);
if (!result) {
  process.stdout.write(JSON.stringify({ assistant: { content: [
    { type: 'text', text: 'Segment 正在调用宿主读取基线、样本和三轮 trace。' },
    { type: 'toolCall', id, name: input.with.shell, arguments: { command: 'cat baseline.txt sample.txt trace.txt' } }
  ], stopReason: 'toolUse' } }));
} else {
  const text = (result.content ?? []).map(block => block.text ?? '').join('\n');
  const expected = ['baseline=PASS', 'sample=buggy', 'round=0|frame=seen-0|payload=case-0', 'round=1|frame=seen-1|payload=case-1', 'round=2|frame=seen-2|payload=case-2'];
  if (result.isError === true || !expected.every(item => text.includes(item))) throw new Error('segment did not read the expected files');
  process.stdout.write(JSON.stringify({ result: 'read-ok', reader: { segment: id, lines: expected.length }, values: { summary: '基线、缺陷样本和三轮独立帧均已读到' } }));
}
