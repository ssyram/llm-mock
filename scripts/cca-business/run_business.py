#!/usr/bin/env python3
"""Run real public CCA CLI against strict derived dependencies; no model calls."""
import argparse
import json
import os
import sys
from pathlib import Path
from private_store import digest, private_root, put_json, seal_permissions, verify_corpus

sys.dont_write_bytecode = True


def fingerprints(home):
    files = sorted((home / 'scripts').rglob('*.py')) + sorted((home / 'scripts').rglob('*.sh'))
    return {str(path.relative_to(home)): digest(path.read_bytes()) for path in files}


def execute(home, corpus, output, repeat):
    os.umask(0o077)
    home, corpus = Path(home).resolve(), Path(corpus).resolve()
    index = verify_corpus(corpus)
    output = private_root(output)
    sys.path[:0] = [str(home / 'scripts'), str(home / 'scripts/tests')]
    from cca_runtime.cli_arguments import parser
    from business_fixture import BusinessFixture
    from host_probes import run as probes
    from scenario_all import run as all_cli
    from scenario_arguments import run as arguments
    from scenario_graph import run as graph
    from scenario_inputs import run as inputs
    from scenario_recovery import busy, unknown
    declared = set(next(action for action in parser()._actions if isinstance(action, argparse._SubParsersAction)).choices)
    before = fingerprints(home)
    report = {'format': 'cca-business-run/1', 'status': 'running', 'framework': str(home),
              'corpus': str(corpus), 'corpus_index_sha256': digest((corpus / 'index.json').read_bytes()),
              'source_kind': index['source_kind'], 'real_model_calls': 0, 'credential_free_repetitions': repeat,
              'real_successful_cca_trace_replayed': False, 'declared_commands': sorted(declared),
              'source_accepted': {'analysis': index['recorded_analysis_accepted'], 'eqclass': index['recorded_eqclass_accepted']},
              'cases': [], 'framework_fingerprints': before,
              'mock_fingerprints': {path.name: digest(path.read_bytes()) for path in sorted(Path(__file__).parent.glob('*'))
                                    if path.is_file() and path.suffix in {'.py', '.json'}},
              'host_contract_sha256': digest(Path(__file__).with_name('host-contract.json').read_bytes()),
              'scope': 'real OC interface/failure anchors; derived dependencies and report drafts; actual SUT CLI/SQL/files'}
    executed, operations, assertions, requests = set(), 0, 0, 0
    try:
        for repetition in range(repeat):
            for name, exercise in [('all', all_cli), ('args', arguments), ('unknown', unknown),
                                   ('busy', busy), ('inputs', inputs), ('graph', graph)]:
                root = output / f'r{repetition + 1:02d}' / name
                fixture = BusinessFixture(home, corpus, root, 'derived-success' if name == 'all' else 'derived-negative')
                try:
                    if name == 'all':
                        probes(fixture)
                    result = exercise(fixture)
                    commands = {row['command'] for row in fixture.records if row['exit'] == 0 and row['command'] in declared}
                    if name == 'all':
                        fixture.check('successful exact argv command coverage equals current SUT public parser', commands == declared)
                    executed |= commands
                    operations += len(fixture.records)
                    assertions += len(fixture.assertions)
                    requests += len(fixture.calls)
                    report['cases'].append({'name': name, 'repetition': repetition + 1, 'status': 'passed',
                          'kind': fixture.case_kind, 'root': str(root), 'commands': sorted(commands),
                          'operations': len(fixture.records), 'assertions': len(fixture.assertions),
                          'host_requests': len(fixture.calls), 'result': result})
                finally:
                    fixture.close()
        if executed != declared:
            raise AssertionError('public CLI coverage incomplete')
        verify_corpus(corpus)
        if fingerprints(home) != before:
            raise AssertionError('framework changed during execution; rerun against one final SUT snapshot')
        report.update(status='passed', executed_commands=sorted(executed), operations=operations,
                      assertions=assertions, host_requests=requests, evidence_hashes_reverified=True,
                      framework_unchanged=True, residual_risks=['No successful real CCA seed was available in imported evidence.',
                          'MCP shapes are real; internal HTTP envelopes and dependency states are derived.',
                          'Synthetic draft acceptance does not establish operator reasoning quality.'])
    except Exception as error:
        report.update(status='failed', error=type(error).__name__ + ': ' + str(error))
        raise
    finally:
        put_json(output / 'report.json', report)
        seal_permissions(output)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--home', type=Path, required=True)
    parser.add_argument('--corpus', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--repeat', type=int, default=1)
    args = parser.parse_args()
    if not 1 <= args.repeat <= 20:
        parser.error('--repeat must be between 1 and 20')
    report = execute(args.home, args.corpus, args.out, args.repeat)
    print(json.dumps({key: report[key] for key in ('status', 'executed_commands', 'operations', 'assertions', 'host_requests', 'credential_free_repetitions', 'real_model_calls')}))


if __name__ == '__main__':
    main()
