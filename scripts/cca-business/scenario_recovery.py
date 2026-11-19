"""Unknown and non-quiet external executions cannot silently free real SUT slots."""
from real_anchors import initialize


def launch_arguments(batch):
    return ['--task-id', batch['task_id'], '--launch-op', batch['launch_op'], '--evidence', 'Derived negative host scenario.']


def unknown(f):
    initialize(f)
    batch = f.cli('reserve', '--phase', 'analysis', '--para', 1)['batches'][0]
    common = launch_arguments(batch)
    f.cli('record-launch', *common, '--status', 'attempted')
    f.cli('record-launch', *common, '--status', 'unknown')
    blocked = f.cli('recover', '--task-id', batch['task_id'])
    f.check('unknown execution without queryable host stays blocked', blocked['status'] == 'blocked' and blocked['occupied'])
    task = f.state()['tasks'][batch['task_id']]
    f.check('unknown execution retains SQL active task and unknown intent', task['state'] == 'active' and task['launch']['status'] == 'unknown')
    reserve = f.cli('reserve', '--phase', 'analysis', '--para', 1)
    f.check('unknown execution counts against capacity and is not redelivered', reserve['active'] == 1 and reserve['workers'] == 0)
    f.cli('record-launch', *common, '--status', 'stopped', expected=2)
    f.cli('record-launch', *common, '--status', 'started', '--host-ref', 'unregistered-child', expected=2)
    f.check('unknown host never synthesized into registered quiet child', 'unregistered-child' not in f.actors and f.state()['tasks'][batch['task_id']]['state'] == 'active')
    return {'unknown_execution_retains_capacity': True}


def busy(f):
    initialize(f)
    batch = f.cli('reserve', '--phase', 'analysis', '--para', 1)['batches'][0]
    common = launch_arguments(batch)
    f.cli('record-launch', *common, '--status', 'attempted')
    task = f.consume('busy-child')
    f.cli('record-launch', *common, '--status', 'started', '--host-ref', 'busy-child', '--actor-id', 'busy-child', '--claimed-task-id', task)
    f.statuses['busy-child'] = {'type': 'busy'}
    f.host_unavailable = True
    blocked = f.cli('recover', '--task-id', task)
    f.check('host query failure cannot release writer', blocked['status'] == 'blocked' and blocked['occupied'] and f.state()['tasks'][task]['writer'] == 'busy-child')
    f.host_unavailable = False
    f.abort_stuck = True
    blocked = f.cli('recover', '--task-id', task)
    f.check('abort success alone cannot assert quiet', blocked['status'] == 'blocked' and blocked['occupied'] and f.statuses['busy-child']['type'] == 'busy')
    f.abort_stuck = False
    recovered = f.cli('recover', '--task-id', task)
    f.check('only verified quiet permits writer release', recovered['status'] == 'recovered' and not recovered['occupied'] and f.state()['tasks'][task]['writer'] is None and f.statuses['busy-child']['type'] == 'idle')
    return {'unavailable_retained_writer': True, 'busy_retained_writer': True, 'quiet_recovery': True}
