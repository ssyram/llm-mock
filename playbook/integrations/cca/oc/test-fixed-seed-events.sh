#!/usr/bin/env bash
# fixed-seed-events 功能测试（无模型/无OC/不启产品进程；只读 SUT 源做合同面核验）。
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
M="$HERE/fixed-seed-events/events-686.json"
SUT="${OC_MOCK_PRODUCT:-/tmp/oc-mock-sut-new/current-sut}"
CLI="$SUT/scripts/cca_runtime/cli_arguments.py"
asserts=0; fails=0
check() { asserts=$((asserts+1)); if [[ "$2" == "$3" ]]; then echo "PASS $1"; else echo "FAIL $1: exp=[$2] act=[$3]"; fails=$((fails+1)); fi; }
q() { python3 -c "import json,sys; d=json.load(open(sys.argv[1])); print(eval(sys.argv[2]))" "$1" "$2"; }

python3 -m json.tool "$M" >/dev/null 2>&1; check "E0-manifest JSON 合法" 0 "$?"
check "E1-三事件齐" "3" "$(q "$M" "len(d['events'])")"
check "E2-事件id唯一" "3" "$(q "$M" "len({e['id'] for e in d['events']})")"
check "E3-角色动态映射规则(禁旧字面ID)" "True" "$(q "$M" "'f0..f6' in d['id_policy']['rule'] and '禁止' in d['id_policy']['rule']")"
check "E4-禁用通道含prune三命令" "True" "$(q "$M" "all(x in d['legal_channels']['forbidden'] for x in ('prune-wait','prune-edges','prune-cancel'))")"
check "E5a-update在合法通道" "True" "$(q "$M" "'update' in d['legal_channels']['add_edges_or_nodes']")"
check "E5b-global-modify在撤回通道" "True" "$(q "$M" "'global-modify' in d['legal_channels']['retract_facts_or_nodes']")"
check "E5c-gate在接收通道" "True" "$(q "$M" "'cca_gate.py' in d['legal_channels']['accept_or_kill']")"
check "E5d-recover在恢复通道" "True" "$(q "$M" "'recover' in d['legal_channels']['recovery']")"
check "E6-事件均有预期+重放绑定" "True" "$(q "$M" "all(e['expected'] and e['replay_binding'] for e in d['events'])")"
check "E7-产物自包含声明" "True" "$(q "$M" "'自包含' in d['id_policy']['artifact_self_contained']")"
check "E8-溯源均标旧合同来源" "True" "$(q "$M" "all(('a76e5963' in e['provenance_old_contract']) or ('bdeb9cb4' in e['provenance_old_contract']) or ('campaign-96' in e['provenance_old_contract']) for e in d['events'])")"
check "E9-三个seed变体" "3" "$(q "$M" "len(d['seed_variants_no_extra_oc'])")"

# ---- SUT 面事实核验（只读源码） ----
check "S1-LIMIT=24576(response_output.py)" "24576" "$(grep -o 'LIMIT *= *[0-9]*' "$SUT/scripts/cca_runtime/response_output.py" | grep -o '[0-9]*' | head -1)"
check "S2-运行时CLI无prune子命令(cli_arguments+cca_state)" "0" "$(cat "$CLI" "$SUT/scripts/cca_state.py" | grep -c 'prune-wait\|prune-edges\|prune-cancel')"
BENCH_PRUNE=$(grep -rc 'prune-wait\|prune-edges\|prune-cancel' "$SUT/scripts/cca_bench" 2>/dev/null | awk -F: '{s+=$2} END{print s+0}')
echo "NOTE bench侧prune提及=${BENCH_PRUNE}处（fuzz/unit语料与负测fixture，非运行时注册，如实记档）"
check "S3-update动词注册" "True" "$(grep -q '"update"' "$CLI" && echo True || echo False)"
check "S4-global-modify动词注册" "True" "$(grep -q '"global-modify"' "$CLI" && echo True || echo False)"
check "S5-recover动词注册" "True" "$(grep -q '"recover"' "$CLI" && echo True || echo False)"
check "S6-gate入口在" "True" "$([[ -f "$SUT/scripts/cca_gate.py" ]] && echo True || echo False)"
check "S7-version_check无CCV_HOME放行(已记档事实)" "True" "$(grep -q 'if not home:' "$SUT/scripts/cca_runtime/version_check.py" && echo True || echo False)"
check "S8-SUT身份(version+manifest)" "2026.11.13-1" "$(cat "$SUT/.version")"

echo "==== fixed-seed-events tests: asserts=$asserts fail=$fails ===="
[[ $fails -eq 0 ]]
