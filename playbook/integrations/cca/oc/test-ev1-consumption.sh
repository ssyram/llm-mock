#!/usr/bin/env bash
# EV1 direct functional consumption tests on attempt3 real artifacts (offline):
# result-aware guard replay / write precondition / normal walk / task-package
# target resolution / fence freeze optionality / complete+kill post-hoc.
# One-shot, no OC/model, reads only; nonzero exit on any failure.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export OC_MOCK_PRODUCT="${OC_MOCK_PRODUCT:-/tmp/oc944/current-sut}"
[[ -f "$OC_MOCK_PRODUCT/.version" ]] || { echo "test-ev1-consumption: SUT missing: $OC_MOCK_PRODUCT" >&2; exit 2; }
[[ -d /tmp/oc944-batch3/ev1-v1-fw ]] || { echo "test-ev1-consumption: attempt3 raw missing: /tmp/oc944-batch3" >&2; exit 2; }
exec python3 "$HERE/test_ev1_consumption.py"
