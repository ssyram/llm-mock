#!/usr/bin/env bash
set -uo pipefail
source '/Users/ssyram/workspace/work-fv/c-code-verify/.pi/01a1e92d-d955-7243-865d-871702e1c484/rebase-x86-runtime-ready/prep/env.sh'
export LC_ALL=C
HERE='/Users/ssyram/workspace/ai-tools/mock-with-pi/playbook/integrations/ccv/replay-sha256'
if python3 "$HERE/canonical_union.py" s2-union-canonical V_DELIVER > "$HERE/results/s2-union-canonical/full-run.log" 2>&1; then
  rc=0
else
  rc=$?
fi
printf '%s\n' "$rc" > "$HERE/results/s2-union-canonical/full-run.exit"
cat "$HERE/results/s2-union-canonical/full-run.log"
exit "$rc"
