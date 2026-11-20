#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$BASH_SOURCE")"
export CCV_REPLAY_HEAD=469d9982e0ffa6e5b8dfbc7c20ba7d9aff692a01
exec python3 rc1_playbook.py "${1:-rc1-rbtree-469d9982-fixed}"
