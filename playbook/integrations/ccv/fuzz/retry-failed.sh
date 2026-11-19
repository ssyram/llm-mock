#!/usr/bin/env bash
# Parent schedules this once; unchanged 21-case wave and 22 matrices are not rerun.
set -euo pipefail
HERE="$(cd "$(dirname "$BASH_SOURCE")" && pwd)"
source "$HERE/../ccv-env.sh"
RUN_ID="${1:?usage: retry-failed.sh NEW_RUN_ID}"
case "$RUN_ID" in *[!A-Za-z0-9_.-]*|"") echo "unsafe run id" >&2; exit 2 ;; esac
BATCH="$HERE/results/$RUN_ID"
mkdir "$BATCH"
snapshot_ensure
LANE_HOME="$HOME"
export CCV_MOCK_ISOLATION_ROOT="$SNAPSHOT_ROOT"
source "$X86_RUNTIME/prep/env.sh"
export HOME="$LANE_HOME" TMPDIR=/private/tmp TMP=/private/tmp TEMP=/private/tmp
export XDG_CONFIG_HOME="$BATCH/env/config" XDG_DATA_HOME="$BATCH/env/data"
export XDG_STATE_HOME="$BATCH/env/state" XDG_CACHE_HOME="$BATCH/env/cache"
export PYTHONPYCACHEPREFIX="$BATCH/env/python"
mkdir -p "$XDG_CONFIG_HOME" "$XDG_DATA_HOME" "$XDG_STATE_HOME" "$XDG_CACHE_HOME"
if bash "$HERE/run-normal.sh" "$RUN_ID" 1200 > "$BATCH/native.log" 2>&1; then
  NATIVE_RC=0
else
  NATIVE_RC=$?
fi
if python3 "$HERE/run-transfer.py" --snapshot "$SNAPSHOT_DIR" \
  --fsm-bin "$X86_RUNTIME/oi/bin/mcp-server-fsm" --output "$BATCH/transfer-retry" --jobs 1 \
  --only test_analysis_execution_e2e.py test_apply_patch_permissions.py \
  test_proof_spawn_engine_behavior.py test_analysis_scc_typed_probe.py \
  test_analysis_external_call_sites.py test_analysis_publish_final_read.py \
  test_analysis_reentry_preserve.py > "$BATCH/transfer.log" 2>&1; then
  TRANSFER_RC=0
else
  TRANSFER_RC=$?
fi
if python3 "$HERE/merge_transfer_receipts.py" \
  --prior "$HERE/results/acceptance-v2-a/transfer/summary.json" \
  --retry "$BATCH/transfer-retry/summary.json" --wave "$HERE/results/acceptance-v2-a/wave" \
  --output "$BATCH/transfer-merged" > "$BATCH/merge.log" 2>&1; then
  MERGE_RC=0
else
  MERGE_RC=$?
fi
if python3 "$HERE/collect_results.py" --wave "$HERE/results/acceptance-v2-a/wave" \
  --native "$HERE/results/native-lane/$RUN_ID" --transfer "$BATCH/transfer-merged" \
  --out "$BATCH/result.json" > "$BATCH/summary.log" 2>&1; then
  COLLECT_RC=0
else
  COLLECT_RC=$?
fi
printf '{"run_id":"%s","native_exit":%s,"transfer_exit":%s,"merge_exit":%s,"collect_exit":%s}\n' \
  "$RUN_ID" "$NATIVE_RC" "$TRANSFER_RC" "$MERGE_RC" "$COLLECT_RC" > "$BATCH/driver-result.json"
cat "$BATCH/summary.log"
exit "$COLLECT_RC"
