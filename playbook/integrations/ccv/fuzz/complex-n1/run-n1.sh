#!/usr/bin/env bash
# Parent's single scriptTask entry. N1 is separate from the running N0/c lane.
set -euo pipefail
HERE="$(cd "$(dirname "$BASH_SOURCE")" && pwd)"
source "$HERE/../../ccv-env.sh"
RUN_ID="${1:?usage: run-n1.sh NEW_RUN_ID [SEED]}"
SEED="${2:-17}"
[ "$(git -C "$SNAPSHOT_DIR" rev-parse HEAD)" = "$CCV_HEAD" ]
LANE_HOME="$HOME"
export CCV_MOCK_ISOLATION_ROOT="$SNAPSHOT_ROOT"
source "$X86_RUNTIME/prep/env.sh"
export HOME="$LANE_HOME" CCV_N1_SEED="$SEED"
export CCV_CLIGHT_INSPECTOR=/Users/ssyram/.local/bin/ccv-clight-inspector CCV_REQUIRE_CLIGHT_HELPER=1
unset CCV_NATIVE_STARTUP_PROBE
N1_OUT="${CCV_N1_OUT:-$HERE/results/native-lane}"                            # 候选重测可用CCV_N1_OUT改写到新run目录
mkdir -p "$N1_OUT"
python3 "$HERE/n1_entry.py" --snapshot "$SNAPSHOT_DIR" --runtime "$X86_RUNTIME" \
  --opencode "$OC_BIN" --mock-server "$MOCK_SERVER" --playbook "$MOCK_PLAYBOOK" \
  --output "$N1_OUT" --isolation-root "$ISOLATION_ROOT" \
  --run-id "$RUN_ID" --without-rocq-mcp --timeout 3600
