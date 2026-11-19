#!/usr/bin/env bash
# oc-mock-playbook 唯一实体入口 v2：模式化，默认拒绝（防误跑已知失配 dirty 主树）。
# 本脚本是 case 选择器（固定 --suite mock），不是通用 CLI 透传：只接受 case 子串，拒绝任何 --flag。
#
# 用法：
#   MODE=old-replay OC_MOCK_PRODUCT=/tmp/oc-mock-pb-sut/current-sut bash run-mock0.sh [case-substr ...]
#     旧合同冻结 SUT 回放：要求 <PRODUCT>/../source-manifest.json 存在且 <PRODUCT>/.version 缺席。
#   MODE=new-qual OC_MOCK_PRODUCT=<新合同树> bash run-mock0.sh [case-substr ...]
#     新合同资格：要求 <PRODUCT>/.version 存在（缺 = 旧/失配树，拒绝）。
#   环境变量：OC_MOCK_OUT（出目录，缺省 /tmp/oc-mock-pb-matrix；非空时自动换新目录防覆盖）。
#   每次运行把 mode/SUT 身份/二进制指纹写入 <repo>/target/test-artifacts/oc-mock0/env-<tag>.json
#   （可用 OC_MOCK_EVIDENCE_DIR 覆盖；运行产物不入版本库）。
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$HERE/../../../.." && pwd)"
RUN_TAG="$(date -u +%Y%m%dT%H%M%SZ)"
MODE="${MODE:-}"
PRODUCT="${OC_MOCK_PRODUCT:-}"
OUT="${OC_MOCK_OUT:-/tmp/oc-mock-pb-matrix}"

fail() { echo "run-mock0: $*" >&2; exit 2; }

[[ "$MODE" == "old-replay" || "$MODE" == "new-qual" ]] || fail "未指定模式。MODE=old-replay（旧合同冻结SUT回放，需 OC_MOCK_PRODUCT）或 MODE=new-qual（新合同资格，需带 .version 的产品树）；默认拒绝以防误跑已知失配 dirty 主树"
[[ -d "$PRODUCT/scripts/cca_bench" ]] || fail "OC_MOCK_PRODUCT 未指或非产品树: ${PRODUCT:-<empty>}"
for arg in "$@"; do [[ "$arg" != -* ]] || fail "不支持的参数 '$arg'：本入口是 case 选择器，非 CLI 透传"; done
command -v opencode >/dev/null || fail "opencode not on PATH"
command -v mcp-server-fsm >/dev/null || fail "mcp-server-fsm not on PATH"
command -v mcp-server-fsm-client >/dev/null || fail "mcp-server-fsm-client not on PATH"
command -v mcp-server-fsm-hook >/dev/null || fail "mcp-server-fsm-hook not on PATH"
# 二进制存在性检查在身份（manifest/.version）拒绝之后、任何副作用之前：
# MOCK_BIN 默认从本包真实位置推导（repo root），不落 workspace 绝对路径；
# 身份拒绝必须不依赖二进制可得性即可给出具体原因。
MANIFEST="$PRODUCT/../source-manifest.json"
if [[ "$MODE" == "old-replay" ]]; then
  [[ -f "$MANIFEST" ]] || fail "old-replay 要求旁侧 source-manifest.json（身份绑定），未找到: $MANIFEST"
  [[ ! -f "$PRODUCT/.version" ]] || fail "old-replay 目标带 root .version（新合同树？）——模式与 SUT 不符"
else
  [[ -f "$PRODUCT/.version" ]] || fail "new-qual 要求产品树 root .version（新合同标记）存在；当前树无（旧/失配），拒绝"
fi

MOCK_BIN="${MOCK_LLM_SERVER:-$REPO_ROOT/target/debug/mock-llm-server}"
[[ -x "$MOCK_BIN" ]] || fail "mock-llm-server binary missing: $MOCK_BIN（或设 MOCK_LLM_SERVER 显式指定）"
[[ -f "$HOME/.mcp_server_fsm/fsm-plugin.js" ]] || fail "fsm-plugin.js missing"

if [[ -d "$OUT/runs" || -f "$OUT/case-status.json" || -f "$OUT/summary.md" ]]; then
  OUT="$OUT-$RUN_TAG"
  echo "[run-mock0] 出目录非空，防覆盖换新目录: $OUT"
fi
EVID="${OC_MOCK_EVIDENCE_DIR:-$REPO_ROOT/target/test-artifacts/oc-mock0}"
mkdir -p "$OUT" "$EVID"

python3 - "$PRODUCT" "$MOCK_BIN" "$EVID/env-$RUN_TAG.json" "$RUN_TAG" "$MODE" "$OUT" "$REPO_ROOT" <<'PY'
import hashlib, json, subprocess, sys
product, mock_bin, evid, tag, mode, out, repo_root = sys.argv[1:8]
def sh(cmd, cwd=None):
    return subprocess.run(cmd, capture_output=True, text=True, cwd=cwd).stdout.strip()
def ok(cmd, cwd=None):
    return subprocess.run(cmd, capture_output=True, cwd=cwd).returncode == 0
manifest = sh(["shasum", "-a", "256", product + "/../source-manifest.json"]).split()[0] \
    if ok(["test", "-f", product + "/../source-manifest.json"]) else None
dirty = sh(["git", "status", "--porcelain"], cwd=product).splitlines()
doc = {
  "tag": tag, "mode": mode, "product_tree": product,
  "product_head": sh(["git", "rev-parse", "HEAD"], cwd=product),
  "product_identity": "manifest" if manifest else "git-head",
  "source_manifest_sha256": manifest, "root_version_present": ok(["test", "-f", product + "/.version"]),
  "product_dirty_paths": len(dirty), "out_dir": out,
  "framework_head": sh(["git", "rev-parse", "HEAD"], cwd=repo_root),
  "mock_llm_server_sha256": hashlib.sha256(open(mock_bin, "rb").read()).hexdigest(),
  "opencode_version": sh(["opencode", "--version"])[:200],
  "fsm_binary_sha256": hashlib.sha256(open(sh(["sh", "-c", "command -v mcp-server-fsm"]), "rb").read()).hexdigest(),
  "disclaimer": "本证据只证明本次执行与其声明的产品身份；新合同资格以 D 后稳定 hash/.version/new setup 为准",
}
open(evid, "w").write(json.dumps(doc, ensure_ascii=False, indent=1))
print(json.dumps(doc, ensure_ascii=False))
PY

only_args=()
if (( $# )); then for s in "$@"; do only_args+=(--only "$s"); done
else only_args=(--only "mock-0.low-low:v32"); fi

echo "[run-mock0] MODE=$MODE entry: scripts/run_cca_bench.sh light --out $OUT --suite mock ${only_args[*]}"
cd "$PRODUCT"
exec bash scripts/run_cca_bench.sh light --out "$OUT" --suite mock "${only_args[@]}"
