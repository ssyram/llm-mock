#!/usr/bin/env bash
# fault-case-once v4 测试：执行态负测（受控 fixture，形状对齐真实 fur-161209 证据：多数组 case-status/
# result.mock 嵌套字段/first_fault null/bench_matrix_done 行）+ 真实生成入口组合测试（不启 OC）。
# C 系列消费真实 run-mock0 入口到受控末端；绝不启动真实 OC/FSM；不模拟 OC 冒充产品。
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FC="$HERE/fault-case-once.sh"
FIX="$HERE/fake-case-fixture.sh"
T=$(mktemp -d /tmp/oc-mock-ft.XXXX)
asserts=0; fails=0
check() { asserts=$((asserts+1)); if [[ "$2" == "$3" ]]; then echo "PASS $1"; else echo "FAIL $1: exp=[$2] act=[$3]"; fails=$((fails+1)); fi; }
run_fc() {  # mode, 额外env经当前shell
  local mode="$1"; shift
  env FC_OUT_BASE="$T/o-$mode" FC_CTRL_BASE="$T/c-$mode" FC_CASE_CMD="bash $FIX $mode \"\$OUT\"" \
      FC_DIR_WAIT_S="${FC_DIR_WAIT_S:-20}" FC_META_WAIT_S="${FC_META_WAIT_S:-20}" \
      FC_STOP_WAIT_S="${FC_STOP_WAIT_S:-15}" FC_SIDECAR_MAX_S="${FC_SIDECAR_MAX_S:-40}" \
      FC_SIDECAR_INTERVAL=0.1 FC_SIDECAR_SAMPLES=600 FC_SIDECAR_TAG=fixture FC_POST_EXIT_S=2 \
      FC_TERM_WAIT_S="${FC_TERM_WAIT_S:-30}" "$@" bash "$FC" >/dev/null 2>&1
}
fc_of() { ls -d "$T"/o-$1-* 2>/dev/null | head -1; }

before=$(find "$T" -maxdepth 1 | sort | shasum -a 256)
bash "$FC" --plan >/dev/null 2>&1; check "N0a-plan退出0" 0 "$?"
check "N0b-plan零副作用" "$before" "$(find "$T" -maxdepth 1 | sort | shasum -a 256)"

mkdir -p "$T/badsut/current-sut"; echo 2026.01.01-0 > "$T/badsut/current-sut/.version"; echo x > "$T/badsut/source-manifest.json"
out=$(OC_MOCK_PRODUCT="$T/badsut/current-sut" bash "$FC" --plan 2>&1); rc=$?
check "N1a-身份不符拒绝exit2" 2 "$rc"
check "N1b-只核不重建" "True" "$(echo "$out" | grep -q '只核不重建' && echo True || echo False)"
check "N1c-伪SUT未删改" "2026.01.01-0" "$(cat "$T/badsut/current-sut/.version")"

run_fc early-exit; check "N2-launcher早退exit4" 4 "$?"
run_fc delayed-meta; check "N3-延迟元数据绿路径exit0" 0 "$?"
run_fc corrupt-receipt; check "N4-异常receipt非绿exit5" 5 "$?"
run_fc wrong-fault; check "N5-错首因(非EXPECTED映射)非绿exit5" 5 "$?"
FC_TERM_WAIT_S=4 run_fc no-terminal; check "N6-无终态有限上界非绿exit5" 5 "$?"
check "N6b-无遗留fixture进程" "True" "$(pgrep -f 'fake-case-fixture.sh no-terminal' >/dev/null && echo False || echo True)"
run_fc normal; check "N7-正常链全项对账绿exit0" 0 "$?"
check "N7b-侧车完成落盘" "True" "$(ls "$T"/o-normal-*/runs/r-fixture*/witness-sidecar.json >/dev/null 2>&1 && echo True || echo False)"
check "N7c-退出区间" "True" "$(python3 -c "import json,glob;d=json.load(open(glob.glob('$T/o-normal-*/runs/r-fixture*/witness-sidecar.json')[0]));print(bool(d['exit_intervals_ns_wall']))")"
check "N7d-post_exit静止" "True" "$(python3 -c "import json,glob;d=json.load(open(glob.glob('$T/o-normal-*/runs/r-fixture*/witness-sidecar.json')[0]));print(d['post_exit']['quiescent_after_exit'] is True)")"
check "N7e-P2=satisfied" "satisfied" "$(python3 -c "import json,glob;print(json.load(open(glob.glob('$T/c-normal-*/p2-verdict.json')[0]))['p2_verdict'])")"
check "N7f-控制目录独立于OUT" "True" "$(ls "$T"/c-normal-*/launch.log >/dev/null 2>&1 && echo True || echo False)"
check "N7g-OUT内无控制日志" "True" "$(ls "$T"/o-normal-*/launch.log >/dev/null 2>&1 && echo False || echo True)"
check "N8-存在即拒语义在码内" "True" "$(grep -q 'OUT 已存在拒绝覆盖' "$FC" && echo True || echo False)"

# ---- v4 新增：精确case定位/result.mock对账/部分profile exit1合法性（均执行真实对账入口）----
run_fc duplicate-case; check "N9-重复case(selector命中2项)拒绝对账exit5" 5 "$?"
run_fc exit1-legal; check "N10-部分profile合法exit1接受exit0" 0 "$?"
check "N10b-合法exit1判定记录" "legal-partial-profile(--only 未全跑, 非 case 失败)" "$(python3 -c "import json,glob;print(json.load(open(glob.glob('$T/c-exit1-legal-*/reconcile.json')[0]))['summary']['launcher']['exit1_verdict'])")"
run_fc exit1-illegal; check "N11-case未达EXPECTED时exit1拒exit5" 5 "$?"
run_fc missing-field; check "N12-缺result.mock.fault_kind字段非绿exit5" 5 "$?"
check "N13-精确定位非首项(index=2)" "2" "$(python3 -c "import json,glob;print(json.load(open(glob.glob('$T/c-normal-*/reconcile.json')[0]))['summary']['selected_case']['index'])")"
check "N14-first_fault=null放行+mock.kind对账" "expected_success_rejected" "$(python3 -c "import json,glob;print(json.load(open(glob.glob('$T/c-normal-*/reconcile.json')[0]))['summary']['result_mock']['fault_kind'])")"
check "N15-对账输出在控制目录而非run目录" "True" "$(ls "$T"/c-normal-*/reconcile.json >/dev/null 2>&1 && ! ls "$T"/o-normal-*/runs/r-fixture*/reconcile.json >/dev/null 2>&1 && echo True || echo False)"

# ---- C 系列：真实 run-mock0 生成入口组合（不启 OC）----
# C1: OUT 指向 git 仓内 → 真实入口 mkdir 后响亮拒（受控拒绝末端）；父有界返回且控制目录分离
git init -q "$T/repo"
env FC_OUT_BASE="$T/repo/out" FC_CTRL_BASE="$T/c1" FC_DIR_WAIT_S=15 FC_META_WAIT_S=5 FC_TERM_WAIT_S=8 \
    FC_STOP_WAIT_S=5 FC_SIDECAR_MAX_S=5 FC_SIDECAR_INTERVAL=0.1 FC_SIDECAR_SAMPLES=10 \
    bash "$FC" >/dev/null 2>&1; rc=$?
C1OUT=$(ls -d "$T"/repo/out-* 2>/dev/null | head -1)
check "C1a-真实入口受控拒(父exit4)" 4 "$rc"
check "C1b-OUT无父控制日志(生成器拒后自清或空)" "True" "$([[ ! -e "$C1OUT" || -z "$(ls -A "$C1OUT" 2>/dev/null)" ]] && echo True || echo False)"
check "C1c-控制日志在独立控制目录" "True" "$(ls "$T"/c1-*/launch.log >/dev/null 2>&1 && echo True || echo False)"

# C2: 真实入口环境拒（MOCK_LLM_SERVER 缺失）→ 入口 exit2 且不创建 OUT；父不预建 OUT
env FC_OUT_BASE="$T/o-c2" FC_CTRL_BASE="$T/c2" MOCK_LLM_SERVER=/nonexistent \
    FC_DIR_WAIT_S=10 FC_META_WAIT_S=5 FC_TERM_WAIT_S=8 FC_STOP_WAIT_S=5 FC_SIDECAR_MAX_S=5 \
    bash "$FC" >/dev/null 2>&1; rc=$?
check "C2a-真实入口环境拒(父exit4)" 4 "$rc"
check "C2b-父未预建OUT(入口拒后OUT不存在)" "True" "$(ls -d "$T"/o-c2-* >/dev/null 2>&1 && echo False || echo True)"

# C3: sock 长度预检（长 fault 名+长 base ≥104 → 发前 exit2）
env FC_OUT_BASE="/tmp/oc-mock-fault-compaction_reply_missing_count-LONG" bash "$FC" compaction_reply_missing_count >/dev/null 2>&1
check "C3a-长OUT前置拒exit2" 2 "$?"
plan=$(bash "$FC" fsm_unexpected_reject --plan 2>&1)
check "C3b-短默认base过sock预检" "True" "$(echo "$plan" | grep -q 'sock预检=.*B<104' && echo True || echo False)"
check "C3c-plan含计算上界(非声明)" "True" "$(echo "$plan" | grep -q '按参数计算' && echo True || echo False)"

# C4: launcher 活过 STOP_WAIT 不自然结束 → 父绝不 wait，预算内 exit6 返回；测试只清理自有 fixture
S0=$(date +%s)
env FC_OUT_BASE="$T/o-hang" FC_CTRL_BASE="$T/c-hang" FC_CASE_CMD="bash $FIX hang \"\$OUT\"" \
    FC_DIR_WAIT_S=20 FC_META_WAIT_S=20 FC_STOP_WAIT_S=5 FC_TERM_WAIT_S=10 FC_SIDECAR_MAX_S=5 \
    FC_SIDECAR_INTERVAL=0.1 FC_SIDECAR_SAMPLES=10 FC_SIDECAR_TAG=fixture FC_POST_EXIT_S=1 \
    bash "$FC" >/dev/null 2>&1; rc=$?
S1=$(date +%s); ELAPSED=$(( S1 - S0 ))
check "C4a-活过收尾预算exit6非绿" 6 "$rc"
check "C4b-父预算内返回(实测${ELAPSED}s<90s)" "True" "$(python3 -c "print($ELAPSED < 90)")"
HPID=$(cat "$T"/o-hang-*/fixture.pid 2>/dev/null | head -1)
[[ -n "$HPID" ]] && kill "$HPID" 2>/dev/null   # 仅清理自有 fixture 进程（非OC停止证据）
check "C4c-fixture已清理" "True" "$(sleep 1; kill -0 "$HPID" 2>/dev/null && echo False || echo True)"

rm -rf "$T"
echo "==== fault-case-once v4 tests: asserts=$asserts fail=$fails ===="
[[ $fails -eq 0 ]]
