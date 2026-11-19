import { readFileSync } from 'node:fs';

const { with: args } = JSON.parse(readFileSync(0, 'utf8'));
if (args.local !== 'fresh') throw new Error('imported frame is not fresh');
process.stdout.write(JSON.stringify({ result: 'fresh', values: { mark: `seen-${args.index}` } }));
