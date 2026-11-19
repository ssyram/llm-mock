#!/usr/bin/env bash
# One bounded native scheduler job; no automatic retries and no process-name signals.
set -uo pipefail
HERE="$(cd "$(dirname "$BASH_SOURCE")" && pwd)"
source "$HERE/../ccv-env.sh"
snapshot_ensure || exit 2
BATCH="$HERE/results/acceptance-v2-a"
mkdir "$BATCH" || exit 2
python3 "$HERE/test_fuzz_plan.py" > "$BATCH/generator-tests.log" 2>&1
LANE_HOME="$HOME"
export CCV_MOCK_ISOLATION_ROOT="$SNAPSHOT_ROOT"
source "$X86_RUNTIME/prep/env.sh"
export HOME="$LANE_HOME"
export CCV_FUZZ_WAVE_OUT="$BATCH/wave"
python3 "$HERE/run-transfer.py" --snapshot "$SNAPSHOT_DIR" \
  --fsm-bin "$X86_RUNTIME/oi/bin/mcp-server-fsm" --output "$BATCH/transfer" \
  > "$BATCH/transfer.log" 2>&1 &
TRANSFER_PID=$!
printf '{"pid":%s,"role":"transfer-driver"}\n' "$TRANSFER_PID" > "$BATCH/owned-driver.json"
if bash "$HERE/run-fuzz-wave.sh" --execute --sizes "8 16 32" --seeds "1" > "$BATCH/wave.log" 2>&1; then
  WAVE_RC=0
else
  WAVE_RC=$?
fi
if wait "$TRANSFER_PID"; then
  TRANSFER_RC=0
else
  TRANSFER_RC=$?
fi
# Only a bounded filesystem wait for the already-owned native driver.
for ((i=0; i<240; i++)); do
  [ ! -f "$HERE/results/native-lane/normal-owned-b/validation.json" ] || break
  sleep 5
done
if python3 "$HERE/collect_results.py" --wave "$BATCH/wave" \
  --native "$HERE/results/native-lane/normal-owned-b" --transfer "$BATCH/transfer" \
  --out "$BATCH/result.json" > "$BATCH/summary.log" 2>&1; then
  COLLECT_RC=0
else
  COLLECT_RC=$?
fi
printf '{"wave_exit":%s,"transfer_exit":%s,"collect_exit":%s}\n' "$WAVE_RC" "$TRANSFER_RC" "$COLLECT_RC" > "$BATCH/driver-result.json"
cat "$BATCH/summary.log"
exit "$COLLECT_RC"
