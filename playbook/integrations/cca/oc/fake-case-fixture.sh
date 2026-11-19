#!/usr/bin/env bash
# 受控 fixture：模拟 case 运行器产物生命周期（绝不启动真实 OC/FSM/产品；只用自有短命子进程）。
# 形状对齐真实 fur-161209 证据: case-status 为多数组(所选非首项), result.mock.* 为故障真实字段,
# expected_rejection 的 receipt.first_fault=null, launch.log 带 bench_matrix_done 行。
# 用法: fake-case-fixture.sh <mode> <out>
#   mode∈normal|early-exit|delayed-meta|corrupt-receipt|wrong-fault|missing-field|duplicate-case|
#        exit1-legal|exit1-illegal|no-terminal|hang
set -uo pipefail
MODE="$1"; OUT="$2"
RUN="$OUT/runs/r-fixture-t1"
SELECTOR="mock-0.low-low.fsm_unexpected_reject:v32"
CASE_ID="mock:${SELECTOR}-k17-low-low-s1:s1:t1"
case "$MODE" in
  early-exit) echo "fixture: boom（早退无 run 目录）" >&2; exit 9 ;;
esac
mkdir -p "$RUN/payloads" "$RUN/l/logs" "$RUN/l"
printf 'x\n' > "$RUN/l/logs/oc.out"
case "$MODE" in
  delayed-meta) sleep 6 ;;
esac
python3 -c "
import json
json.dump({'server_url':'http://127.0.0.1:65530','root':'ses_fixture'}, open('$RUN/payloads/lane.json','w'))
json.dump({'workspace':'$RUN/l/w'}, open('$RUN/l/setup.json','w'))"
# 自有短命子进程：供 owned 账与侧车真实身份核验/退出区间
sleep 4 & P=$!
printf '{"name":"oc","pid":%s,"birth":"%s"}\n' "$P" "$(ps -o lstart= -p $P | awk '{$1=$1};1')" > "$RUN/l/owned-processes.jsonl"
wait $P 2>/dev/null || true
NOW=$(python3 -c "import time;print(time.time_ns())")
FAULT_AT=$(( NOW - 2000000000 ))
case "$MODE" in
  wrong-fault)  KIND="duplicate_tool_result" ;;   # 与 EXPECTED[fsm_unexpected_reject] 不符
  missing-field) KIND_ABSENT=1 ;;
  *)             KIND="expected_success_rejected" ;;
esac
cat > "$RUN/mock-ledger.jsonl" <<EOF
{"event": "request", "send_start_ns": 1000000000, "response_end_ns": 1001000000}
{"event": "request", "send_start_ns": 1002000000, "response_end_ns": 1003000000}
{"event": "fault", "kind": "fsm_unexpected_reject", "at_ns": $FAULT_AT}
EOF
SEL_STATUS="expected_rejection"
[[ "$MODE" == "exit1-illegal" ]] && SEL_STATUS="failed"
case "$MODE" in
  corrupt-receipt) printf '{"status": "expected_rejec' > "$RUN/terminal-receipt.json" ;;
  *)
    python3 -c "
import json
json.dump({'status':'$SEL_STATUS','exit_code':0,'first_fault':None,'cleanup_error':None,
           'owned_processes_stopped':['LaneStopper'],'unconfirmed_processes':[]},
          open('$RUN/terminal-receipt.json','w'))" ;;
esac
python3 -c "
import json
mock = {'level':'mock-0','fault_scenario':'fsm_unexpected_reject','injection':
        {'scenario':'fsm_unexpected_reject','at_ns':$FAULT_AT,'detail':'fixture: w2 draft writes withheld'}}
$([[ "${KIND_ABSENT:-0}" == 1 ]] || echo "mock['fault_kind']='$KIND'")
json.dump({'case_id':'$CASE_ID','case_key':'fixturekey','status':'$SEL_STATUS','exit_code':0,
           'first_fault':None,'mock':mock,'counts':{'rate429':0}},
          open('$RUN/result.json','w'))"
# case-status 数组: 所选在第3项(index 2), 非首项; duplicate-case 模式再加一条同 selector 命中
python3 -c "
import json
arr = [{'case_id':'mock:mock-0.low-low:v32-k17-low-low-s1:s1:t1','status':'planned'},
       {'case_id':'mock:mock-0.low-low.duplicate_tool_result:v32-k17-low-low-s1:s1:t1','status':'planned'},
       {'case_id':'$CASE_ID','status':'$SEL_STATUS','wall_s':1.0}]
if '$MODE' == 'duplicate-case':
    arr.append({'case_id':'$CASE_ID-retry','status':'planned'})
json.dump(arr, open('$OUT/case-status.json','w'))"
case "$MODE" in
  no-terminal) rm -f "$OUT/case-status.json" ;;
  hang) echo $$ > "$OUT/fixture.pid"; echo "fixture hang: pid=$$ 保活300s（供父脚本超界返回测试；由测试自行清理）" >&2
        sleep 300 ;;
esac
# launcher 语义: bench_matrix_done 行(进真实 launch.log); exit1-legal=部分profile合法, exit1-illegal=case失败
TALLY_STATUS="$SEL_STATUS"
python3 -c "
import json
print(json.dumps({'case': 3, 'of': 14, 'case_id': '$CASE_ID'}))
print(json.dumps({'case_id': '$CASE_ID', 'status': '$SEL_STATUS', 'wall_s': 1.0}))
print(json.dumps({'bench_matrix_done': {'profile': 'light', 'tally': {'$TALLY_STATUS': 1},
                                        'all_done': False, 'summary': '$OUT/summary.md'}}))"
case "$MODE" in
  exit1-legal|exit1-illegal) exit 1 ;;
esac
exit 0
