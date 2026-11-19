#!/usr/bin/env bash
# 真 OC + 私有 FSM + 当前工具；SYNTH 真出口到 V_TRANSFORM 即停。
# 用法: run-normal.sh [RUN_ID [TIMEOUT_S]]（缺省 RUN_ID=normal-<时间戳>, TIMEOUT_S=2400）
# 复用 CCV 仓 tests/mocker/harness_callgraph_integration.py（只读；证据写回本目录）。
set -euo pipefail
source "$(dirname "$BASH_SOURCE")"/../ccv-env.sh
snapshot_ensure

RUN_ID="${1:-normal-$(date +%Y%m%dT%H%M%S)}"
TIMEOUT_S="${2:-2400}"
OUT_BASE="$CCV_MOCK_ROOT/fuzz/results/native-lane"
mkdir -p "$OUT_BASE"

python3 "$CCV_MOCK_ROOT/fuzz/normal_entry.py" \
  --snapshot "$SNAPSHOT_DIR" \
  --runtime "$X86_RUNTIME" \
  --opencode "$OC_BIN" \
  --mock-server "$MOCK_SERVER" \
  --playbook "$MOCK_PLAYBOOK" \
  --output "$OUT_BASE" \
  --isolation-root "$ISOLATION_ROOT" \
  --run-id "$RUN_ID" \
  --without-rocq-mcp \
  --timeout "$TIMEOUT_S"
