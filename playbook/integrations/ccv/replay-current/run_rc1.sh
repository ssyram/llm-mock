#!/usr/bin/env bash
# run_rc1.sh — RC1 rbtree r20 全链回放入口（真 FSM/门/Rocq/cert；LLM=固定剧本）。
# 用法: run_rc1.sh [RUN_ID]（缺省 rc1-rbtree-<时间戳>）
set -euo pipefail
cd "$(dirname "$BASH_SOURCE")"
RUN_ID="${1:-rc1-rbtree-$(date +%Y%m%dT%H%M%S)}"
exec python3 rc1_playbook.py "$RUN_ID"
