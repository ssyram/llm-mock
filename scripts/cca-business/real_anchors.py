"""Exact replay assertions on real init and a real failed update boundary."""
from copy import deepcopy
from private_store import read_json


def initialize(f):
    kind = f.case_kind
    f.case_kind = 'real-interface-anchor'
    try:
        actual = f.init(operation='anchor-init')
    finally:
        f.case_kind = kind
    recorded = read_json(f.corpus / 'projection.json')['real_init']
    f.check('real init complete response field set', set(actual) == set(recorded))
    for field in ('nodes', 'raw_edges', 'entries', 'warnings', 'stats', 'actions', 'revision', 'replayed'):
        f.check('real init exact ' + field, actual[field] == recorded[field])
    scope = {**recorded['source_scope'], 'source_root': str(f.source)}
    f.check('real init source scope with explicit path binding', actual['source_scope'] == scope)
    config = {**recorded['config'], 'session': 'test-root', 'workspace': str(f.workspace),
              'source_root': str(f.source), 'sql_path': f.constants['cca_sql_path'],
              'framework_home': str(f.home), 'batch_fsms': {'analysis': f.constants['cca_analysis_batch_fsm'],
                                                       'eqclass': f.constants['cca_eqclass_batch_fsm']}}
    f.check('real init full config with only declared identity/path bindings', actual['config'] == config)
    f.check('real init capacity retained', actual['config']['capacity'] == 2)
    return actual


def rejected_update(f, init):
    edge = deepcopy(init['raw_edges'][0])
    edge['reason'] = 'Derived reclassification without mandatory replacement justification.'
    before = f.state()
    kind = f.case_kind
    f.case_kind = 'real-interface-anchor'
    try:
        result = f.update({'raw_edges': [edge]}, expected=2)
    finally:
        f.case_kind = kind
    expected = read_json(f.corpus / 'projection.json')['real_update_failure']
    f.check('real failed update exact status/component/error', result == expected)
    f.check('real failed update cannot alter SQL state', f.state() == before)
