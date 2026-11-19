#!/usr/bin/env bash
# Direct check against the real transform hard gate that rejected n1-s17-b; no native run.
set -euo pipefail
HERE="$(cd "$(dirname "$BASH_SOURCE")" && pwd)"
source "$HERE/../../ccv-env.sh"
NAME="${1:?usage: check-transform-gate.sh NEW_OUTPUT_NAME [LANE_RESULTS_NAME]}"
LANE="${2:-n1-s17-b}"
case "$NAME$LANE" in *[!A-Za-z0-9_.-]*) exit 2 ;; esac
LANE_HOME="$HOME"
source "$X86_RUNTIME/prep/env.sh"
export HOME="$LANE_HOME"
unset CCV_HOME CCV_CLIGHT_INSPECTOR CCV_REQUIRE_CLIGHT_HELPER
python3 "$HERE/check_transform_gate.py" --snapshot "$SNAPSHOT_DIR" \
  --lane-results "$HERE/results/native-lane/$LANE" --output "$HERE/results/$NAME"
