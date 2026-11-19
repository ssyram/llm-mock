import { readFileSync } from 'node:fs';

const { message } = JSON.parse(readFileSync(0, 'utf8'));
const text = typeof message.content === 'string' ? message.content : (message.content ?? []).map(block => block.text ?? '').join(' ');
const negative = /(?:不|别|勿|无须|无需|取消|停止)[^，。,.!?\n]{0,16}修复|\b(?:do not|don't|never)\b[^,.!?\n]{0,20}\b(?:fix|repair)\b/i.test(text);
process.stdout.write(!negative && /修复|\b(?:fix|repair)\b/i.test(text) ? 'pass' : 'fail');
