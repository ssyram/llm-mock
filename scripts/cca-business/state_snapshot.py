"""Read-only SQL, frozen-input, source and publication observations."""
import json
import sqlite3
from pathlib import Path
from private_store import digest


def source_hashes(source):
    return {str(path.relative_to(source)): digest(path.read_bytes())
            for path in sorted(Path(source).rglob('*')) if path.is_file()}


def snapshot(fixture):
    sql = fixture.workspace / '_cca_analysis/callgraph.db'
    result = {'source_hashes': source_hashes(fixture.source), 'sql_exists': sql.is_file()}
    if not sql.is_file():
        return result
    with sqlite3.connect(sql.as_uri() + '?mode=ro', uri=True) as connection:
        result['integrity_check'] = connection.execute('PRAGMA integrity_check').fetchone()[0]
        result['tables'] = {name: connection.execute('SELECT COUNT(*) FROM "' + name + '"').fetchone()[0]
                            for name, in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    state = fixture.state()
    result['state'] = state
    result['frozen_inputs'] = {}
    for task_id, task in state['tasks'].items():
        for ref, expected in task['package']['target_inputs'].items():
            path = Path(task['task_dir']) / ref
            raw = path.read_bytes() if path.is_file() else None
            try:
                matches = raw is not None and json.loads(raw) == expected
            except ValueError:
                matches = False
            result['frozen_inputs'][task_id + '/' + ref] = {
                'sha256': digest(raw) if raw is not None else None, 'matches_sql': matches,
                'derived_corruption_expected': task_id + '/' + ref in fixture.expected_corrupt_inputs}
    result['accepted_files'] = []
    for phase, records in state['accepted'].items():
        for key, record in records.items():
            item = {'phase': phase, 'target': key, 'version': record.get('version')}
            for field in ('path', 'publish_path'):
                if record.get(field):
                    path = fixture.workspace / record[field]
                    raw = path.read_bytes() if path.is_file() else None
                    item[field] = {'path': str(path), 'sha256': digest(raw) if raw is not None else None,
                                   'matches_content': raw == record['content'].encode(),
                                   'matches_accepted_hash': raw is not None and digest(raw) == record['sha256']}
            result['accepted_files'].append(item)
    return result
