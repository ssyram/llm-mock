"""Actual CLI graph evidence validation and stale-source provenance guards."""
from copy import deepcopy
from private_store import digest
from real_anchors import initialize, rejected_update
from state_snapshot import source_hashes


def run(f):
    initial = initialize(f)
    rejected_update(f, initial)
    edge = deepcopy(initial['raw_edges'][0])
    for proof in ({'file': '../escape.c', 'line': 1}, {'file': 'fixture.c', 'line': 9999}):
        before = f.state()
        candidate = {**edge, 'edge_id': 'derived-invalid-proof', 'evidence': [proof]}
        result = f.update({'raw_edges': [candidate]}, expected=2)
        f.check('invalid source evidence rejected without SQL mutation', result['status'] == 'error' and f.state() == before)
    edge['certainty'] = 'confirmed'
    edge['reason'] = 'Derived review confirms the existing source-anchored direct call.'
    edge['replaces_reason'] = 'Explicitly reviewed parser candidate at the unchanged source line.'
    f.update({'raw_edges': [edge]})
    state = f.state()
    recorded = state['raw_edges'][edge['edge_id']]
    f.check('graph keeps exact raw evidence and content-version origin', recorded['evidence'] == initial['raw_edges'][0]['evidence'] and recorded['source_versions'] == {'fixture.c': digest((f.source / 'fixture.c').read_bytes())})
    from cca_runtime.epsilon_graph import projections
    projected = projections(state)
    f.check('effective edge retains full raw-fact provenance', any(
        projected['provenance_graph'][item['provenance_ref']]['raw_edge_facts'].get(edge['edge_id']) == recorded
        for item in projected['effective_edges']))
    source = f.source / 'fixture.c'
    text = source.read_text()
    source.write_text(text.replace('return x + 1;', 'return x + 2;'))
    f.expected_sources = source_hashes(f.source)
    f.update({'refresh_sources': True, 'reason': 'Derived source mutation requires explicit review.'})
    diagnostic = f.cli('get-next', '--phase', 'analysis')
    f.check('refresh cannot launder old raw-source evidence', not diagnostic['plans'] and any(item.get('stale_evidence') for item in diagnostic['blocked']))
    before = f.state()
    stale = f.update({'raw_edges': [edge]}, expected=2)
    f.check('stale submitted source version is rejected atomically', 'stale' in stale['error'] and f.state() == before)
    edge.pop('source_versions')
    edge['replaces_reason'] = 'Derived changed source anchor explicitly revalidated.'
    f.update({'raw_edges': [edge]})
    diagnostic = f.cli('get-next', '--phase', 'analysis')
    f.check('explicit revalidation restores an actual runnable plan', bool(diagnostic['plans']))
    return {'source_evidence_rejections': 3, 'raw_and_effective_provenance': True,
            'stale_source_blocked_until_revalidated': True, 'source_mutation_is_derived_only': True}
