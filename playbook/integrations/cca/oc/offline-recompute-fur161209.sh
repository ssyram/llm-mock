#!/usr/bin/env bash
# fur-161209 原证据离线复算（可重跑幂等）：raw 原件只读；产物只写包内 evidence；不启任何产品/服务。
# 外层历史 exit5 是既成事实(保留在原件/信件记录)，本脚本产物是独立的离线复算证据，不覆盖 raw。
# 用法: offline-recompute-fur161209.sh [ev_out] [reconcile_out] [p8_out]
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUN=/tmp/oc-mock-ft/fur-161209/runs/r-cd3858320d-t1-261114001210
CTRL=/tmp/oc-mock-ft-ctrl/fur-161209
SUT="${OC_MOCK_PRODUCT_OVERRIDE:-/tmp/oc-mock-sut-new/current-sut}"
OCD="$RUN/l/xdg/data/opencode"
FD="$HERE/evidence/p8-forensics-r-cd3858320d"
EV="${1:-$HERE/evidence/offline-recompute-fur-161209.json}"
REC_OUT="${2:-$HERE/evidence/reconcile-fur-161209-offline.json}"
P8_OUT="${3:-$FD/recovered-parts.json}"
[[ -d "$RUN" && -d "$CTRL" ]] || { echo "[recompute] raw 原证据缺失($RUN / $CTRL) -- /tmp 易失, 如实退出3"; exit 3; }

hashes() {
  for f in "$RUN/result.json" "$RUN/terminal-receipt.json" "$RUN/case-status.json" \
           "$RUN/witness-sidecar.json" "$RUN/mock-ledger.jsonl" \
           "$CTRL/launch.log" "$CTRL/p2-verdict.json" "$CTRL/sidecar.log" \
           "$OCD/opencode.db" "$OCD/opencode.db-wal" "$OCD/opencode.db-shm"; do
    [[ -f "$f" ]] && shasum -a 256 "$f"
  done
}

if [[ ! -f "$FD/provenance.json" ]]; then
  python3 - "$FD" "$OCD" "$RUN" <<'PY'
import hashlib, json, sys, time
from pathlib import Path
fd, ocd, run = sys.argv[1:4]
files = {}
for name in ("opencode.db", "opencode.db-wal", "opencode.db-shm"):
    src = Path(ocd) / name
    if not src.is_file():
        continue
    files[name] = {"bytes": src.stat().st_size, "sha256": hashlib.sha256(src.read_bytes()).hexdigest(),
                   "source_mtime": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(src.stat().st_mtime))}
doc = {"source": {"run_dir": run, "db_source_dir": ocd,
                  "stopped_basis": "witness-sidecar.json 三PID出生匹配全部确认退出+post_exit静止; 原库从未被sqlite打开",
                  "copy_method": "cp -p 字节复制(本线取证); 副本hash与原件逐字节一致"},
       "files": files,
       "copied_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
       "clock_domains": {"db_int_times": "OC 原生 epoch 毫秒(UTC wall)",
                         "witness_sidecar": "wall_ns(time.time_ns 采样)",
                         "receipt_durations": "monotonic_ns(仅内部时长)"},
       "offline_only": True, "http_realtime_claim": False}
Path(fd).mkdir(parents=True, exist_ok=True)
Path(fd + "/provenance.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
print("[recompute] provenance.json 已生成")
PY
fi

BEFORE=$(hashes)
python3 "$HERE/fault-case-reconcile.py" --run-dir "$RUN" --ctrl-dir "$CTRL" \
  --selector "mock-0.low-low.fsm_unexpected_reject:v32" --fault fsm_unexpected_reject --sut "$SUT" \
  --launcher-exit 1 \
  --launcher-exit-basis "协调者信件1794593055466402000记录launcher_exit1; 产品契约 run-matrix: 0 iff all_done(scripts/cca_bench.py)" \
  --status-observed offline-recompute --out "$REC_OUT" >/dev/null 2>&1
RRC=$?
python3 "$HERE/p8-parts-offline-recover.py" --forensics-dir "$FD" --verify-source "$OCD" \
  --out "$P8_OUT" >/dev/null 2>&1
PRC=$?
AFTER=$(hashes)
RAW_UNCHANGED=1; [[ "$BEFORE" == "$AFTER" ]] && RAW_UNCHANGED=0   # 0=未变(好)
RC=$RRC
[[ $PRC -ne 0 ]] && RC=5
if [[ $RAW_UNCHANGED -ne 0 ]]; then echo "[recompute] FATAL: raw 原件在复算期间被改动"; RC=5; fi
python3 - "$EV" "$RRC" "$PRC" "$RAW_UNCHANGED" "$REC_OUT" "$P8_OUT" <<PY
import json, sys
from pathlib import Path
ev, rrc, prc, rawok, rec_out, p8_out = sys.argv[1:7]
rec = json.loads(Path(rec_out).read_text(encoding="utf-8"))
p8 = json.loads(Path(p8_out).read_text(encoding="utf-8")) if Path(p8_out).is_file() else {"error": "p8 output missing"}
doc = {"offline_recompute": True,
       "reconcile": {"exit": int(rrc), "green": rec.get("green"),
                     "selected_case": rec.get("summary", {}).get("selected_case"),
                     "result_mock": rec.get("summary", {}).get("result_mock"),
                     "launcher": rec.get("summary", {}).get("launcher"),
                     "problems": rec.get("problems")},
       "p8_offline": {"exit": int(prc),
                      "sessions": {k: {"completed_tool_parts": v.get("completed_tool_parts"),
                                       "last_completed_tool_part": v.get("last_completed_tool_part"),
                                       "by_type_status": v.get("by_type_status")} for k, v in (p8.get("sessions") or {}).items()},
                      "error": p8.get("error")},
       "raw_unchanged": int(rawok) == 0,
       "original_outer_exit5": "历史事实保留(协调者信件/原件); 本文件是独立离线复算产物, 不改写任何 raw",
       "artifacts": {"reconcile_json": rec_out, "p8_json": p8_out,
                     "forensics_pristine": "$FD/pristine", "provenance": "$FD/provenance.json"}}
Path(ev).parent.mkdir(parents=True, exist_ok=True)
Path(ev).write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"[recompute] reconcile_exit={rrc} p8_exit={prc} raw_unchanged={rawok == '0'} -> {ev}")
PY
exit "$RC"
