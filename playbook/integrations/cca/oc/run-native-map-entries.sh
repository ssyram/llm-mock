#!/usr/bin/env bash
# Run every native entry from ev-native-map.json at its precise pytest entry.
# cwd is the private SUT copy; each entry gets its own log under --out.
# --list only expands the entries (zero execution). Real-OC entries
# (main_recover) start their own isolated lanes; unit entries start none.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT="${NATIVE_MAP_OUT:-/tmp/oc-ev5829-batch1/native-map}"
SUT="${OC_MOCK_PRODUCT:-/tmp/oc-ev5829-sut/current-sut}"
[[ -f "$SUT/.version" ]] || { echo "run-native-map-entries: SUT missing: $SUT (run ev-sut-prepare.sh)" >&2; exit 2; }
mkdir -p "$OUT"
LIST="$OUT/entries.tsv"
python3 - "$HERE/ev-native-map.json" > "$LIST" <<'PY'
import json, sys
for entry in json.load(open(sys.argv[1]))["entries"]:
    command = " && ".join(c.replace("{sut}", ".") for c in entry["commands"])
    print(entry["id"] + "\t" + command)
PY
if [[ "${1:-}" == "--list" ]]; then
  echo "[native-map] $(( $(wc -l < "$LIST" | tr -d ' ') )) entries (zero execution):"
  while IFS=$'\t' read -r eid cmd; do echo "  - $eid: $cmd"; done < "$LIST"
  exit 0
fi
RC=0
while IFS=$'\t' read -r eid cmd; do
  [[ -n "$eid" ]] || continue
  echo "[native-map] === $eid ==="
  if (cd "$SUT" && eval "$cmd") > "$OUT/$eid.log" 2>&1; then
    echo "[native-map] $eid PASS"
  else
    code=$?
    echo "[native-map] $eid FAIL exit=$code (log: $OUT/$eid.log)" >&2
    tail -5 "$OUT/$eid.log" >&2
    RC=$code
    break
  fi
done < "$LIST"
exit $RC
