#!/usr/bin/env bash
# wave-5829 batch runner: sequential, real exit codes, first failure stops the
# batch and marks remaining entries not-run. Default is dry-run (list only);
# --execute is required. Budgets are declared worst-case bounds and PRE-START
# checks only: no runner-level kill -- inside a case the product lifecycle
# deadline applies (fault wrapper owns its own TERM_WAIT bound and never kills
# the case), so an outer timeout(1) must never truncate a production case and
# orphan its processes. bash-3.2 compatible (no mapfile, no heredoc-in-procsub).
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MANIFEST="${WAVE_MANIFEST:-$HERE/wave-5829-batch1.json}"
OUT_BASE="${WAVE_OUT:-/tmp/oc-ev5829-batch1}"
EXECUTE=0
for arg in "$@"; do case "$arg" in
  --execute) EXECUTE=1 ;;
  -*) echo "wave-batch-runner: bad arg: $arg" >&2; exit 2 ;;
  *) echo "wave-batch-runner: positional args not accepted (manifest via WAVE_MANIFEST)" >&2; exit 2 ;;
esac; done
command -v python3 >/dev/null || { echo "wave-batch-runner: python3 required" >&2; exit 2; }
[[ -f "$MANIFEST" ]] || { echo "wave-batch-runner: manifest missing: $MANIFEST" >&2; exit 2; }
if [[ "$EXECUTE" == 1 && -d "$OUT_BASE" && -n "$(ls -A "$OUT_BASE" 2>/dev/null)" ]]; then
  echo "wave-batch-runner: OUT non-empty, refusing to overwrite/pollute: $OUT_BASE" >&2
  exit 2
fi
mkdir -p "$OUT_BASE"

LIST="$OUT_BASE/entries.tsv"
python3 - "$MANIFEST" > "$LIST" <<'PY'
import json, sys
for e in json.load(open(sys.argv[1]))["entries"]:
    print("\t".join((e["id"], str(e["budget_s"]), e["command"])))
PY
[[ -s "$LIST" ]] || { echo "wave-batch-runner: manifest yielded no entries" >&2; exit 2; }
TOTAL=$(wc -l < "$LIST" | tr -d ' ')

if [[ "$EXECUTE" != 1 ]]; then
  echo "[wave-batch-runner] DRY-RUN (zero execution): $TOTAL entries from $MANIFEST"
  while IFS=$'\t' read -r id budget command; do
    echo "  - $id (budget ${budget}s): $command"
  done < "$LIST"
  exit 0
fi

STATUS="$OUT_BASE/batch-status.jsonl"
: > "$STATUS"
OVERALL=0; RAN=0
while IFS=$'\t' read -r ID BUDGET CMD; do
  [[ -n "$ID" ]] || continue
  echo "[wave-batch-runner] === $ID (budget ${BUDGET}s) ==="
  START=$(date -u +%s)
  if bash -c "$CMD" > "$OUT_BASE/$ID.log" 2>&1; then CODE=0; else CODE=$?; fi
  END=$(date -u +%s)
  python3 -c "import json,sys;print(json.dumps({'id':sys.argv[1],'exit':int(sys.argv[2]),'wall_s':int(sys.argv[3]),'budget_s':int(sys.argv[4])}))" \
    "$ID" "$CODE" "$((END-START))" "$BUDGET" >> "$STATUS"
  RAN=$((RAN+1))
  if [[ "$CODE" != 0 ]]; then
    echo "[wave-batch-runner] $ID FAILED exit=$CODE -- first-failure stop; log: $OUT_BASE/$ID.log" >&2
    tail -5 "$OUT_BASE/$ID.log" >&2
    OVERALL=$CODE
    break
  fi
  echo "[wave-batch-runner] $ID PASS (wall $((END-START))s)"
done < "$LIST"
python3 - "$STATUS" "$RAN" "$TOTAL" "$OUT_BASE/batch-summary.json" <<'PY'
import json, sys
rows = [json.loads(line) for line in open(sys.argv[1]) if line.strip()]
summary = {"ran": rows, "ran_count": int(sys.argv[2]), "total": int(sys.argv[3]),
           "stopped_early": int(sys.argv[2]) < int(sys.argv[3]),
           "not_run_reason": "first-failure stop (see batch-status.jsonl)" if int(sys.argv[2]) < int(sys.argv[3]) else "none"}
open(sys.argv[4], "w").write(json.dumps(summary, indent=1) + "\n")
print(json.dumps(summary))
PY
echo "[wave-batch-runner] batch done overall=$OVERALL status=$STATUS summary=$OUT_BASE/batch-summary.json"
exit "$OVERALL"
