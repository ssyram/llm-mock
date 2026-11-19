#!/usr/bin/env bash
# P8 离线取证功能测试：fixture sqlite 按真实 schema 建库 → 执行真实 p8-parts-offline-recover.py 入口；
# 篡改守卫；真实证据离线复算（/tmp 原件存在时执行，否则显式 SKIP 不默绿）。不启任何产品/服务。
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
P8R="$HERE/p8-parts-offline-recover.py"
T=$(mktemp -d /tmp/oc-mock-p8test.XXXX)
asserts=0; fails=0; skips=0
check() { asserts=$((asserts+1)); if [[ "$2" == "$3" ]]; then echo "PASS $1"; else echo "FAIL $1: exp=[$2] act=[$3]"; fails=$((fails+1)); fi; }

# ---- F1 真实 schema fixture（DDL 取自离线副本 sqlite_master 实读）----
FD="$T/forensics"; mkdir -p "$FD/pristine"
python3 - "$FD/pristine/opencode.db" <<'PY'
import json, sqlite3, sys
con = sqlite3.connect(sys.argv[1])
con.executescript("""
CREATE TABLE `session` (`id` text PRIMARY KEY, `project_id` text NOT NULL, `workspace_id` text,
 `parent_id` text, `slug` text NOT NULL, `directory` text NOT NULL, `path` text, `title` text NOT NULL,
 `version` text NOT NULL, `share_url` text, `time_created` integer NOT NULL, `time_updated` integer NOT NULL);
CREATE TABLE `message` (`id` text PRIMARY KEY, `session_id` text NOT NULL, `time_created` integer NOT NULL,
 `time_updated` integer NOT NULL, `data` text NOT NULL);
CREATE TABLE `part` (`id` text PRIMARY KEY, `message_id` text NOT NULL, `session_id` text NOT NULL,
 `time_created` integer NOT NULL, `time_updated` integer NOT NULL, `data` text NOT NULL);
""")
con.execute("INSERT INTO session VALUES ('ses_fx1','prj',NULL,NULL,'s','/w',NULL,'fx','v',NULL,1,1)")
rows = [
 ("prt_a", 1000, {"type": "tool", "state": {"status": "completed", "time": {"start": 1700000000000, "end": 1700000000123}}}),
 ("prt_b", 2000, {"type": "tool", "state": {"status": "running", "time": {"start": 1700000005000, "end": None}}}),
 ("prt_c", 3000, {"type": "tool", "state": {"status": "completed", "time": {"start": 1700000002000, "end": 1700000002456}}}),
 ("prt_d", 4000, {"type": "text", "text": "hi"}),
 ("prt_e", 5000, {"type": "tool", "state": "completed", "time": 1700000000777}),
]
for pid, tu, data in rows:
    con.execute("INSERT INTO part VALUES (?,?,?,?,?,?)", (pid, "msg_fx", "ses_fx1", tu, tu, json.dumps(data)))
con.commit(); con.close()
PY
python3 "$P8R" --forensics-dir "$FD" --out "$T/f1.json" >/dev/null 2>&1
check "F1a-真实入口解析fixture退出0" 0 "$?"
check "F1b-最后completed tool part(嵌套end最大)" "1700000002456" "$(python3 -c "import json;print(json.load(open('$T/f1.json'))['sessions']['ses_fx1']['last_completed_tool_part']['time_end_ms'])")"
check "F1c-计数: completed3(含扁平1)/running1/text1" "True" "$(python3 -c "
import json; s=json.load(open('$T/f1.json'))['sessions']['ses_fx1']['by_type_status']
print(s.get('tool/completed')==3 and s.get('tool/running')==1 and s.get('text/None')==1)")"
check "F1d-离线标记+不宣称实时HTTP" "True" "$(python3 -c "
import json; d=json.load(open('$T/f1.json'))
print(d['offline_recovery'] is True and '离线' in ''.join(d['notes']))")"

# ---- F2 篡改守卫：provenance 记录后改 pristine → 拒绝 ----
python3 - "$FD" <<'PY'
import hashlib, json, sys
from pathlib import Path
fd = Path(sys.argv[1])
f = fd / "pristine/opencode.db"
doc = {"files": {"opencode.db": {"sha256": hashlib.sha256(f.read_bytes()).hexdigest()}}, "source": {"x": 1}}
(fd / "provenance.json").write_text(json.dumps(doc))
PY
printf 'tamper' >> "$FD/pristine/opencode.db"
python3 "$P8R" --forensics-dir "$FD" --out "$T/f2.json" >/dev/null 2>&1
check "F2-pristine与provenance不符拒绝exit2" 2 "$?"

# ---- F3 真实证据离线复算（守卫式；/tmp 易失则显式 SKIP）----
RUN=/tmp/oc-mock-ft/fur-161209/runs/r-cd3858320d-t1-261114001210
CTRL=/tmp/oc-mock-ft-ctrl/fur-161209
if [[ -d "$RUN" && -d "$CTRL" ]]; then
  bash "$HERE/offline-recompute-fur161209.sh" "$T/f3-ev.json" "$T/f3-rec.json" "$T/f3-p8.json" >/dev/null 2>&1
  check "F3a-真实证据复算绿exit0" 0 "$?"
  check "F3b-raw原件复算前后不变" "True" "$(python3 -c "import json;print(json.load(open('$T/f3-ev.json'))['raw_unchanged'])")"
  check "F3c-真实P8恢复出completed parts(>0)" "True" "$(python3 -c "
import json; s=json.load(open('$T/f3-p8.json'))['sessions']
print(sum(v['completed_tool_parts'] for v in s.values()) > 0)")"
else
  skips=$((skips+1)); echo "SKIP F3: /tmp 原始证据已清理(易失), 不默绿"
fi

rm -rf "$T"
echo "==== offline-forensics tests: asserts=$asserts fail=$fails skip=$skips ===="
[[ $fails -eq 0 ]]
