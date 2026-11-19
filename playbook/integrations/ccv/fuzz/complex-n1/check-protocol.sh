#!/usr/bin/env bash
# Finite read-only c-capture/ledger regression; does not start a native N1 run.
set -euo pipefail
HERE="$(cd "$(dirname "$BASH_SOURCE")" && pwd)"
source "$HERE/../../ccv-env.sh"
NAME="${1:?usage: check-protocol.sh NEW_OUTPUT_NAME}"
case "$NAME" in *[!A-Za-z0-9_.-]*|"") exit 2 ;; esac
LANE_HOME="$HOME"
source "$X86_RUNTIME/prep/env.sh"
export HOME="$LANE_HOME" TMPDIR=/private/tmp TMP=/private/tmp TEMP=/private/tmp
python3 "$HERE/check_protocol.py" --output "$HERE/results/$NAME"
