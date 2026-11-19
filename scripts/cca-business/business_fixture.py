"""Reuse H draft interfaces, replacing all permissive fakehost construction."""
import json
import os
import secrets
import subprocess
from pathlib import Path
from cca_v2_fixture import Fixture as DraftFixture
from contract_server import start_servers
from private_store import put, put_json, read_json, seal_permissions
from state_snapshot import source_hashes
from subprocess_driver import SubprocessDriver


class BusinessFixture(SubprocessDriver, DraftFixture):
    def __init__(self, home, corpus, root, case_kind='derived-success'):
        self.home, self.corpus, self.root = Path(home), Path(corpus), Path(root)
        self.root.mkdir(mode=0o700, parents=True, exist_ok=False)
        self.workspace = self.root / 'w'
        self.source = self.workspace / 'src'
        self.source.mkdir(mode=0o700, parents=True)
        put(self.source / 'fixture.c', (self.corpus / 'original/source/fixture.c').read_bytes())
        self.scope = self.workspace / 'scope.json'
        put_json(self.scope, {'source_scope': {'source_root': str(self.source), 'scan_roots': ['.'], 'exclusions': []}})
        self.data = self.root / 'f'
        self.data.mkdir(mode=0o700)
        self.token = 'derived-local-' + secrets.token_hex(16)
        put(self.data / 'auth.token', self.token)
        self.queue, self.actors, self.statuses, self.calls = [], {}, {}, []
        self.delivered, self.permit = set(), False
        self.host_unavailable = self.abort_stuck = False
        self.serial, self.records, self.assertions = 0, [], []
        self.case_kind = case_kind
        self.expected_corrupt_inputs = set()
        self.constants = {'parallel_worker_capacity': '2', 'cca_framework_home': str(self.home),
                          'cca_workspace': str(self.workspace), 'cca_source_root': str(self.source),
                          'cca_sql_path': str(self.workspace / '_cca_analysis/callgraph.db'),
                          'cca_analysis_batch_fsm': 'derived-analyze-batch-decoupled',
                          'cca_eqclass_batch_fsm': 'derived-eqclass-batch-decoupled'}
        projection = read_json(self.corpus / 'projection.json')
        bindings = {key: {'recorded': projection['variables'][key]['response']['value'], 'runtime': value}
                    for key, value in self.constants.items()}
        bindings['session_id'] = {'recorded': projection['variables']['session_id']['response']['value'], 'runtime': 'test-root'}
        put_json(self.root / 'bindings.json', {'source': 'real committed variable values', 'explicit': bindings,
                 'unbound_business_values': ['counts', 'reason', 'status', 'version', 'full inputs']})
        self.initial_sources = self.expected_sources = source_hashes(self.source)
        start_servers(self)
        self.env = {'PATH': os.environ['PATH'], 'HOME': str(self.root / 'home'), 'LANG': 'en_US.UTF-8',
                    'FSM_DATA_DIR': str(self.data), 'OPENCODE_SERVER_URL': f'http://127.0.0.1:{self.oc.server_port}',
                    'CCA_MAX_BATCH_SIZE': '16', 'PYTHONDONTWRITEBYTECODE': '1',
                    'GIT_CEILING_DIRECTORIES': str(self.root)}
        probe = subprocess.run(['git', 'rev-parse', '--is-inside-work-tree'], cwd=self.workspace,
                               env=self.env, capture_output=True, text=True)
        self.check('isolated workdir has no discoverable Git repository', probe.returncode != 0)
        put_json(self.root / 'endpoints.json', {'fsm_socket': str(self.data / 'server.sock'),
                 'oc': self.env['OPENCODE_SERVER_URL'], 'no_real_credentials': True, 'non_git_probe_exit': probe.returncode})

    def state(self):
        from cca_runtime.storage import Authority
        with Authority(self.workspace).reading() as transaction:
            return json.loads(json.dumps(transaction.state))

    def consume(self, actor='derived-child'):
        self.check('host consumes only an available queue item', bool(self.queue))
        self.check('host child ID is unique', actor not in self.actors)
        item = self.queue.pop(0)
        task = self.state()['tasks'][item['vars']['task_id']]
        self.check('host consumption matches complete persisted const_vars', item['vars'] == task['launch_item']['const_vars'])
        self.actors[actor] = {**item['vars'], 'fsm': item['fsm']}
        self.statuses[actor] = {'type': 'idle'}
        return task['id']

    def draft(self, task_id, phase='analysis', delta=None, attention=None):
        task = self.state()['tasks'][task_id]
        directory = Path(task['task_dir'])
        for path in directory.rglob('*'):
            if path.is_file():
                path.read_bytes()
        return DraftFixture.draft(self, task_id, phase, delta, attention)

    def close(self):
        for server in (self.fsm, self.oc):
            server.shutdown()
            server.server_close()
        for thread in self.threads:
            thread.join(timeout=5)
        seal_permissions(self.root)
