import { readFileSync } from 'node:fs';

const { message } = JSON.parse(readFileSync(0, 'utf8'));
const text = (message.content ?? []).map(block => block.text ?? '').join('\n');
process.stdout.write(message.isError !== true && text.includes('sample=buggy') ? 'pass' : 'fail');
