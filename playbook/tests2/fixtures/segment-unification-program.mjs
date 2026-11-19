import { readFileSync } from 'node:fs';

const input = JSON.parse(readFileSync(0, 'utf8'));
const args = input.with;
const expectedRole = args.mode.startsWith('aggregate-') ? 'aggregator' : 'segment';
if (input.role !== expectedRole) throw new Error(`unexpected role ${input.role}`);
if (expectedRole === 'aggregator' && input.results?.length !== 2) throw new Error('incomplete aggregation batch');
if ('pc' in input || 'stack' in input || 'continuation' in input || 'frames' in input) throw new Error('execution state leaked');
const assertReader = (expected) => {
  if (JSON.stringify(input.reader) !== JSON.stringify(expected)) throw new Error(`unexpected reader ${JSON.stringify(input.reader)}`);
};
let output;
switch (args.mode) {
  case 'seed':
    assertReader(null);
    output = { result: 'seed', reader: { offset: 4 } };
    break;
  case 'result':
    assertReader({ offset: 4 });
    output = { result: 'choose' };
    break;
  case 'values':
    assertReader({ offset: 4 });
    output = { values: { next: 42 } };
    break;
  case 'reader':
    assertReader({ offset: 4 });
    if (args.saved !== 42) throw new Error('values-only save failed');
    output = { reader: { offset: 9, pc: { frame: 999, block: 999 }, stack: ['not-an-execution-stack'] } };
    break;
  case 'check':
    assertReader({ offset: 9, pc: { frame: 999, block: 999 }, stack: ['not-an-execution-stack'] });
    output = { result: 'ok' };
    break;
  case 'interactive': {
    const receipt = input.context.messages.find((message) => message.role === 'toolResult' && message.toolCallId === 'external-1');
    if (!receipt) {
      assertReader(null);
      output = { reader: { phase: 'waiting' }, values: { next: 42 }, assistant: { content: [
        { type: 'toolCall', id: 'external-1', name: 'bash', arguments: { command: 'printf external' } }
      ], stopReason: 'toolUse' } };
    } else {
      assertReader({ phase: 'waiting' });
      if (args.saved !== 42) throw new Error('assistant save was not preserved');
      if (!receipt.content?.some((item) => item.text === 'actual external receipt')) throw new Error('missing tool receipt');
      output = { result: 'finished', reader: null, values: { next: 43 } };
    }
    break;
  }
  case 'after-interactive':
    assertReader(null);
    if (args.saved !== 43) throw new Error('completion save was not preserved');
    output = { result: 'ok' };
    break;
  case 'aggregate-values': output = { values: { next: 11 }, reader: { offset: 11 } }; break;
  case 'aggregate-reader': output = { reader: { offset: 12 } }; break;
  case 'aggregate-missing-cases': output = { result: 'unexpected' }; break;
  case 'check-aggregate':
    assertReader({ offset: args.offset });
    output = { result: 'ok' };
    break;
  case 'empty': output = {}; break;
  case 'missing-value': output = { values: { other: 1 } }; break;
  case 'assistant-missing-value': output = { values: { other: 1 }, assistant: { content: [
    { type: 'toolCall', id: 'external-1', name: 'bash', arguments: { command: 'printf forbidden' } }
  ], stopReason: 'toolUse' } }; break;
  case 'missing-cases': output = { result: 'unexpected' }; break;
  case 'stack': output = { result: 'ok', stack: [] }; break;
  case 'pc': output = { reader: null, pc: { frame: 0, block: 999 } }; break;
  case 'continuation': output = { continuation: {} }; break;
  case 'fault': throw new Error('program failure');
  default: throw new Error(`unknown test mode ${args.mode}`);
}
process.stdout.write(JSON.stringify(output));
