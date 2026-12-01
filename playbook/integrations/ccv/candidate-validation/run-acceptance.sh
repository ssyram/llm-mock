#!/usr/bin/env bash
# 父会话唯一 scriptTask 入口:对未来修复候选做真实重测(21随机+29材料+N1-d),不在本脚本内sleep/nohup。
# 用法: run-acceptance.sh --candidate <完整SHA> --run-id <唯一ID>
# 新候选SHA未定前保持pending;不运行本脚本不得声称任何候选已测。
set -uo pipefail

CANDIDATE="" RUN_ID=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    --candidate) CANDIDATE="$2"; shift 2 ;;
    --run-id) RUN_ID="$2"; shift 2 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done
[ -n "$CANDIDATE" ] || { echo "usage: run-acceptance.sh --candidate FULL_SHA --run-id UNIQUE" >&2; exit 2; }
[ -n "$RUN_ID" ] || { echo "usage: run-acceptance.sh --candidate FULL_SHA --run-id UNIQUE" >&2; exit 2; }

HERE="$(cd "$(dirname "$BASH_SOURCE")" && pwd)"
export CCV_MOCK_CANDIDATE="$CANDIDATE"                       # ccv-env 显式来源选择;不设则默认c7旧入口
source "$HERE/../ccv-env.sh"
snapshot_ensure                                              # 原生干净候选快照: 21随机与N1-d用,无材料改动
FSM_BIN="$X86_RUNTIME/oi/bin/mcp-server-fsm"
RESULTS="$HERE/results/$RUN_ID"
[ ! -e "$RESULTS" ] || { echo "run-id already exists: $RESULTS" >&2; exit 2; }
mkdir -p "$RESULTS/logs" "$RESULTS/probes"
OVERLAY_DIR="$SNAPSHOT_ROOT/overlay-$RUN_ID"

declare -a STEP_NAMES STEP_RCS
step() {
  local name="$1"; shift
  local rc=0
  "$@" >"$RESULTS/logs/$name.log" 2>&1 || rc=$?
  STEP_NAMES+=("$name"); STEP_RCS+=("$rc")
  echo "[$name] rc=$rc" >&2
}

step probe-ccv-repo   python3 "$HERE/repo_probe.py" --repo "$CCV_REPO" --label ccv-repo --out "$RESULTS/probes/ccv-repo.json"
step probe-snapshot   python3 "$HERE/repo_probe.py" --repo "$SNAPSHOT_DIR" --label candidate-snapshot --out "$RESULTS/probes/candidate-snapshot.json"
step overlay-build    python3 "$HERE/overlay_build.py" --ccv-repo "$CCV_REPO" --candidate "$CANDIDATE" \
                        --overlay-dir "$OVERLAY_DIR" --report "$RESULTS/overlay-report.json" --allow-helper-advance
step wave-21          env CCV_FUZZ_WAVE_OUT="$RESULTS/wave" bash "$CCV_MOCK_ROOT/fuzz/run-fuzz-wave.sh" \
                        --execute --seeds "1" --sizes "8 16 32"
step transfer-29      python3 "$CCV_MOCK_ROOT/fuzz/run-transfer.py" --snapshot "$OVERLAY_DIR" \
                        --fsm-bin "$FSM_BIN" --output "$RESULTS/transfer" \
                        --production-commit "$CANDIDATE" --overlay-report "$RESULTS/overlay-report.json"
step n1d-seed17       env CCV_N1_OUT="$RESULTS/n1d" bash "$CCV_MOCK_ROOT/fuzz/complex-n1/run-n1.sh" "$RUN_ID-n1d" 17
step collect-binding  python3 "$HERE/collect_binding.py" --results "$RESULTS" --candidate "$CANDIDATE" --fsm-bin "$FSM_BIN"

FAILED=0
STEP_ARGS=()
for i in "${!STEP_NAMES[@]}"; do
  STEP_ARGS+=("${STEP_NAMES[$i]}=${STEP_RCS[$i]}")
  [ "${STEP_RCS[$i]}" -eq 0 ] || FAILED=1
done
python3 - "$RESULTS" "$CANDIDATE" "$RUN_ID" "$FAILED" "${STEP_ARGS[@]}" <<'PY'
import datetime, json, pathlib, sys
results, candidate, run_id, failed = sys.argv[1:5]
steps = [{"name": name, "rc": int(rc), "log": f"logs/{name}.log"}
         for name, rc in (item.split("=", 1) for item in sys.argv[5:])]
report = {"run_id": run_id, "candidate": candidate, "steps": steps, "failed": failed == "1",
          "finished_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
pathlib.Path(results, "run-report.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report))
PY
exit "$FAILED"
