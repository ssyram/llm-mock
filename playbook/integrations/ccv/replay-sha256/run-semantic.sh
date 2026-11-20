#!/usr/bin/env bash
set -uo pipefail
source '/Users/ssyram/workspace/work-fv/c-code-verify/.pi/01a1e92d-d955-7243-865d-871702e1c484/rebase-x86-runtime-ready/prep/env.sh'
export LC_ALL=C
HERE='/Users/ssyram/workspace/ai-tools/mock-with-pi/playbook/integrations/ccv/replay-sha256'
python3 "$HERE/sha_proofs.py" s2-sha2 > "$HERE/results/s2-sha2/semantic-run.log" 2>&1
rc=$?
printf '%s\n' "$rc" > "$HERE/results/s2-sha2/semantic-run.exit"
cat "$HERE/results/s2-sha2/semantic-run.log"
exit "$rc"
