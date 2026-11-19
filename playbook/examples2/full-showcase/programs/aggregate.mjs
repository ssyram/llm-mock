import { readFileSync } from 'node:fs';

const { results } = JSON.parse(readFileSync(0, 'utf8'));
if (results.length !== 2 || new Set(results.map(item => item.callId)).size !== 2 ||
    !results.some(item => item.verdict === 'default otherwise') ||
    !results.some(item => item.verdict.startsWith('judge:') && item.text.includes('sample=buggy'))) {
  throw new Error('the complete two-call batch did not pass its predictions');
}
process.stdout.write(JSON.stringify({ result: 'complete' }));
