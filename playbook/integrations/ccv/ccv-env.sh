#!/usr/bin/env bash
# ccv-env.sh — CCV integration suites 共享路径与版本绑定（被各 runner source；不执行副作用）。
set -euo pipefail

CCV_MOCK_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"          # playbook/integrations/ccv
MOCK_ROOT="$(cd "$CCV_MOCK_ROOT/../../.." && pwd)"                    # mock-with-pi checkout（playbook/integrations/ccv 上溯三层）
CCV_REPO="/Users/ssyram/workspace/work-fv/c-code-verify/.local/MAIN-cca-to-ccv"
CCV_HEAD="c7f8feab9dab020cf447b257f820a349a7e60ce1"                    # 本次验收的 CCV 候选（只读）
CCV_CALLGRAPH_PACKAGE="de62775daad88a6d5b19022c75269051c0a2319a"       # snapshot 必须消费的 callgraph 包
X86_RUNTIME="/Users/ssyram/workspace/work-fv/c-code-verify/.pi/01a1e92d-d955-7243-865d-871702e1c484/rebase-x86-runtime-ready"
OC_BIN="${CCV_MOCK_OC_BIN:-/Users/ssyram/workspace/work-fv/c-code-verify/.local/haokun-code-release-inspect/v1.18.31-fmv3-beta.14/opencode-darwin-arm64/bin/opencode}"
MOCK_SERVER="$MOCK_ROOT/target/debug/mock-llm-server"
# 注意：CCV tests/mocker 剧本依赖 $label 锚点，checkout 的 playbook/lang2 不支持。
# 绑定 CCA 协调者指定的稳定基线 0a25488b 工作树 target/cca-prefix-checkpoint（已push）；
# cca-replay-wait-fix 是旧 b8cab33 不得当稳定版（normal-c7f8feab9-1/-2 首败/废弃证据已保留）。
MOCK_PLAYBOOK="${CCV_MOCK_PLAYBOOK:-$MOCK_ROOT/target/cca-prefix-checkpoint/playbook}"
SNAPSHOT_ROOT="${CCV_MOCK_ISOLATION_ROOT:-$HOME/.ccv-mock}"
CCV_MOCK_CANDIDATE="${CCV_MOCK_CANDIDATE:-}"                                      # 显式候选重绑(可选):完整SHA;空=默认c7旧入口
if [ -n "$CCV_MOCK_CANDIDATE" ]; then
  CCV_HEAD="$CCV_MOCK_CANDIDATE"
fi
SNAPSHOT_DIR="$SNAPSHOT_ROOT/snap-$CCV_HEAD"
ISOLATION_ROOT="$SNAPSHOT_ROOT/lanes"

snapshot_ensure() {
  if [ ! -d "$SNAPSHOT_DIR/.git" ]; then
    mkdir -p "$SNAPSHOT_ROOT"
    git clone --shared --no-checkout "$CCV_REPO" "$SNAPSHOT_DIR" >&2
  fi
  git -C "$SNAPSHOT_DIR" checkout -q "$CCV_HEAD"
  local status head pkg
  status="$(git -C "$SNAPSHOT_DIR" status --porcelain)"
  head="$(git -C "$SNAPSHOT_DIR" rev-parse HEAD)"
  pkg="$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["commit"])' "$SNAPSHOT_DIR/third_party/callgraph/UPSTREAM.json")"
  [ -z "$status" ] || { echo "snapshot dirty" >&2; return 1; }
  [ "$head" = "$CCV_HEAD" ] || { echo "snapshot HEAD mismatch: $head" >&2; return 1; }
  if [ -n "$CCV_MOCK_CANDIDATE" ]; then
    CCV_CALLGRAPH_PACKAGE_ACTUAL="$pkg"                                      # 候选模式按实际包commit记录,不强等c7 pin
    export CCV_CALLGRAPH_PACKAGE_ACTUAL
  else
    [ "$pkg" = "$CCV_CALLGRAPH_PACKAGE" ] || { echo "callgraph package mismatch: $pkg" >&2; return 1; }
  fi
}
