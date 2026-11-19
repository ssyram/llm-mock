import { readFileSync } from 'node:fs';
import { options, required } from '../cca-replay/cli-options.mjs';
import { recordForward, safeError } from '../cca-record/record.mjs';
import { createUpstream } from '../cca-record/pi-upstream.mjs';

process.umask(0o077);
for (const name of ['log', 'info', 'warn', 'error', 'debug']) console[name] = () => {};
let response;
try {
  const opts = options(process.argv.slice(2), ['config']); required(opts, ['config']);
  const config = JSON.parse(readFileSync(opts.config, 'utf8'));
  if (config.authorizedRealCapture !== true || config.testOnly !== undefined) throw new Error('capture not authorized');
  const input = JSON.parse(readFileSync(0, 'utf8'));
  response = await recordForward(input, config, createUpstream);
} catch { response = safeError('configuration_failed', 500); }
process.stdout.write(JSON.stringify(response));
