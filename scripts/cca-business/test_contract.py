"""Offline fail-closed contract tests; full public-CLI tests are run_business.py."""
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from fsm_routes import ContractError, fsm_request
from oc_routes import oc_request
from private_store import REPO, put, put_json, verify_corpus


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.task_id = 'task-' + '1' * 24
        self.variables = {'task_id': self.task_id, 'input_digest': 'complete-frozen-input'}
        task = {'state': 'active', 'dispatch': 'unknown', 'fsm': 'derived-fsm',
                'launch_item': {'const_vars': self.variables}}
        self.f = SimpleNamespace(constants={'capacity': '2'}, actors={}, statuses={}, queue=[],
                                 delivered=set(), permit=False, host_unavailable=False, abort_stuck=False,
                                 state=lambda: {'tasks': {self.task_id: task}})

    def acquire(self):
        return fsm_request(self.f, 'POST', '/identity/acquire', {},
                           {'session_id': 'test-root', 'agent_id': 'main', 'tool_name': 'fsm_dispatch_subagent'})

    def test_unknown_and_extra_parameters_fail_closed(self):
        for method, path, query, body in [('GET', '/unknown', {}, {}),
                  ('GET', '/dispatch/status', {'session_id': 'test-root', 'extra': 'x'}, {}),
                  ('POST', '/unknown', {}, {}), ('DELETE', '/dispatch/status', {}, {})]:
            with self.assertRaises(ContractError):
                fsm_request(self.f, method, path, query, body)
        self.assertEqual(self.f.queue, [])

    def test_committed_variable_response_and_identity_are_exact(self):
        query = {'session_id': 'test-root', 'agent_id': 'main', 'key': 'capacity'}
        self.assertEqual(fsm_request(self.f, 'GET', '/var/committed', query, {}), {'key': 'capacity', 'value': '2'})
        with self.assertRaises(ContractError):
            fsm_request(self.f, 'GET', '/var/committed', {**query, 'agent_id': 'unknown'}, {})
        with self.assertRaises(ContractError):
            fsm_request(self.f, 'POST', '/dispatch-subagent', {}, {'fsm': 'derived-fsm', 'vars': self.variables})

    def test_dispatch_matches_full_sql_variables_and_single_use_permit(self):
        self.acquire()
        with self.assertRaises(ContractError):
            fsm_request(self.f, 'POST', '/dispatch-subagent', {}, {'fsm': 'derived-fsm', 'vars': {'task_id': self.task_id}})
        self.acquire()
        body = {'fsm': 'derived-fsm', 'vars': deepcopy(self.variables)}
        self.assertEqual(fsm_request(self.f, 'POST', '/dispatch-subagent', {}, body), {'status': 'queued'})
        self.assertEqual(len(self.f.queue), 1)
        self.acquire()
        with self.assertRaises(ContractError):
            fsm_request(self.f, 'POST', '/dispatch-subagent', {}, body)
        self.assertEqual(len(self.f.queue), 1)

    def test_cancel_uses_real_queue_count_and_rejects_unknown_tasks(self):
        self.f.queue.append({'fsm': 'derived-fsm', 'vars': self.variables})
        self.acquire()
        self.assertEqual(fsm_request(self.f, 'POST', '/dispatch/cancel', {}, {'reservation': self.task_id}), {'removed': 1})
        self.acquire()
        self.assertEqual(fsm_request(self.f, 'POST', '/dispatch/cancel', {}, {'reservation': self.task_id}), {'removed': 0})
        self.acquire()
        with self.assertRaises(ContractError):
            fsm_request(self.f, 'POST', '/dispatch/cancel', {}, {'reservation': 'task-' + '2' * 24})

    def test_unknown_oc_never_invents_child_or_quiet(self):
        with self.assertRaises(ContractError):
            oc_request(self.f, 'GET', '/session/not-registered', {}, {})
        self.f.actors['child'] = {'fsm': 'derived-fsm'}
        with self.assertRaises(ContractError):
            oc_request(self.f, 'GET', '/session/status', {}, {})
        self.f.statuses['child'] = {'type': 'busy'}
        self.f.abort_stuck = True
        self.assertIs(oc_request(self.f, 'POST', '/session/child/abort', {}, {}), True)
        self.assertEqual(self.f.statuses['child']['type'], 'busy')
        self.f.host_unavailable = True
        with self.assertRaises(ContractError):
            oc_request(self.f, 'GET', '/session/status', {}, {})

    def test_evidence_hash_and_permissions_are_mandatory(self):
        with tempfile.TemporaryDirectory(prefix='.tmp-cb-unit-', dir=REPO) as directory:
            root = Path(directory)
            metadata = put(root / 'source.json', b'{}')
            put_json(root / 'index.json', {'files': [{'copy': 'source.json', **metadata}]})
            verify_corpus(root)
            (root / 'source.json').read_bytes()
            (root / 'source.json').write_bytes(b'{"tampered":true}')
            with self.assertRaises(ValueError):
                verify_corpus(root)
            (root / 'index.json').read_bytes()

    def test_declarative_contract_has_no_ignored_business_fields(self):
        contract = json.loads(Path(__file__).with_name('host-contract.json').read_text())
        self.assertEqual(len(contract['routes']), 9)
        self.assertTrue({'counts', 'reason', 'status', 'versions', 'full frozen inputs'} <= set(contract['neverIgnored']))


if __name__ == '__main__':
    unittest.main()
