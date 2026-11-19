#!/usr/bin/env node
import { readFileSync } from 'node:fs';
import { options, required, readJson } from '../cca-replay/cli-options.mjs';
import { replay } from '../cca-replay/replay.mjs';

try {
  const opts = options(process.argv.slice(2), ['fixture', 'bindings']);
  required(opts, ['fixture']);
  const input = JSON.parse(readFileSync(0, 'utf8'));
  process.stdout.write(JSON.stringify(replay(input, readJson(opts.fixture), readJson(opts.bindings, {}))) + '\n');
} catch {
  process.stdout.write(JSON.stringify({ error: { status: 409, code: 'trace_mismatch',
    message: 'No exact next assistant in this trace; inspect private corpus, bindings and request capture.' } }) + '\n');
}
