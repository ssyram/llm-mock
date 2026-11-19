import { readFileSync } from 'node:fs';

const { reader } = JSON.parse(readFileSync(0, 'utf8'));
if (reader?.segment !== 'segment-read-1' || reader.lines !== 5) throw new Error('segment reader was not preserved');
process.stdout.write(JSON.stringify({ result: 'reader-ok' }));
