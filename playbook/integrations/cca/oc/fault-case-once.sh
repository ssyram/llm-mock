#!/usr/bin/env bash
# 单故障 case 一次性亲跑入口 v4: 精确case定位+result.mock对账+部分profile exit1合法性--
# (1) case-status.json 是全case数组, 按 --only 同款 selector 子串匹配 case_id 恰好一项定位
#     (旧版读[0]取到别的planned case, 误等launcher退出); 
# (2) 对账按生产 EXPECTED 映射真实字段: expected_rejection 的故障证据在 result.json
#     mock.fault_scenario/mock.fault_kind, receipt.first_fault 应为 null(预期注入非未处理);
# (3) launcher exit1 按生产契约(run-matrix: 0 iff all_done)判部分profile合法性, 不一概吞1;
#     对账逻辑在 fault-case-reconcile.py(实时/离线复算共用同一入口)。
# 前版缺陷修复保留: 控制日志独立目录; sock 长度预检; STOP_WAIT 后 launcher 仍活绝不 wait(exit6);
# 只用已声明本 run 生命周期, 绝不按名/组 kill. 真实返回上界=各有限段之和(按参数计算)。
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENTRY="$HERE/run-mock0.sh"
SIDE="$HERE/stop-witness-sidecar.py"
OBS="$HERE/stop-chain-observer.py"
REC="$HERE/fault-case-reconcile.py"
SUT="${OC_MOCK_PRODUCT:-/tmp/oc-mock-sut-new/current-sut}"
MANIFEST_SHA_EXPECT="${FC_MANIFEST_SHA:-234367d19bc7413531349f069b258face286f7ea9b9b164dbc9b8ebde097aae9}"
FAULT="fsm_unexpected_reject"
PLAN_ONLY=0
for arg in "$@"; do case "$arg" in
  --plan) PLAN_ONLY=1 ;;
  -*) echo "fault-case-once: bad arg: $arg" >&2; exit 2 ;;
  *) FAULT="$arg" ;;
esac; done
fail() { echo "fault-case-once: $*" >&2; exit 2; }

DIR_WAIT_S="${FC_DIR_WAIT_S:-120}"; META_WAIT_S="${FC_META_WAIT_S:-120}"
DEADLINE_S=1620                                   # 生产 case 预算(不截短)
STOP_WAIT_S="${FC_STOP_WAIT_S:-120}"
SIDECAR_INTERVAL="${FC_SIDECAR_INTERVAL:-0.5}"; SIDECAR_SAMPLES="${FC_SIDECAR_SAMPLES:-4000}"
POST_EXIT_S="${FC_POST_EXIT_S:-10}"
TERM_WAIT_S="${FC_TERM_WAIT_S:-$(( DEADLINE_S + STOP_WAIT_S ))}"
SIDECAR_BOUND=$(python3 -c "print(int(${SIDECAR_SAMPLES}*${SIDECAR_INTERVAL}+${POST_EXIT_S}+60))")
UPPER=$(python3 -c "print(int(${DIR_WAIT_S}+${META_WAIT_S}+${TERM_WAIT_S}+${STOP_WAIT_S}+${SIDECAR_BOUND}+60))")

# 短代码前缀: 防长 fault 名 + UTC 撞 104B(sock=OUT+“/runs/r-XXXXXXXXXX-t1-YYMMDDHHMMSS/l/fsm/server.sock”≈OUT+51B)
SHORT=$(python3 -c "print({'fsm_unexpected_reject':'fur','duplicate_tool_result':'dtr','resubmit_after_success':'ras','client_auto_retry':'car','main_no_progress_loop':'mnl','worker_spawns_worker':'wsw','compaction_reply_missing_count':'crm','rate429_declared_load':'r429'}.get('$FAULT','$FAULT'))")
OUT_BASE="${FC_OUT_BASE:-/tmp/oc-mock-ft/$SHORT}"
CTRL_BASE="${FC_CTRL_BASE:-/tmp/oc-mock-ft-ctrl/$SHORT}"
TAG="$(date -u +%H%M%S)"
OUT="$OUT_BASE-$TAG"; CTRL="$CTRL_BASE-$TAG"
SELECTOR="mock-0.low-low.${FAULT}:v32"
RUN_CMD="${FC_CASE_CMD:-MODE=new-qual OC_MOCK_PRODUCT=$SUT OC_MOCK_OUT=$OUT bash $ENTRY $SELECTOR}"

# 身份与 sock 长度预检(均只核不改; plan 亦执行同样检查)
[[ -f "$SUT/.version" && "$(cat "$SUT/.version" 2>/dev/null)" == "2026.11.13-1" ]] || fail "SUT .version 非 2026.11.13-1: $SUT(只核不重建)"
[[ "$(shasum -a 256 "$SUT/../source-manifest.json" 2>/dev/null | awk '{print $1}')" == "$MANIFEST_SHA_EXPECT" ]] || fail "SUT manifest 不符(只核不重建)"
read -r EXPECTED_STATUS EXPECTED_KIND < <(python3 - "$SUT" "$FAULT" <<'PY'
import ast, sys
sut, fault = sys.argv[1:3]
tree = ast.parse(open(sut + "/scripts/cca_bench/suites/mock_faults.py", encoding="utf-8").read())
expected = None
for node in tree.body:
    if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "EXPECTED" for t in node.targets):
        expected = ast.literal_eval(node.value)
if fault == "rate429_declared_load":
    print("completed", "-")
elif expected and fault in expected:
    print("expected_rejection", expected[fault])
else:
    print("UNKNOWN", "-"); sys.exit(3)
PY
) || fail "fault=$FAULT 不在生产 EXPECTED/声明负载集(ast 静态解析)"

WORST_RUN="r-$(python3 -c "print('x'*10)")-t1-$(python3 -c "print('2'*14)")"
SOCK_LEN=$(python3 -c "print(len(('$OUT/runs/$WORST_RUN/l/fsm/server.sock').encode()))")
[[ "$SOCK_LEN" -lt 104 ]] || fail "OUT 会使 server.sock 达 ${SOCK_LEN}B>=104(生产 LaneConfig 必拒): $OUT -- 用更短 FC_OUT_BASE"

echo "[fault-once] fault=$FAULT(短码$SHORT) 预期status=$EXPECTED_STATUS 预期首因=$EXPECTED_KIND(生产EXPECTED映射)"
echo "[fault-once] case命令: $RUN_CMD"
echo "[fault-once] 控制目录(独立于OUT): $CTRL ; OUT(交真实入口,本脚本不预建): $OUT"
echo "[fault-once] 真实返回上界=发现${DIR_WAIT_S}+元数据${META_WAIT_S}+终态${TERM_WAIT_S}+收尾${STOP_WAIT_S}+侧车${SIDECAR_BOUND}+裕量60=${UPPER}s(按参数计算)"
echo "[fault-once] sock预检=${SOCK_LEN}B<104(按生产公式 len(encode))"
if (( PLAN_ONLY )); then echo "[fault-once] --plan 结束(零副作用)"; exit 0; fi

mkdir -p "$CTRL"                                   # 只建控制目录; OUT 留给真实入口自建
[[ ! -e "$OUT" ]] || fail "OUT 已存在拒绝覆盖: $OUT"
export OUT CTRL
nohup bash -c "$RUN_CMD" > "$CTRL/launch.log" 2>&1 &
LPID=$!

RUN_DIR=""
for i in $(seq 1 "$DIR_WAIT_S"); do
  RUN_DIR=$(ls -d "$OUT"/runs/r-* 2>/dev/null | head -1)
  [[ -n "$RUN_DIR" ]] && break
  if ! kill -0 "$LPID" 2>/dev/null; then wait "$LPID"; LRC=$?
    echo "[fault-once] launcher 早退(${i}s, exit=$LRC); 首错尾部: " >&2; tail -3 "$CTRL/launch.log" >&2
    [[ -e "$OUT" ]] && echo "[fault-once] 注: OUT 已被入口创建但无 runs/(受控拒绝路径)" >&2
    exit 4; fi
  sleep 1
done
[[ -n "$RUN_DIR" ]] || fail "${DIR_WAIT_S}s 无 run 目录(launcher 存活)--超界保首错, 不杀进程"

META=""
for i in $(seq 1 "$META_WAIT_S"); do
  META=$(python3 - "$RUN_DIR" 2>/dev/null <<'PY'
import json, sys
r = sys.argv[1]
lane = json.load(open(r + "/payloads/lane.json")); setup = json.load(open(r + "/l/setup.json"))
assert lane.get("server_url") and lane.get("root") and setup.get("workspace")
print(lane["server_url"], lane["root"], setup["workspace"])
PY
) && [[ -n "$META" ]] && break
  kill -0 "$LPID" 2>/dev/null || { wait "$LPID"; echo "[fault-once] launcher 早退于元数据等待" >&2; tail -3 "$CTRL/launch.log" >&2; exit 4; }
  sleep 1
done
[[ -n "$META" ]] || fail "${META_WAIT_S}s 元数据未齐--超界保首错, case 自带收尾"

OC_URL=$(echo "$META" | awk '{print $1}'); SESSION=$(echo "$META" | awk '{print $2}'); WORKSPACE=$(echo "$META" | awk '{print $3}')
python3 "$SIDE" --run-dir "$RUN_DIR" --owned "$RUN_DIR/l/owned-processes.jsonl" --watch-root "$RUN_DIR/l/logs" \
  --interval "$SIDECAR_INTERVAL" --max-samples "$SIDECAR_SAMPLES" --post-exit-s "$POST_EXIT_S" --tag "${FC_SIDECAR_TAG:-live}" \
  --oc-url "$OC_URL" --session "$SESSION" --directory "$WORKSPACE" \
  --out "$RUN_DIR/witness-sidecar.json" > "$CTRL/sidecar.log" 2>&1 &
SPID=$!

STATUS=""
sel_status() { python3 - "$OUT" "$SELECTOR" <<'PY'
import json, sys
try:
    cases = json.load(open(sys.argv[1] + "/case-status.json"))
except Exception:
    sys.exit(0)
hits = [c for c in cases if sys.argv[2] in (c.get("case_id") or "")]
if len(hits) == 1:
    print(hits[0].get("status") or "")
PY
}
for i in $(seq 1 "$TERM_WAIT_S"); do
  S=$(sel_status)
  [[ -n "$S" && "$S" != "planned" ]] && { STATUS="$S"; break; }
  kill -0 "$LPID" 2>/dev/null || { STATUS="launcher-exited"; break; }
  sleep 1
done
[[ -n "$STATUS" ]] || STATUS="deadline-exceeded"

if kill -0 "$LPID" 2>/dev/null; then
  # 组合缺陷修复点: launcher 活过收尾预算 -> 绝不 wait(无界消除), 记超界非绿返回
  echo "[fault-once] launcher(pid=$LPID) 活过收尾预算 ${STOP_WAIT_S}s: 不等待/不杀(本 run 生命周期归 case), 按未确认非绿返回" >&2
  LRC="alive-past-budget"
else
  wait "$LPID" 2>/dev/null; LRC=$?
fi
for i in $(seq 1 "$SIDECAR_BOUND"); do [[ -f "$RUN_DIR/witness-sidecar.json" ]] && ! kill -0 "$SPID" 2>/dev/null && break; sleep 1; done
kill -0 "$SPID" 2>/dev/null && echo "[fault-once] WARN 侧车 ${SIDECAR_BOUND}s 未完成--判读按缺证处理"

python3 "$OBS" --run-dir "$RUN_DIR" --sidecar "$RUN_DIR/witness-sidecar.json" > "$CTRL/p2-verdict.json" 2>/dev/null \
  || python3 "$OBS" --run-dir "$RUN_DIR" > "$CTRL/p2-verdict.json" 2>/dev/null || true

python3 "$REC" --run-dir "$RUN_DIR" --matrix-dir "$OUT" --ctrl-dir "$CTRL" --selector "$SELECTOR" --fault "$FAULT" \
  --sut "$SUT" --launcher-exit "$LRC" --status-observed "$STATUS" --out "$CTRL/reconcile.json"
RC=$?
[[ "$LRC" == "alive-past-budget" ]] && RC=6   # 超界未确认: 独立非绿码优先(首错/未确认已打印保留)
echo "[fault-once] final exit=$RC (0=reconciled green; 5=evidence-failed; 6=launcher-alive-past-budget; 2=env-refused; 4=early-exit)"
exit "$RC"
