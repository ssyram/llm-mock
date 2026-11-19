"""Adversarial public argument/identity/idempotency cases using real parsing."""
import json
from real_anchors import initialize


def run(f):
    initialize(f)
    for arguments in [('--phase', 'analysis', '--para', 0), ('--phase', 'analysis', '--para', 3),
                      ('--phase', 'not-a-phase')]:
        before = f.state()
        f.cli('reserve', *arguments, expected=2)
        f.check('bad reserve arguments leave SQL unchanged', f.state() == before)
    before = f.state()
    f.cli('reserve', '--phase', 'analysis', agent='unbound-worker', expected=2)
    f.check('non-Main cannot reserve or mutate SQL', f.state() == before)
    f.cli('claim', '--phase', 'analysis', '--targets', json.dumps(['unknown-target']), expected=2)
    f.cli('claim', '--phase', 'analysis', '--targets', json.dumps(['x', 'x']), expected=2)
    f.cli('get-task-status', '--task-id', 'unknown-task', expected=2)
    f.cli('not-a-public-command', expected=2)
    f.check('unknown command rejected by actual argparse', 'invalid choice' in f.records[-1]['stderr'])
    once = f.update({'entries': []}, operation='guard-op')
    before = f.state()
    replay = f.update({'entries': []}, operation='guard-op')
    f.check('same operation replay keeps SQL and counts', replay['replayed'] and f.state() == before and replay['nodes'] == once['nodes'])
    conflict = f.update({'entries': [], 'reason': 'Different input must not reuse an operation.'}, operation='guard-op', expected=2)
    f.check('operation conflict is explicit and has no SQL effect', 'different request digest' in conflict['error'] and f.state() == before)
    repeated = f.init(operation='anchor-init')
    f.check('identical init replay is not a second initialization', repeated['replayed'] and f.state() == before)
    return {'negative_argument_cases': 8, 'operation_replay_and_conflict': True}
