#!/usr/bin/env bash
# EV framework adapter wiring smoke (zero OC/FSM/product process):
# mock-llm-server + ev-fw-reply mount + loopback controller + ScenarioMachine
# translation. Real-OC framework runs are lock-gated and NOT started here.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SUT="${OC_MOCK_PRODUCT:-/tmp/oc-ev5829-sut/current-sut}"
[[ -f "$SUT/.version" ]] || { echo "test-ev-fw-adapter: SUT missing: $SUT (run ev-sut-prepare.sh)" >&2; exit 2; }
EV_FW_SMOKE_OUT="${EV_FW_SMOKE_OUT:-/tmp/ev-fw-smoke}" python3 "$HERE/ev-fw-smoke.py"
