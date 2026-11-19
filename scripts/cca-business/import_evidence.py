#!/usr/bin/env python3
"""Import a bounded, task-owned real failure corpus; never alter originals."""
import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from evidence_projection import CHILD, ROOT, native_projection, public_shapes
from private_store import digest, private_root, put, put_json, seal_permissions, verify_corpus

FAILURES = ['96eee359-daa2-4a9d-a2d3-d22d5ba775e2', 'cce55278-9c49-4409-a7a0-520ef404d72e']


def import_evidence(micro, output):
    os.umask(0o077)
    micro, output = Path(micro).resolve(), private_root(output)
    files = []

    def copy(source, destination, expected=None):
        source = Path(source)
        data = source.read_bytes()
        if expected and digest(data) != expected:
            raise ValueError('source hash differs from ownership index')
        metadata = put(output / destination, data)
        files.append({'source': str(source), 'copy': destination, **metadata})
        return json.loads(data) if source.suffix == '.json' else data

    manifest = copy(micro / 'run-manifest.json', 'original/run-manifest.json')
    summary = copy(micro / 'evidence/final-evidence-summary.json', 'original/final-evidence-summary.json')
    owned = copy(micro / 'evidence/owned-capture-index.json', 'original/owned-capture-index.json')
    documents = {}
    for sid in (ROOT, CHILD):
        documents[sid] = copy(micro / f'evidence/{sid}-native-sql-rows.json', f'original/{sid}.json')
    projection = native_projection(documents)
    selected = [owned['terminal_model_pairs'][role]['pair_id'] for role in ('formal-root', 'direct-child')]
    for ident in selected:
        row = next(row for row in owned['index'] if row['id'] == ident)
        if row['session_id'] not in {ROOT, CHILD}:
            raise ValueError('selected recording is not Root/child owned')
        values = {}
        for name in ('request.json', 'pair.json'):
            metadata = next(value for value in row['files'] if value['name'] == name)
            values[name] = copy(Path(row['original_directory']) / name, f'original/pairs/{ident}/{name}', metadata['sha256'])
        actual_hash = digest((output / f'original/pairs/{ident}/request.json').read_bytes())
        if values['pair.json']['requestHash'] != actual_hash:
            raise ValueError('paired requestHash does not match original request bytes')
        if values['request.json']['request']['options']['sessionId'] != row['session_id']:
            raise ValueError('recorded options.sessionId does not match owned index')
    for ident in FAILURES:
        row = next(row for row in owned['index'] if row['id'] == ident)
        for name in ('request.json', 'failure.json'):
            metadata = next(value for value in row['files'] if value['name'] == name)
            value = copy(micro / 'evidence/capture-pairs' / ident / name, f'original/failures/{ident}/{name}', metadata['sha256'])
            if name == 'failure.json' and (value['status'] != 'failed-no-success-pair' or value['stage'] != 'conversion'):
                raise ValueError('required failure anchor was not a conversion failure')
    source = manifest['source']
    copy(source['path'], 'original/source/fixture.c', source['sha256'])
    put_json(output / 'projection.json', projection)
    files.append({'source': 'derived from hashed native exports', 'copy': 'projection.json',
                  'sha256': digest((output / 'projection.json').read_bytes()),
                  'bytes': (output / 'projection.json').stat().st_size})
    put_json(output / 'shapes.json', public_shapes(projection))
    put_json(output / 'index.json', {'format': 'cca-business-evidence/1', 'files': files,
             'imported_at': datetime.now(timezone.utc).isoformat(),
             'importer_fingerprints': {name: digest(Path(__file__).with_name(name).read_bytes())
                                       for name in ('import_evidence.py', 'evidence_projection.py', 'private_store.py')},
             'source_kind': 'real-interface-and-failure', 'source_success_claim': False,
             'recorded_analysis_accepted': summary['analysis_accepted'],
             'recorded_eqclass_accepted': summary['eqclass_accepted'],
             'selected_pairs': selected, 'selected_failures': FAILURES,
             'ownership': 'fixed Root/child native exports and exact owned index pair IDs'})
    seal_permissions(output)
    verify_corpus(output)
    return {'status': 'imported', 'files': len(files), 'corpus': str(output),
            'real_cli_anchors': len(projection['cli']), 'real_successful_cca_seed': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--micro', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(import_evidence(args.micro, args.out)))


if __name__ == '__main__':
    main()
