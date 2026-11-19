#!/usr/bin/env bash
# Direct two-response Mock transport check; no native OC or long N1 run.
set -euo pipefail
HERE="$(cd "$(dirname "$BASH_SOURCE")" && pwd)"
source "$HERE/../../ccv-env.sh"
NAME="${1:?usage: check-wiring.sh NEW_OUTPUT_NAME DIRECT_SOURCE_OUTPUT_NAME}"
DIRECT="${2:?missing source output name}"
case "$NAME$DIRECT" in *[!A-Za-z0-9_.-]*) exit 2 ;; esac
LANE_HOME="$HOME"
source "$X86_RUNTIME/prep/env.sh"
export HOME="$LANE_HOME"
unset CCV_HOME
python3 "$HERE/check_wiring.py" --snapshot "$SNAPSHOT_DIR" --direct "$HERE/results/$DIRECT" \
  --output "$HERE/results/$NAME" --playbook "$MOCK_PLAYBOOK" --mock-server "$MOCK_SERVER" \
  --fsm-bin "$X86_RUNTIME/oi/bin/mcp-server-fsm"
