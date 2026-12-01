#!/usr/bin/env bash
set -uo pipefail
source '/Users/ssyram/workspace/work-fv/c-code-verify/.pi/01a1e92d-d955-7243-865d-871702e1c484/rebase-x86-runtime-ready/prep/env.sh'
export LC_ALL=C
HERE='/Users/ssyram/workspace/ai-tools/mock-with-pi/playbook/integrations/ccv/replay-sha256'
RUN_ID="${CCV_UNION_RUN:-s2-union-canonical}"
# stdout 先落临时文件，lane 在 python 内自建输出目录，跑完再归位——避免 shell 预建文件与 lane 的非空拒绝冲突。
TMPLOG="$(mktemp "${TMPDIR:-/tmp}/ccv-union-run.XXXXXX")"
if python3 "$HERE/canonical_union.py" "$RUN_ID" V_DELIVER > "$TMPLOG" 2>&1; then
  rc=0
else
  rc=$?
fi
mkdir -p "$HERE/results/$RUN_ID"
mv "$TMPLOG" "$HERE/results/$RUN_ID/full-run.log"
printf '%s\n' "$rc" > "$HERE/results/$RUN_ID/full-run.exit"
cat "$HERE/results/$RUN_ID/full-run.log"
exit "$rc"
