#!/usr/bin/env bash
# Finite direct check, not a native N1 run or SYNTH claim.
set -euo pipefail
HERE="$(cd "$(dirname "$BASH_SOURCE")" && pwd)"
source "$HERE/../../ccv-env.sh"
NAME="${1:?usage: check-source.sh NEW_OUTPUT_NAME [SEED]}"
case "$NAME" in *[!A-Za-z0-9_.-]*|"") exit 2 ;; esac
LANE_HOME="$HOME"
source "$X86_RUNTIME/prep/env.sh"
export HOME="$LANE_HOME" TMPDIR=/private/tmp TMP=/private/tmp TEMP=/private/tmp
export CCV_CLIGHT_INSPECTOR=/Users/ssyram/.local/bin/ccv-clight-inspector CCV_REQUIRE_CLIGHT_HELPER=1
unset CCV_HOME
ENVROOT="$HERE/results/$NAME-env"
export XDG_CACHE_HOME="$ENVROOT/cache" XDG_CONFIG_HOME="$ENVROOT/config"
export XDG_DATA_HOME="$ENVROOT/data" XDG_STATE_HOME="$ENVROOT/state" OPAMLOGS="$ENVROOT/opam-logs"
mkdir -p "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$XDG_DATA_HOME" "$XDG_STATE_HOME" "$OPAMLOGS"
python3 "$HERE/check_source.py" --snapshot "$SNAPSHOT_DIR" --seed "${2:-17}" --output "$HERE/results/$NAME"
