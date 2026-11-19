#!/usr/bin/env bash
# stop-chain-observer 契约版功能测试：合成 fixture（含“进程活着但空闲”最小反例）+ 真实 a2/g1 只读复算。
# 不启动产品/OC/FSM，不触碰任何真实进程。
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OBS="$HERE/stop-chain-observer.py"
T=$(mktemp -d /tmp/oc-mock-obs-test.XXXXXX)
asserts=0; fails=0
check() { asserts=$((asserts+1)); if [[ "$2" == "$3" ]]; then echo "PASS $1"; else echo "FAIL $1: exp=[$2] act=[$3]"; fails=$((fails+1)); fi; }

# ---- fixture1：冻结后仍有 1 个请求（实际反例） ----
mkdir -p "$T/fix1/l/logs"
FREEZE=1794576300000000000
cat > "$T/fix1/mock-ledger.jsonl" <<EOF
{"event": "request", "send_start_ns": 1794576290000000000, "response_end_ns": 1794576290100000000}
{"event": "fault", "kind": "demo_fault", "at_ns": $FREEZE}
{"event": "request", "send_start_ns": 1794576346900000000, "response_end_ns": 1794576346910000000}
EOF
printf 'lane log line\n' > "$T/fix1/l/logs/oc.out"
touch -t 202611132125.00 "$T/fix1/l/logs/oc.out"   # 本地(=UTC) 21:25 → 早于最后请求 21:39
printf '{"status": "failed", "owned_processes_stopped": ["LaneStopper"], "counts": {"stop_latency_s": 3.2}}' > "$T/fix1/terminal-receipt.json"
python3 "$OBS" --run-dir "$T/fix1" --watch 1 --json "$T/fix1.json" >/dev/null

check "F1-freeze_at" "$FREEZE" "$(python3 -c "import json;print(json.load(open('$T/fix1.json'))['stop_action']['freeze_at_ns_wall'])")"
check "F2-post_freeze_requests=1" "1" "$(python3 -c "import json;print(json.load(open('$T/fix1.json'))['post_freeze_requests'])")"
check "F3-event_count.requests=2" "2" "$(python3 -c "import json;print(json.load(open('$T/fix1.json'))['event_count']['requests'])")"
check "F4-代理字段last_observed_activity=最后请求end" "1794576346910000000" "$(python3 -c "import json;print(json.load(open('$T/fix1.json'))['last_observed_activity']['last_observed_activity_ns_wall'])")"
check "F5-增长静止独立观测=quiescent" "True" "$(python3 -c "import json;print(json.load(open('$T/fix1.json'))['growth_observation']['quiescent'])")"
check "F6-P2=inconclusive(无退出witness)+P1诊断单列" "inconclusive 1" "$(python3 -c "import json;d=json.load(open('$T/fix1.json'));print(d['p2_verdict'], d['p1_diagnostic']['post_freeze_requests'])")"
check "F7-collector耗时独立单列3.2" "3.2" "$(python3 -c "import json;print(json.load(open('$T/fix1.json'))['stop_action']['collector_cleanup_stop_latency_s'])")"
check "F8-缺项具名oc_process_exit_ns" "True" "$(python3 -c "import json;d=json.load(open('$T/fix1.json'));print(any('oc_process_exit_ns' in s for s in d['unobservable']))")"

# ---- fixture2 最小反例：进程活着但空闲（post_freeze=0、日志静止、无退出witness）→ 必须 inconclusive 不得 satisfied ----
mkdir -p "$T/fix2/l/logs"
cat > "$T/fix2/mock-ledger.jsonl" <<EOF
{"event": "request", "send_start_ns": 1794576290000000000, "response_end_ns": 1794576290100000000}
{"event": "fault", "kind": "demo_fault", "at_ns": $FREEZE}
EOF
printf 'idle proc log\n' > "$T/fix2/l/logs/oc.out"
printf '{"status": "failed", "owned_processes_stopped": ["LaneStopper"]}' > "$T/fix2/terminal-receipt.json"
python3 "$OBS" --run-dir "$T/fix2" --watch 1 --json "$T/fix2.json" >/dev/null
check "F9-空闲无退出witness=inconclusive" "inconclusive" "$(python3 -c "import json;print(json.load(open('$T/fix2.json'))['p2_verdict'])")"
check "F10-空闲场景绝不satisfied" "False" "$(python3 -c "import json;print(json.load(open('$T/fix2.json'))['p2_verdict']=='satisfied')")"
check "F11-exit_witness缺省null" "None" "$(python3 -c "import json;print(json.load(open('$T/fix2.json'))['exit_witness']['oc_process_exit_ns_wall'])")"

# ---- fixture3 协调者精确负例：仅 ledger 两行，无 receipt/无 l/logs/watch=0 → unobserved 且非 satisfied ----
mkdir -p "$T/fix3"
cat > "$T/fix3/mock-ledger.jsonl" <<'EOF'
{"event": "request", "send_start_ns": 1000000000, "response_end_ns": 1001000000}
{"event": "fault", "kind": "fixture", "at_ns": 1002000000}
EOF
python3 "$OBS" --run-dir "$T/fix3" --json "$T/fix3.json" >/dev/null
check "F12-协调者负例=unobserved" "unobserved" "$(python3 -c "import json;print(json.load(open('$T/fix3.json'))['p2_verdict'])")"
check "F12b-该例绝不satisfied" "False" "$(python3 -c "import json;print(json.load(open('$T/fix3.json'))['p2_verdict']=='satisfied')")"
check "F12c-该例owned_stop/growth均null" "None None" "$(python3 -c "import json;d=json.load(open('$T/fix3.json'));print(d['stop_action']['owned_stop_completed_names'], d['growth_observation']['bytes_delta_per_log'])")"

# ---- fixture4 仅静态日志（无 receipt）：字节不变不得正证停止 → inconclusive 非 satisfied ----
mkdir -p "$T/fix4/l/logs"
cat > "$T/fix4/mock-ledger.jsonl" <<'EOF'
{"event": "request", "send_start_ns": 1000000000, "response_end_ns": 1001000000}
{"event": "fault", "kind": "fixture", "at_ns": 1002000000}
EOF
printf 'static log\n' > "$T/fix4/l/logs/oc.out"
python3 "$OBS" --run-dir "$T/fix4" --watch 1 --json "$T/fix4.json" >/dev/null
check "F13-仅静态日志=inconclusive非satisfied" "inconclusive False" "$(python3 -c "import json;d=json.load(open('$T/fix4.json'));print(d['p2_verdict'], d['p2_verdict']=='satisfied')")"

# ---- 真实数据只读复算：a2(真实冻结run) / g1(正向) ----
A2=/tmp/oc-mock-pb-matrix/runs/r-38f0babb4f-t1-261113212526
G1=/tmp/oc-mock-pb-matrix-old/runs/r-f93a59c8fb-t1-261113213519
if [[ -d "$A2" ]]; then
  python3 "$OBS" --run-dir "$A2" --watch 1 --json "$T/a2.json" >/dev/null
  check "R1-a2无退出witness=inconclusive+P1诊断1(轨迹保留)" "inconclusive 1" "$(python3 -c "import json;d=json.load(open('$T/a2.json'));print(d['p2_verdict'], d['p1_diagnostic']['post_freeze_requests'])")"
  cp "$T/a2.json" "$HERE/evidence/stop-chain-a2.json"
else
  check "R1-a2现场目录在位" "present" "absent"
fi
if [[ -d "$G1" ]]; then
  python3 "$OBS" --run-dir "$G1" --json "$T/g1.json" >/dev/null
  check "R2-g1正向无fault=not_applicable" "not_applicable" "$(python3 -c "import json;print(json.load(open('$T/g1.json'))['p2_verdict'])")"
  cp "$T/g1.json" "$HERE/evidence/stop-chain-g1.json"
else
  check "R2-g1现场目录在位" "present" "absent"
fi

rm -rf "$T"
echo "==== observer contract tests: asserts=$asserts fail=$fails ===="
[[ $fails -eq 0 ]]
