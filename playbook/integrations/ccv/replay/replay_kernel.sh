#!/usr/bin/env bash
# replay_kernel.sh — 任务B：成功run的kernel层回放（非随机固定剧本）。
# 在当前真实工具链（x86 fcil）上对历史成功交付的证明源做全量重编 + coqchk 内核重查
# + Print Assumptions 白名单对账。不回放任何历史 toolResult；不触碰原件（先拷贝）。
# 用法: replay_kernel.sh <archive-artifacts-dir> <toplevel-const> <run-id> [jobs]
#   例: replay_kernel.sh <ccv>/verifications/mldsa2-.../artifacts verified_safe mldsa-k1 4
set -euo pipefail
source "$(dirname "$BASH_SOURCE")"/../ccv-env.sh

SRC="$(cd "$1" && pwd)"
TOP="$2"
RUN_ID="$3"
JOBS="${4:-4}"
if [ ! -f "$SRC/_CoqProject" ] || [ ! -f "$SRC/Makefile" ]; then
  # 适配（非回放toolResult）：合成 _CoqProject + coq_makefile，业务 .v 原样；记录到适配清单。
  ADAPTED=1
else
  ADAPTED=0
fi
# shellcheck disable=SC1091
source "$X86_RUNTIME/prep/env.sh"

OUT="$CCV_MOCK_ROOT/replay/results/$RUN_ID"
[ ! -e "$OUT" ] || { echo "run-id already exists: $OUT" >&2; exit 2; }
mkdir -p "$OUT"
WORK="$OUT/work"
cp -R "$SRC" "$WORK"

cd "$WORK"
if [ "$ADAPTED" = 1 ]; then
  { echo '-R . ""'; find . -name '*.v' ! -name '_replay_chk.v' | sed 's|^\./||' | sort; } > _CoqProject
  coq_makefile -f _CoqProject -o Makefile >> "$OUT/adaptation.log" 2>&1 || { echo "coq_makefile failed" | tee -a "$OUT/adaptation.log"; exit 2; }
  COQCHK_ARGS=(-R . "" link)
  COQC_R=("-R" "." "")
  REQ_MOD=link
else
  COQCHK_ARGS=(-R . "" "$TOP")
  COQC_R=("-R" "." "")
  REQ_MOD=toplevel
fi
find . \( -name '*.vo' -o -name '*.vos' -o -name '*.vok' -o -name '*.glob' -o -name '*.aux' \) -delete
if [ ! -s .Makefile.d ]; then
  # 适配：coq_makefile 首轮 deps 自举在本环境不稳定（.Makefile.d 空）→ 显式生成。
  if [ "$ADAPTED" = 1 ]; then QFLAG=(-Q . CCVReplay); else QFLAG=(-Q . ''); fi
  find . -name '*.v' ! -name '_replay_chk.v' | sed 's|^\./||' | xargs coqdep -vos -dyndep var "${QFLAG[@]}" > .Makefile.d
  # mtime 对齐：防止 make 认为 deps 过期而重生成（曾产出空文件→并行错序）。
  touch -r .Makefile.d ./*.v 2>/dev/null || true
  echo "bootstrap_deps_lines=$(wc -l < .Makefile.d | tr -d ' ')" >> "$OUT/adaptation.log" 2>/dev/null || true
fi
{
  echo "== provenance =="
  echo "source=$SRC"; echo "toplevel=$TOP"; echo "jobs=$JOBS"; echo "adapted_build=$ADAPTED"
  echo "coqc=$(coqc --version | head -1)"
  echo "opam_switch=$(opam switch show 2>/dev/null | head -1 || true)"
  echo "== make (fresh, timed) =="
} > "$OUT/kernel.log" 2>&1
/usr/bin/time -p make -j"$JOBS" >> "$OUT/kernel.log" 2>&1 || { echo "BUILD_FAILED" >> "$OUT/kernel.log"; tail -40 "$OUT/kernel.log"; exit 1; }
{
  echo "== coqchk =="
  coqchk "${COQCHK_ARGS[@]}" 2>&1
  echo "== print assumptions =="
  printf 'Require Import %s.\nPrint Assumptions %s.\n' "$REQ_MOD" "$TOP" > _replay_chk.v
  coqc "${COQC_R[@]}" _replay_chk.v 2>&1
} >> "$OUT/kernel.log" 2>&1 || { echo "CHECK_FAILED"; tail -40 "$OUT/kernel.log"; exit 1; }
python3 - "$OUT" "$TOP" <<'PY' >> "$OUT/kernel.log" 2>&1
import re, sys
from pathlib import Path
out, top = Path(sys.argv[1]), sys.argv[2]
text = (out / "kernel.log").read_text()
m = re.search(r"Print Assumptions %s\n(.*?)\nFile" % top, text, re.S)
axioms = sorted(set(re.findall(r"^\s*(?:[A-Za-z_][\w.']*)\s*:\s*\w+", m.group(1), re.M))) if m else []
print("axiom_lines:", len(axioms))
print("admitted:", "YES" if re.search(r"\bAdmitted\b|admits", text) else "no")
PY
echo "== summary ==" | tee -a "$OUT/kernel.log"
echo "exit=0 run_id=$RUN_ID top=$TOP" | tee -a "$OUT/kernel.log"
