#!/usr/bin/env bash
# Offline EV scenario-construction functional tests + deterministic fence repro.
# No OC, no model, no SUT modification, no HTTP. Nonzero exit on any failure.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SUT="${OC_MOCK_PRODUCT:-/tmp/oc-ev5829-sut/current-sut}"
[[ -f "$SUT/.version" ]] || { echo "test-ev-scenario-construction: SUT missing: $SUT" >&2; exit 2; }
FAIL=0
python3 "$HERE/test_ev1_construction.py" || FAIL=1
python3 "$HERE/test_ev3_construction.py" || FAIL=1
python3 "$HERE/mock_fence_ledger_repro.py" || FAIL=1
[[ "$FAIL" == 0 ]] && echo "ev-scenario-construction: ALL PASS" || echo "ev-scenario-construction: FAILURES" >&2
exit "$FAIL"
