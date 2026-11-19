"""Real frozen-input tamper rejection, SQL restoration and Eq base staleness."""
import json
from pathlib import Path
from private_store import digest
from real_anchors import initialize


def run(f):
    initialize(f)
    key = f.cli('get-next', '--phase', 'analysis')['plans'][0]['targets'][0]
    task = f.cli('claim', '--phase', 'analysis', '--targets', json.dumps([key]))
    context = f.cli('get-task-context', '--task-id', task['task_id'])
    path = f.draft(task['task_id'])
    ref = context['targets'][0]['input_ref']
    frozen = Path(context['task_dir']) / ref
    original = frozen.read_bytes()
    frozen.chmod(0o600)
    frozen.write_text('{}')
    f.expected_corrupt_inputs = {task['task_id'] + '/' + ref}
    blocked = f.cli('finish', '--task-id', task['task_id'], '--input', path)
    f.check('tampered full input blocks report', blocked['reports'][0]['status'] == 'blocked')
    f.check('blocked report has no fake acceptance and keeps writer', key not in f.state()['accepted']['analysis'] and f.state()['tasks'][task['task_id']]['writer'] == 'main')
    f.expected_corrupt_inputs = set()
    f.cli('export', '--phase', 'analysis', '--out', f.workspace / '_cca_analysis/export')
    f.check('actual export restores exact frozen input bytes from SQL', frozen.read_bytes() == original and json.loads(original) == context['target_inputs'][ref])
    accepted = f.cli('finish', '--task-id', task['task_id'], '--input', path)
    f.check('corrected full input accepted by actual SUT', accepted['reports'][0]['status'] == 'accepted')
    for plan in f.cli('get-next', '--phase', 'analysis')['plans']:
        remaining = f.cli('claim', '--phase', 'analysis', '--targets', json.dumps(plan['targets']))
        result = f.cli('finish', '--task-id', remaining['task_id'], '--input', f.draft(remaining['task_id']))
        f.check('remaining Analysis prerequisite genuinely accepted', all(row['status'] == 'accepted' for row in result['reports']))
    eq_key = f.cli('get-next', '--phase', 'eqclass')['plans'][0]['targets'][0]
    eq = f.cli('claim', '--phase', 'eqclass', '--targets', json.dumps([eq_key]))
    path = f.draft(eq['task_id'], 'eqclass')
    result = json.loads(path.read_text())
    result['reports'][0]['base_report_version'] = 'derived-wrong-base'
    path.write_text(json.dumps(result))
    stale = f.cli('finish', '--task-id', eq['task_id'], '--input', path)
    f.check('stale Eq base cannot create accepted Eq report', stale['reports'][0]['status'] == 'stale' and eq_key not in f.state()['accepted']['eqclass'])
    return {'frozen_input_tamper_rejected': True, 'sql_restoration_exact': True, 'stale_eq_base_rejected': True,
            'frozen_input_sha256': digest(original)}
