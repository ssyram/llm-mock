"""All public SUT commands with actual SQL, acceptance and publication assertions."""
import json
from copy import deepcopy
from real_anchors import initialize, rejected_update
from private_store import digest


def accepted(f, result):
    f.check('all submitted reports actually accepted', bool(result['reports']) and all(row['status'] == 'accepted' for row in result['reports']))


def run(f):
    init = initialize(f)
    rejected_update(f, init)
    ids = [node['id'] for node in init['nodes'] if node['kind'] == 'function']
    f.cli('get-next', '--phase', 'analysis')
    first = f.cli('reserve', '--phase', 'analysis', '--para', 1, operation='cancel-reserve')
    f.check('reserve count is exact', type(first['workers']) is int and first['workers'] == len(first['batches']) == 1)
    recovery = f.cli('recover', '--task-id', first['batches'][0]['task_id'])
    f.check('planned cancellation quiet before freeing capacity', recovery['status'] == 'recovered' and not recovery['occupied'] and not f.queue)
    accepted_tasks = []
    for index in range(len(ids)):
        result = f.cli('reserve', '--phase', 'analysis', '--para', 1, operation=f'reserve-{index}')
        f.check('one real runnable batch per dependency layer', result['workers'] == len(result['batches']) == 1)
        launch = result['batches'][0]
        common = ['--task-id', launch['task_id'], '--launch-op', launch['launch_op'], '--evidence', 'Derived isolated host transition.']
        attempted = f.cli('record-launch', *common, '--status', 'attempted', operation=f'attempt-{index}')
        f.check('first attempted transition authorizes launch', attempted['launch_allowed'] and not attempted['replayed'])
        replay = f.cli('record-launch', *common, '--status', 'attempted', operation=f'attempt-{index}')
        f.check('operation replay cannot authorize second launch', replay['replayed'] and not replay['launch_allowed'])
        actor = f'derived-child-{index}'
        task = f.consume(actor)
        f.cli('record-launch', *common, '--status', 'started', '--host-ref', actor, '--actor-id', actor, '--claimed-task-id', task)
        f.cli('get-task-status', '--task-id', task)
        path = f.draft(task)
        before = f.state()
        f.cli('finish', '--task-id', task, '--input', path, agent='unbound-child', expected=2)
        f.check('unbound worker cannot commit another actor task', f.state() == before)
        accepted(f, f.cli('finish', '--task-id', task, '--input', path, agent=actor))
        f.cli('record-launch', *common, '--status', 'stopped')
        status = f.cli('get-task-status', '--task-id', task)
        f.check('accepted archives and actual publications are intact', all(v['archive'] == 'intact' and v['publication'] == 'published' for v in status['current_acceptance'].values()))
        accepted_tasks.append(task)
    f.cli('complete', '--phase', 'analysis', '--deliverable', 'functions')
    missing = f.cli('complete', '--phase', 'analysis', '--deliverable', 'final', expected=1)
    f.check('final deliverable absent is incomplete', not missing['complete'])
    final = f.cli('claim', '--phase', 'analysis', '--deliverable', 'final')
    accepted(f, f.cli('finish', '--task-id', final['task_id'], '--input', f.draft(final['task_id'])))
    f.cli('complete', '--phase', 'analysis', '--deliverable', 'final')
    f.update({'entries': []}, operation='noop')
    replay = f.update({'entries': []}, operation='noop')
    f.check('same update operation is actually replayed', replay['replayed'])
    exported = f.cli('export', '--phase', 'analysis', '--out', f.workspace / '_cca_analysis/export')
    f.check('export is read-only without separate SCC file', exported['read_only_export'] and 'scc_groups.json' not in exported['files'])
    analysis = deepcopy(f.state()['accepted']['analysis'])
    for _ in ids:
        plans = f.cli('get-next', '--phase', 'eqclass')['plans']
        target = next(plan['targets'][0] for plan in plans if plan['kind'] == 'function')
        eq = f.cli('claim', '--phase', 'eqclass', '--targets', json.dumps([target]))
        path = f.draft(eq['task_id'], 'eqclass')
        report = json.loads(path.read_text())['reports'][0]
        draft = path.parent / report['draft']
        text = draft.read_text().replace('No overflow.', '[SELF] n must not overflow.').replace('Returns a value.', 'Forbidden rewrite of Analysis summary.')
        draft.write_text(text)
        accepted(f, f.cli('finish', '--task-id', eq['task_id'], '--input', path))
        state = f.state()
        merged = state['accepted']['eqclass'][target]
        f.check('EqClass cannot rewrite accepted Analysis content/version', state['accepted']['analysis'] == analysis)
        f.check('EqClass merge changes Pre/behavior only', 'Returns a value.' in merged['content'] and 'Forbidden rewrite' not in merged['content'] and '[SELF]' in merged['content'])
        public = f.workspace / merged['publish_path']
        f.check('EqClass merged publication bytes match accepted hash', digest(public.read_bytes()) == merged['sha256'])
    final = f.cli('claim', '--phase', 'eqclass', '--deliverable', 'final')
    accepted(f, f.cli('finish', '--task-id', final['task_id'], '--input', f.draft(final['task_id'], 'eqclass')))
    complete = f.cli('complete', '--phase', 'eqclass', '--deliverable', 'final')
    f.check('actual EqClass final complete', complete['complete'])
    f.cli('export', '--phase', 'eqclass', '--out', f.workspace / '_cca_analysis/export')
    state = f.state()
    for phase, records in state['accepted'].items():
        for key, record in records.items():
            archive = f.workspace / record['path']
            f.check('accepted SQL archive hash exact: ' + phase + '/' + key, digest(archive.read_bytes()) == record['sha256'])
    f.check('both functions accepted in both phases', set(state['accepted']['analysis']) == set(ids) == set(state['accepted']['eqclass']))
    return {'accepted_analysis': len(state['accepted']['analysis']), 'accepted_eqclass': len(state['accepted']['eqclass']),
            'accepted_task_count': len(accepted_tasks), 'full_real_success_trace': False}
