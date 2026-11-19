#!/usr/bin/env bash
# 入口防护测试 v2：合并断言（退出码+具体拒绝原因文本同时判定），META 自测证明断言器可检错，
# 包引用可达检查。入口类测试在临时目录的字节相同副本上运行，避免污染真实 evidence/。
# 不启动任何产品/OC/FSM 运行。
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
T=$(mktemp -d /tmp/oc-mock-guard-test.XXXXXX)
mkdir -p "$T/pkg"
cp "$HERE/run-mock0.sh" "$HERE/fuzz-plan.json" "$T/pkg/"
ENTRY="$T/pkg/run-mock0.sh"
PLAN="$HERE/fuzz-plan.json"
WAVE="$HERE/run-fuzz-wave.sh"
asserts=0; fails=0

run_assert() { # name exp_exit(=*=any) exp_pattern act_exit act_out
  local name="$1" exp="$2" pat="$3" act="$4" out="$5"
  if [[ ( "$exp" == "*" || "$exp" == "$act" ) && "$out" == *"$pat"* ]]; then
    echo "PASS $name (exit=$act, pattern命中)"; return 0
  fi
  echo "FAIL $name: exit exp=$exp act=$act; pattern[$pat]$( [[ "$out" == *"$pat"* ]] && echo 命中 || echo 未命中 ); out_head=$(printf '%s' "$out" | head -c 160)"
  return 1
}
record() { asserts=$((asserts+1)); run_assert "$@" || fails=$((fails+1)); }

# META 自测：同 exit=2 但拒绝原因文本不匹配 → 断言器必须判 FAIL（防不同原因同 exit 假绿）
if run_assert "META-同exit2错因必须失败" 2 "绝不出现的模式ZYXW" 2 "run-mock0: 另一个原因"; then
  echo "META-BAD: 断言器未检出文本不匹配"; fails=$((fails+1))
else
  echo "META-OK: 断言器可检出文本不匹配"
fi

out=$(env -u MODE -u OC_MOCK_PRODUCT bash "$ENTRY" 2>&1); rc=$?
record "T1-默认无模式拒绝" 2 "默认拒绝" "$rc" "$out"

mkdir -p "$T/oldtree/scripts/cca_bench"
out=$(MODE=old-replay OC_MOCK_PRODUCT="$T/oldtree" bash "$ENTRY" 2>&1); rc=$?
record "T2-old-replay缺manifest拒绝" 2 "source-manifest" "$rc" "$out"

out=$(MODE=new-qual OC_MOCK_PRODUCT="$T/oldtree" bash "$ENTRY" 2>&1); rc=$?
record "T3-new-qual无.version拒绝" 2 "new-qual 要求产品树 root .version" "$rc" "$out"

mkdir -p "$T/sut/scripts/cca_bench" "$T/out-full/runs"; touch "$T/source-manifest.json"
out=$(MODE=old-replay OC_MOCK_PRODUCT="$T/sut" OC_MOCK_OUT="$T/out-full" bash "$ENTRY" --suite 2>&1); rc=$?
record "T4-flag参数拒绝" 2 "case 选择器" "$rc" "$out"

out=$(MODE=old-replay OC_MOCK_PRODUCT="$T/sut" OC_MOCK_OUT="$T/out-full" MOCK_LLM_SERVER=/usr/bin/false bash "$ENTRY" 2>&1) || true
record "T5-出目录非空防覆盖换新目录" "*" "防覆盖换新目录" 0 "$out"

python3 -m json.tool "$PLAN" >/dev/null 2>&1; rc=$?
record "T6a-plan JSON 合法" 0 "" "$rc" ""

ok=$(python3 - "$PLAN" "$HERE/plan/light-mock/cases.json" <<'PY'
import json, sys
plan = json.load(open(sys.argv[1])); have = {c["case_id"] for c in json.load(open(sys.argv[2]))}
missing = [c["id"] for c in plan["cases"] if not any(c["case_substr"] in cid for cid in have)]
print("OK" if not missing else "MISSING:" + ",".join(missing))
PY
)
record "T6b-plan case 全部命中 light 清单" 0 "OK" 0 "$ok"

out=$(bash "$WAVE" --mode old-replay 2>&1); rc=$?
record "T7-wave dry-run(old-replay)不执行" 0 "dry-run 结束" "$rc" "$out"

refs_ok=YES
for f in run-mock0.sh run-fuzz-wave.sh fuzz-plan.json test-entry-guards.sh plan/light-mock/cases.json; do
  [[ -f "$HERE/$f" ]] || { refs_ok="MISSING:$f"; break; }
done
record "T8-包内相对引用可达" 0 "YES" 0 "$refs_ok"

rm -rf "$T"
echo "==== guards v2: asserts=$asserts fail=$fails ===="
[[ $fails -eq 0 ]]
