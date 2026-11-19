#!/usr/bin/env bash
# Cold-entry regression for the n1 write_intent boundary; no native OC run, no new lane.
set -euo pipefail
HERE="$(cd "$(dirname "$BASH_SOURCE")" && pwd)"
source "$HERE/../../ccv-env.sh"
NAME="${1:?usage: check-cold-entry.sh NEW_OUTPUT_NAME [LANE_RESULTS_NAME]}"
LANE="${2:-n1-s17-a}"
case "$NAME$LANE" in *[!A-Za-z0-9_.-]*) exit 2 ;; esac
LANE_HOME="$HOME"
source "$X86_RUNTIME/prep/env.sh"
export HOME="$LANE_HOME"
export CCV_CLIGHT_INSPECTOR=/Users/ssyram/.local/bin/ccv-clight-inspector CCV_REQUIRE_CLIGHT_HELPER=1
unset CCV_HOME
python3 "$HERE/check_cold_entry.py" --snapshot "$SNAPSHOT_DIR" \
  --lane-results "$HERE/results/native-lane/$LANE" --output "$HERE/results/$NAME"
