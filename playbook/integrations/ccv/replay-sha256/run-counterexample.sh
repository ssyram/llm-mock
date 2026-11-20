#!/usr/bin/env bash
set -euo pipefail
source '/Users/ssyram/workspace/work-fv/c-code-verify/.pi/01a1e92d-d955-7243-865d-871702e1c484/rebase-x86-runtime-ready/prep/env.sh'
export LC_ALL=C CCV_COQ_MAX_JOBS=1
HERE='/Users/ssyram/workspace/ai-tools/mock-with-pi/playbook/integrations/ccv/replay-sha256'
python3 - "$HERE" <<'PY'
import hashlib
import json
import sys
from pathlib import Path
root = Path(sys.argv[1])
binding = json.loads((root / 'source-bindings.json').read_text())
kernel = root / 'compat/kernel'
kernel.mkdir(exist_ok=True)
for row in binding['counterexample_sources']:
    source = Path(row['real_source'])
    if hashlib.sha256(source.read_bytes()).hexdigest() != row['sha256']:
        raise SystemExit('counterexample source digest differs: ' + str(source))
    target = kernel / row['logical_source']
    if target.exists():
        if target.resolve() != source.resolve():
            raise SystemExit('unexpected existing target: ' + str(target))
    else:
        target.symlink_to(source)
PY
cd '/Users/ssyram/.ccv-mock-replay-sha256/lanes/s2-sha2/workspaces/s2-sha2'
bash '/Users/ssyram/.ccv-mock-replay-sha256/snap-469d9982e0ffa6e5b8dfbc7c20ba7d9aff692a01/scripts/checks/formal/coq_make.sh' \
  "$HERE/compat/kernel" --clean alloc_iface.v alloc_min.v sha2_256.v cs_sha2_256.v \
  rep_sha2_256.v lifecycle_core.v lifecycle_sat.v borrow_alignment.v
cd "$HERE/compat/kernel"
timeout 60 coqtop -quiet -R . '' < ../print_assumptions.v
