#!/usr/bin/env bash
# 有界 fuzz 波 runner v2：显式模式（old-replay|new-qual），从计划绑定 SUT 身份；缺省 dry-run。
# 模式来源：--mode（优先）或 MODE env；两者都给且不一致=响亮失败。
# 预算口径（诚实声明，见 fuzz-plan.json budgets）：整场为启动前检查；单 case 由产品生命周期
# 内部 deadline 硬截止（watch() 冻结+仅停本 lane owned 进程）；最坏可超一个 case 预算；不自行 kill 进程组。
# done-green 跳过仅当：模式=old-replay 且当前 SUT 旁侧 manifest sha256 == 计划 skip_when 记录值；
# new-qual / 新 hash 一律不沿用（positive 重跑）。
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLAN="$HERE/fuzz-plan.json"
ENTRY="$HERE/run-mock0.sh"
OUTROOT="${OC_MOCK_OUT_ROOT:-/tmp/oc-mock-pb-fuzz}"
SUT="${OC_MOCK_PRODUCT:-}"
EXECUTE=0
WAVE_MODE="${MODE:-}"

while (($#)); do
  case "$1" in
    --execute) EXECUTE=1; shift ;;
    --mode) [[ -n "${2:-}" ]] || { echo "run-fuzz-wave: --mode 需要值 old-replay|new-qual" >&2; exit 2; }
             [[ -z "$WAVE_MODE" || "$WAVE_MODE" == "$2" ]] || { echo "run-fuzz-wave: --mode($2) 与 MODE env($WAVE_MODE) 冲突" >&2; exit 2; }
             WAVE_MODE="$2"; shift 2 ;;
    *) echo "run-fuzz-wave: 未知参数 $1（用法: [--mode old-replay|new-qual] [--execute]）" >&2; exit 2 ;;
  esac
done
[[ "$WAVE_MODE" == "old-replay" || "$WAVE_MODE" == "new-qual" ]] || { echo "run-fuzz-wave: 须显式 --mode old-replay|new-qual（或 MODE env）" >&2; exit 2; }
python3 -c "import json;json.load(open('$PLAN'))" || { echo "run-fuzz-wave: fuzz-plan.json 非法" >&2; exit 2; }

if [[ "$WAVE_MODE" == "old-replay" ]]; then
  SUT="${SUT:-/tmp/oc-mock-pb-sut/current-sut}"
else
  [[ -n "$SUT" ]] || { echo "run-fuzz-wave: new-qual 须显式 OC_MOCK_PRODUCT=<新合同树>（含 root .version），无缺省" >&2; exit 2; }
  V=$(cat "$SUT/.version" 2>/dev/null || echo "<absent>")
  echo "[fuzz-wave] new-qual 新 hash 绑定: .version=$V tree=$SUT"
fi
SUT_MANIFEST_SHA=$(shasum -a 256 "$SUT/../source-manifest.json" 2>/dev/null | awk '{print $1}' || true)

ROWS=()
while IFS=$'\t' read -r id substr action; do ROWS+=("${id}|${substr}|${action}"); done < <(python3 - "$PLAN" "$WAVE_MODE" "$SUT_MANIFEST_SHA" <<'PY'
import json, sys
mode, sut_sha = sys.argv[2:4]
plan = json.load(open(sys.argv[1]))
for c in plan["cases"]:
    skip = c.get("skip_when")
    if skip and mode == skip["mode"] and sut_sha == skip["source_manifest_sha256"]:
        print(f"{c['id']}\t{c['case_substr']}\tSKIP(done-green 域匹配)"); continue
    if c["state"].startswith("planned") or (skip and mode != skip["mode"]):
        print(f"{c['id']}\t{c['case_substr']}\tRUN")
PY
)
echo "[fuzz-wave] mode=$WAVE_MODE SUT=$SUT manifest_sha=${SUT_MANIFEST_SHA:-none}"
python3 - "$PLAN" <<'PY'
import json, sys
b = json.load(open(sys.argv[1]))["budgets"]
print(f"[fuzz-wave] 预算口径: {b['enforcement']}；单case deadline={b['per_case_deadline_s']}；最坏整场≤{b['worst_case_total_s']}s（{b['worst_case_formula']}）；{b['note']}")
PY
run_rows=(); for r in ${ROWS[@]+"${ROWS[@]}"}; do [[ "${r##*|}" == "RUN" ]] && run_rows+=("$r"); done
echo "[fuzz-wave] 计划内待跑 case 数: ${#run_rows[@]}"
if (( ${#ROWS[@]} == 0 )); then echo "[fuzz-wave] 无 case"; exit 0; fi
for row in ${ROWS[@]+"${ROWS[@]}"}; do echo "  ${row%%|*}  ->  $(echo "$row" | cut -d'|' -f2)  [${row##*|}]"; done
(( EXECUTE )) || { echo "[fuzz-wave] dry-run 结束（未执行任何产品运行；--execute 才真跑）"; exit 0; }
if (( ${#run_rows[@]} == 0 )); then echo "[fuzz-wave] 无待跑 case（全部域内跳过）"; exit 0; fi

START=$(date +%s)
for row in ${run_rows[@]+"${run_rows[@]}"}; do
  id="${row%%|*}"; substr="$(echo "$row" | cut -d'|' -f2)"
  now=$(date +%s); budget=$(python3 -c "import json;print(json.load(open('$PLAN'))['budgets']['total_wall_s'])")
  (( now - START < budget )) || { echo "[fuzz-wave] 启动前预算检查：总预算耗尽，停在 $id 前（已启动 case 不打断）" >&2; exit 3; }
  echo "[fuzz-wave] RUN $id ($substr)"
  if ! MODE="$WAVE_MODE" OC_MOCK_PRODUCT="$SUT" OC_MOCK_OUT="$OUTROOT/$id" bash "$ENTRY" "$substr"; then
    echo "[fuzz-wave] 首失败于 $id：保留现场 $OUTROOT/$id，停止后续" >&2
    exit 4
  fi
done
echo "[fuzz-wave] 全部完成"
