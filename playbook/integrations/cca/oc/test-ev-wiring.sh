#!/usr/bin/env bash
# No-model wiring tests for the EV chain: they actually consume ev_fixture_gen,
# ev_anchor_map, result_ref_verify, ev-sut-prepare, the scenario imports, the
# runners' guards, the production init entry (CCA_RESIDENT_REQUIRED=0, no
# service/OC/FSM start) for EV3 sizing, ev-native-map and the batch manifest.
# Zero product daemons start here; the real-OC lanes remain window-gated.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY=/opt/homebrew/bin/python3.11
TMP="$(mktemp -d /tmp/oc-evw-XXXXXX)"
SUT_DST=/tmp/oc-ev5829-sut
PASS=0; FAIL=0
ok()   { PASS=$((PASS+1)); echo "PASS: $1"; }
bad()  { FAIL=$((FAIL+1)); echo "FAIL: $1 -- $2" >&2; }
check(){ if [[ "$1" == "$2" ]]; then ok "$3"; else bad "$3" "got='$1' want='$2'"; fi; }
die()  { echo "test-ev-wiring: $*" >&2; exit 2; }
[[ -x "$PY" ]] || die "python3.11 missing: $PY"
# 外部冻结 5829 源是显式输入（T4a/T4b 实调 ev-sut-prepare）：缺即拒，不跳过不降级。
: "${EV_SUT_SRC:?需 EV_SUT_SRC（冻结 5829 源 home，含 source-manifest.json）}"
: "${EV_SUT_GIT_DIR:?需 EV_SUT_GIT_DIR（外部 CCA 产品 git 目录，ev1 基线 gitfile 用）}"

# T1 fixture determinism
A=$("$PY" "$HERE/ev_fixture_gen.py" --kind ev1 --out "$TMP/f1" | "$PY" -c 'import json,sys;print(json.load(sys.stdin)["sha256"])')
B=$("$PY" "$HERE/ev_fixture_gen.py" --kind ev1 --out "$TMP/f2" | "$PY" -c 'import json,sys;print(json.load(sys.stdin)["sha256"])')
check "$A" "$B" "T1a ev1 fixture deterministic"
C=$("$PY" "$HERE/ev_fixture_gen.py" --kind chain --functions 9 --out "$TMP/f3" | "$PY" -c 'import json,sys;print(json.load(sys.stdin)["functions"])')
check "$C" "9" "T1b chain fixture function count"
grep -q "int f8(" "$TMP/f3/input.c" && ok "T1c chain file content" || bad "T1c" "f8 missing"

# T2 anchor mapping
"$PY" - "$TMP/init-good.json" <<'PY'
import json, sys
nodes = [{"id": f"n{i}", "kind": "function", "name": f"fn{i}", "file": "input.c", "line": i + 1} for i in range(7)]
nodes.append({"id": "n7", "kind": "file"})
json.dump({"nodes": nodes}, open(sys.argv[1], "w"))
PY
"$PY" "$HERE/ev_anchor_map.py" --input "$TMP/init-good.json" --out "$TMP/roles.json"
check "$("$PY" -c 'import json;print(json.load(open("'"$TMP"'/roles.json"))["S"][0])')" "n0" "T2a S=anchor-first"
check "$("$PY" -c 'import json;print(len(json.load(open("'"$TMP"'/roles.json"))["B"]))')" "2" "T2b B=last2"
"$PY" - "$TMP/init-short.json" <<'PY'
import json, sys
json.dump({"nodes": [{"id": f"n{i}", "kind": "function", "file": "input.c", "line": i} for i in range(5)]}, open(sys.argv[1], "w"))
PY
"$PY" "$HERE/ev_anchor_map.py" --input "$TMP/init-short.json" >/dev/null 2>&1 && bad "T2c <7 nodes refused" "exit 0" || ok "T2c <7 nodes refused"
"$PY" - "$TMP/init-dup.json" <<'PY'
import json, sys
json.dump({"nodes": [{"id": f"n{i}", "kind": "function", "name": f"fn{i}", "file": "input.c", "line": 1} for i in range(7)]}, open(sys.argv[1], "w"))
PY
"$PY" "$HERE/ev_anchor_map.py" --input "$TMP/init-dup.json" >/dev/null 2>&1 && bad "T2d duplicate anchors refused" "exit 0" || ok "T2d duplicate anchors refused"
echo '{"result_ref":{"path":"x","sha256":"y","bytes":1}}' > "$TMP/env.json"
"$PY" "$HERE/ev_anchor_map.py" --input "$TMP/env.json" >/dev/null 2>&1 && bad "T2e envelope input refused" "exit 0" || ok "T2e envelope input refused"

# T3 result_ref_verify
printf 'x%.0s' $(seq 1 300) > "$TMP/page.bin"
SHA=$(shasum -a 256 "$TMP/page.bin" | awk '{print $1}')
"$PY" - "$TMP/envl.json" "$SHA" "$TMP/page.bin" <<'PY'
import json, sys
json.dump({"command": "init", "revision": 2, "replayed": False,
           "result_ref": {"path": sys.argv[3], "sha256": sys.argv[2], "bytes": 300},
           "summary": {}}, open(sys.argv[1], "w"))
PY
"$PY" "$HERE/result_ref_verify.py" --envelope "$TMP/envl.json" >/dev/null 2>&1; check "$?" "0" "T3a verifier green on intact page"
"$PY" "$HERE/result_ref_verify.py" --path "$TMP/page.bin" --sha256 "deadbeef" --bytes 300 >/dev/null 2>&1; check "$?" "2" "T3b sha mismatch = hard error 2"
"$PY" "$HERE/result_ref_verify.py" --path "$TMP/page.bin" --sha256 "$SHA" --bytes 299 >/dev/null 2>&1; check "$?" "2" "T3c bytes mismatch = hard error 2"
"$PY" "$HERE/result_ref_verify.py" --path "$TMP/absent.bin" --sha256 "$SHA" >/dev/null 2>&1; check "$?" "2" "T3d missing file = hard error 2"
"$PY" "$HERE/result_ref_verify.py" --path "$TMP/page.bin" >/dev/null 2>&1; check "$?" "2" "T3e direct mode requires sha256"

# T4 SUT private copy
bash "$HERE/ev-sut-prepare.sh" > "$TMP/prepare.log" 2>&1; check "$?" "0" "T4a ev-sut-prepare builds/verifies copy"
bash "$HERE/ev-sut-prepare.sh" > "$TMP/prepare2.log" 2>&1; check "$?" "0" "T4b idempotent re-verify"
check "$(cat "$SUT_DST/current-sut/.version")" "2026.11.13-1" "T4c copy .version bound to 5829"
check "$(shasum -a 256 "$SUT_DST/source-manifest.json" | awk '{print $1}')" "0d678af686d2994388a7b9428dea7145ea1576d0984564c880f4d35c4cd34218" "T4d copy manifest sha"

# T5 scenario imports (no product start)
OC_MOCK_PRODUCT="$SUT_DST/current-sut" "$PY" - "$HERE" > "$TMP/import.log" 2>&1 <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
from ev1_merge_kill_scenario import Ev1Scenario
from ev3_pageref_scenario import Ev3Scenario
s1, s3 = Ev1Scenario(), Ev3Scenario()
assert s1.order == "A-first" and s1.replay_before_kill is False
assert "CCA_EV1_VERIFY" in s1.done and "CCA_EV3_START" in s3.done
print("imports-ok")
PY
check "$?" "0" "T5 scenario imports + label events (log: $TMP/import.log)"

# T6 runner guards
mkdir -p "$TMP/ctrl-exists"
"$PY" "$HERE/ev1_lane_run.py" --ctrl "$TMP/ctrl-exists" >/dev/null 2>&1; check "$?" "2" "T6a ev1 refuses existing ctrl"
"$PY" "$HERE/ev3_lane_run.py" --ctrl "$TMP/ctrl-exists" >/dev/null 2>&1; check "$?" "2" "T6b ev3 refuses existing ctrl"
mkdir -p "$TMP/fake-sut/current-sut"; echo "1999.01.01-0" > "$TMP/fake-sut/current-sut/.version"; echo "{}" > "$TMP/fake-sut/source-manifest.json"
"$PY" "$HERE/ev1_lane_run.py" --sut "$TMP/fake-sut/current-sut" --ctrl "$TMP/never1" >/dev/null 2>&1; check "$?" "2" "T6c wrong .version refused"
"$PY" "$HERE/ev1_lane_run.py" --sut a --sut b --ctrl "$TMP/never2" >/dev/null 2>&1; check "$?" "2" "T6d duplicate flag refused"

# T7 EV3 sizing: production init CLI on the SUT's own synthetic-FSM fixture
# harness (native-unit domain: CCA_RESIDENT_REQUIRED=0, no real FSM/OC/service).
"$PY" - "$SUT_DST/current-sut" "$TMP" > "$TMP/sizing.log" 2>&1 <<'PY'
import json, subprocess, sys
from pathlib import Path
sut = Path(sys.argv[1])
sys.path.insert(0, str(sut / "scripts/tests"))
from cca_v2_fixture import Fixture
results = {}
for n in (56, 80, 128):
    f = Fixture(functions=n)
    try:
        env = {**f.env, "CCV_HOME": str(sut), "PYTHONDONTWRITEBYTECODE": "1"}
        proc = subprocess.run(["/opt/homebrew/bin/python3.11", str(sut / "scripts/cca_state.py"), "init",
                               "--session", "test-root", "--agent", "main", "--workspace", str(f.workspace),
                               "--source-root", str(f.source), "--scope-file", str(f.scope), "--operation", f"sz-{n}"],
                              capture_output=True, text=True, env=env, timeout=120)
        out = proc.stdout.strip()
        envelope = json.loads(out) if out.startswith("{") and "result_ref" in out else None
        results[n] = {"exit": proc.returncode, "stdout_bytes": len(out.encode()), "envelope": bool(envelope),
                      "ref_bytes": envelope["result_ref"]["bytes"] if envelope else None}
    finally:
        f.close()
minimal = next((n for n in (56, 80, 128) if results[n]["envelope"] and results[n]["ref_bytes"] > 24576), None)
json.dump({"results": results, "minimal_n": minimal, "domain": "native-unit (synthetic FSM, CCA_RESIDENT_REQUIRED=0)"},
          open(sys.argv[2] + "/sizing.json", "w"), indent=1)
print(json.dumps({"minimal_n": minimal}))
PY
check "$?" "0" "T7a production init sizing executed (log: $TMP/sizing.log)"
MIN_N=$("$PY" -c "import json;print(json.load(open('$TMP/sizing.json'))['minimal_n'] or 0)")
[[ "$MIN_N" != "0" ]] && ok "T7b organic >24576B envelope reached (minimal N=$MIN_N)" || bad "T7b" "no N in 80..160 crossed 24576B: $(cat "$TMP/sizing.json")"

# T8 native map validity against the SUT copy
"$PY" - "$SUT_DST/current-sut" "$HERE/ev-native-map.json" > "$TMP/map.log" 2>&1 <<'PY'
import json, re, sys
from pathlib import Path
sut = Path(sys.argv[1]) / "scripts/tests"
doc = json.loads(Path(sys.argv[2]).read_text())
for entry in doc["entries"]:
    text_cmds = json.dumps(entry["commands"])
    modules = sorted(set(re.findall(r"(test_cca_v2_\w+)\.py", text_cmds)))
    triples = sorted(set(re.findall(r"(test_cca_v2_\w+)\.py::(\w+)::(\w+)", text_cmds)))
    assert modules and triples, f"{entry['id']}: no pytest entry parsed"
    for module in modules:
        path = sut / f"{module}.py"
        assert path.is_file(), f"{entry['id']}: missing {path}"
    for module, cls, name in triples:
        body = (sut / f"{module}.py").read_text(encoding="utf-8")
        assert f"class {cls}" in body and f"def {name}" in body, f"{entry['id']}: {cls}.{name} not found in {module}.py"
print("map-ok")
PY
check "$?" "0" "T8 native map entries resolve in SUT copy (log: $TMP/map.log)"

# T9 batch manifest + runner guards
"$PY" -c "import json;d=json.load(open('$HERE/wave-5829-batch1.json'));assert len(d['entries'])==5 and all(e['budget_s']>0 and e['command'] for e in d['entries']);print('manifest-ok')" >/dev/null 2>&1
check "$?" "0" "T9a batch manifest well-formed (5 entries)"
WAVE_OUT="$TMP/wave-dry" bash "$HERE/wave-batch-runner.sh" > "$TMP/dry.log" 2>&1; check "$?" "0" "T9b dry-run lists entries, zero execution"
check "$(grep -c '^  - ' "$TMP/dry.log")" "5" "T9c dry-run lists all 5"
mkdir -p "$TMP/wave-polluted"; touch "$TMP/wave-polluted/x"
WAVE_OUT="$TMP/wave-polluted" bash "$HERE/wave-batch-runner.sh" --execute >/dev/null 2>&1; check "$?" "2" "T9d polluted OUT refused in execute mode"

echo "----------------------------------------"
echo "test-ev-wiring: PASS=$PASS FAIL=$FAIL (tmp=$TMP)"
[[ "$FAIL" == 0 ]] || exit 1
echo "evidence: $TMP/sizing.json (production init sizing, CCA_RESIDENT_REQUIRED=0)"
exit 0
