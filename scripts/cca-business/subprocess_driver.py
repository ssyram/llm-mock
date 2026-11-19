"""Archive actual public-CLI subprocess I/O before asserting outcomes."""
import json
import subprocess
import sys
from pathlib import Path
from private_store import digest, put_json
from state_snapshot import snapshot

WRITES = {'init', 'reserve', 'update', 'claim', 'record-launch', 'finish', 'recover'}


class SubprocessDriver:
    def cli(self, command, *arguments, agent='main', expected=0, operation=None, environment=None):
        args = [sys.executable, '-B', str(self.home / 'scripts/cca_state.py'), command,
                '--session', 'test-root', '--agent', agent, '--workspace', str(self.workspace), *map(str, arguments)]
        if command in WRITES:
            self.serial += 1
            args += ['--operation', operation or f'op-{self.serial}']
        request_files = {}
        for flag in ('--input', '--scope-file'):
            if flag in args:
                path = Path(args[args.index(flag) + 1])
                raw = path.read_bytes()
                value = json.loads(raw)
                request_files[flag] = {'path': str(path), 'sha256': digest(raw), 'value': value}
                if command == 'finish':
                    request_files['drafts'] = {row['draft']: (path.parent / row['draft']).read_text()
                                              for row in value.get('reports', []) if (path.parent / row['draft']).is_file()}
        index = len(self.records)
        host_start = len(self.calls)
        proc = subprocess.run(args, env={**self.env, **(environment or {})}, cwd=self.workspace,
                              capture_output=True, text=True, timeout=60)
        record = {'index': index, 'command': command, 'argv': args, 'agent': agent,
                  'exit': proc.returncode, 'expected_exit': expected, 'stdout': proc.stdout, 'stderr': proc.stderr,
                  'request_files': request_files, 'host_request_range': [host_start, len(self.calls)],
                  'transport': 'real SUT subprocess; derived strict FSM/OC dependencies', 'case_kind': self.case_kind}
        self.records.append(record)
        put_json(self.root / 'operations' / f'{index:04d}.json', record)
        self.check('actual subprocess exit equals expected', proc.returncode == expected)
        try:
            result = json.loads(proc.stdout)
        except ValueError:
            result = None
        if isinstance(result, dict) and 'result_ref' in result:
            ref = result['result_ref']
            path = Path(ref['path']).resolve()
            path.relative_to(self.workspace)
            raw = path.read_bytes()
            self.check('result_ref exact hash and bytes', digest(raw) == ref['sha256'] and len(raw) == ref['bytes'])
            result = json.loads(raw)
        state = snapshot(self)
        put_json(self.root / 'snapshots' / f'{index:04d}.json', state)
        put_json(self.root / 'results' / f'{index:04d}.json', result)
        self.check('fixture source matches declared expected hashes', state['source_hashes'] == self.expected_sources)
        if state['sql_exists']:
            self.check('actual SQL integrity_check is ok', state['integrity_check'] == 'ok')
            self.check('full frozen inputs match SQL except explicit derived corruption', all(
                row['matches_sql'] != row['derived_corruption_expected'] for row in state['frozen_inputs'].values()))
            self.check('all accepted archives match exact SQL content and hash', all(
                row['path']['matches_content'] and row['path']['matches_accepted_hash'] for row in state['accepted_files']))
        return result

    def check(self, assertion, condition):
        row = {'index': len(self.assertions), 'operation': len(self.records) - 1,
               'assertion': assertion, 'passed': bool(condition)}
        self.assertions.append(row)
        put_json(self.root / 'assertions' / f'{row["index"]:04d}.json', row)
        if not condition:
            raise AssertionError(f'{self.root.name}: operation {row["operation"]}: {assertion}')

    def update(self, delta, **kwargs):
        path = self.workspace / f'delta-{self.serial + 1}-{len(self.records)}.json'
        put_json(path, delta)
        return self.cli('update', '--input', path, **kwargs)
