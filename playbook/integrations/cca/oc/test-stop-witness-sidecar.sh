#!/usr/bin/env bash
# stop-witness-sidecar 功能测试：只用自建受控短命子进程与临时目录（自然退出，绝不 kill 外部进程）。
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SIDE="$HERE/stop-witness-sidecar.py"
OBS="$HERE/stop-chain-observer.py"
T=$(mktemp -d /tmp/oc-mock-sidecar-test.XXXXXX)
asserts=0; fails=0
check() { asserts=$((asserts+1)); if [[ "$2" == "$3" ]]; then echo "PASS $1"; else echo "FAIL $1: exp=[$2] act=[$3]"; fails=$((fails+1)); fi; }
lstart() { ps -o lstart= -p "$1" | awk '{$1=$1};1'; }
q() { python3 -c "import json,sys; d=json.load(open(sys.argv[1]));
try: print(eval(sys.argv[2]))
except SyntaxError: exec(sys.argv[2])" "$1" "$2"; }

# ---- S1 空闲但存活：静态日志 → alive、无退出区间、quiescent ----
sleep 5 & P1=$!
mkdir -p "$T/s1/l/logs"; printf 'static\n' > "$T/s1/l/logs/oc.out"
printf '{"name":"oc","pid":%s,"birth":"%s"}\n' "$P1" "$(lstart $P1)" > "$T/s1/l/owned-processes.jsonl"
python3 "$SIDE" --run-dir "$T/s1" --owned "$T/s1/l/owned-processes.jsonl" --watch-root "$T/s1/l/logs" \
  --interval 0.2 --max-samples 5 --tag fixture --out "$T/s1.json" >/dev/null
check "S1a-空闲存活无退出区间" "EMPTY" "$(q "$T/s1.json" "'HAS' if d['exit_intervals_ns_wall'] else 'EMPTY'")"
check "S1b-仍alive(last_alive非空,first_exit空)" "True" "$(q "$T/s1.json" "d['per_pid'][str($P1)]['last_alive_ns'] is not None and d['per_pid'][str($P1)]['first_confirmed_exit_ns'] is None")"
check "S1c-静态日志quiescent" "True" "$(q "$T/s1.json" "d['growth']['quiescent']")"

# ---- S2 自然退出：短命子进程采样窗内退出 → 退出区间 lo<hi ----
mkdir -p "$T/s2/l/logs"; printf 'x\n' > "$T/s2/l/logs/oc.out"
sh -c 'sleep 0.4' & P2=$!
printf '{"name":"oc","pid":%s,"birth":"%s"}\n' "$P2" "$(lstart $P2)" > "$T/s2/l/owned-processes.jsonl"
python3 "$SIDE" --run-dir "$T/s2" --owned "$T/s2/l/owned-processes.jsonl" --watch-root "$T/s2/l/logs" \
  --interval 0.2 --max-samples 12 --tag fixture --out "$T/s2.json" >/dev/null
wait $P2 2>/dev/null || true
check "S2a-退出区间存在" "True" "$(q "$T/s2.json" "bool(d['exit_intervals_ns_wall'])")"
check "S2b-区间lo<hi(非精确ns)" "True" "$(q "$T/s2.json" "iv=d['exit_intervals_ns_wall']; print(all(v[0] is not None and v[1] is not None and v[0]<v[1] for v in iv.values()))")"

# ---- S3 身份失配：伪造birth → mismatch，不判存活/退出 ----
sleep 3 & P3=$!
mkdir -p "$T/s3/l/logs"
printf '{"name":"oc","pid":%s,"birth":"FORGED BIRTH"}\n' "$P3" > "$T/s3/l/owned-processes.jsonl"
python3 "$SIDE" --run-dir "$T/s3" --owned "$T/s3/l/owned-processes.jsonl" \
  --interval 0.2 --max-samples 4 --tag fixture --out "$T/s3.json" >/dev/null
check "S3a-身份失配标记" "True" "$(q "$T/s3.json" "d['per_pid'][str($P3)]['identity_mismatch']")"
check "S3b-失配不判退出" "EMPTY" "$(q "$T/s3.json" "'HAS' if d['exit_intervals_ns_wall'] else 'EMPTY'")"
wait $P3 2>/dev/null || true

# ---- S4 增长窗：自建子进程逐步写日志 → delta>0 ----
mkdir -p "$T/s4/l/logs"
sh -c "printf a >> '$T/s4/l/logs/g.out'; sleep 0.3; printf bb >> '$T/s4/l/logs/g.out'; sleep 0.3" & P4=$!
printf '{"name":"oc","pid":%s,"birth":"%s"}\n' "$P4" "$(lstart $P4)" > "$T/s4/l/owned-processes.jsonl"
python3 "$SIDE" --run-dir "$T/s4" --owned "$T/s4/l/owned-processes.jsonl" --watch-root "$T/s4/l/logs" \
  --interval 0.25 --max-samples 6 --tag fixture --out "$T/s4.json" >/dev/null
wait $P4 2>/dev/null || true
check "S4-增长窗捕获delta>0" "True" "$(q "$T/s4.json" "d['growth']['bytes_delta'].get('g.out',0) > 0")"

# ---- S5 observer 读侧车真实格式（fixture 标记不冒充实跑）----
mkdir -p "$T/s5"
cat > "$T/s5/mock-ledger.jsonl" <<EOF
{"event": "request", "send_start_ns": 1000000000, "response_end_ns": 1001000000}
{"event": "fault", "kind": "fixture", "at_ns": 1002000000}
EOF
python3 -c "
import json
d = json.load(open('$T/s2.json')); d['run_dir'] = '$T/s5'
FREEZE = 1002000000
d['exit_intervals_ns_wall'] = {k: [FREEZE + 500000000, FREEZE + 1000000000] for k in d['exit_intervals_ns_wall']}
d['post_exit'] = {'observe_s': 2.0, 'all_exited_at_ns_wall': FREEZE + 1000000000,
                  'bytes_delta_after_exit': {'oc.out': 0}, 'quiescent_after_exit': True}
json.dump(d, open('$T/s5/sidecar.json','w'))"
python3 "$OBS" --run-dir "$T/s5" --sidecar "$T/s5/sidecar.json" --json "$T/s5-obs.json" >/dev/null
check "S5a-侧车退出区间→satisfied" "satisfied" "$(q "$T/s5-obs.json" "d['p2_verdict']")"
check "S5b-fixture资格标记" "fixture-only，不构成实跑资格" "$(q "$T/s5-obs.json" "d['p2_basis']['qualification']")"

# ---- S6 侧车不绑本 run → 拒绝 ----
python3 "$OBS" --run-dir "$T/s5" --sidecar "$T/s2.json" >/dev/null 2>&1 && RC=0 || RC=$?
check "S6-非绑定侧车拒绝" "1" "$RC"

# ---- S7 OC probe：成功后端点关闭 → last_success 保留不被后续失败覆盖；嵌套 state 形状可读 ----
SRV=$(mktemp -d "$T/srv.XXXX")
python3 - "$SRV" <<'PYSRV' &
import http.server, json, pathlib, sys, threading
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({"messages": [{"parts": [
            {"type": "tool", "state": {"status": "completed", "time": {"start": 1, "end": 1700000000123}}},
            {"type": "tool", "state": {"status": "running", "time": {"start": 5, "end": None}}}]}]}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def log_message(self, *a): pass
srv = http.server.HTTPServer(("127.0.0.1", 0), H)
pathlib.Path(sys.argv[1] + "/port").write_text(str(srv.server_port))
threading.Timer(0.7, srv.shutdown).start()
srv.serve_forever()
PYSRV
HTTPPID=$!
for i in $(seq 1 40); do [[ -f "$SRV/port" ]] && break; sleep 0.1; done
PORT=$(cat "$SRV/port")
sleep 4 & P7=$!
mkdir -p "$T/s7/l/logs"
printf '{"name":"oc","pid":%s,"birth":"%s"}\n' "$P7" "$(lstart $P7)" > "$T/s7/l/owned-processes.jsonl"
python3 "$SIDE" --run-dir "$T/s7" --owned "$T/s7/l/owned-processes.jsonl" --watch-root "$T/s7/l/logs" \
  --interval 0.15 --max-samples 24 --oc-url "http://127.0.0.1:$PORT" --session ses_fixture \
  --directory "$T/s7" --tag fixture --out "$T/s7.json" >/dev/null
wait $P7 2>/dev/null || true; wait $HTTPPID 2>/dev/null || true
check "S7a-嵌套state形状可读(completed end取到,running不计)" "1700000000123" "$(q "$T/s7.json" "d['oc_completed_parts']['last_tool_part_time']")"
check "S7b-端点关闭后失败不覆盖先前成功" "True" "$(q "$T/s7.json" "d['oc_completed_parts']['last_success']['time']==1700000000123 and d['oc_completed_parts']['last_error']['note']=='oc endpoint unreachable/shape unknown'")"
check "S7c-成功后note为None(不再报错)" "None" "$(q "$T/s7.json" "d['oc_completed_parts']['note']")"

rm -rf "$T"
echo "==== sidecar tests: asserts=$asserts fail=$fails ===="
[[ $fails -eq 0 ]]
