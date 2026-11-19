#!/usr/bin/env bash
# Build/verify the private 5829 SUT copy for EV lanes (/tmp, fresh identity).
# Copy check = .version + source-manifest sha + file count (manifest has no
# per-file list; byte-identity is NOT claimed). The frozen source is never
# modified or run from in place. Idempotent: an existing copy is verified only.
set -euo pipefail

SRC_HOME="${EV_SUT_SRC:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../../r/coordinator-source-5829c510" && pwd)}"
DST="${EV_SUT_DST:-/tmp/oc-ev5829-sut}"
EXPECT_SHA="0d678af686d2994388a7b9428dea7145ea1576d0984564c880f4d35c4cd34218"
EXPECT_VER="2026.11.13-1"

fail() { echo "ev-sut-prepare: $*" >&2; exit 2; }
[[ -f "$SRC_HOME/source-manifest.json" && -d "$SRC_HOME/current-sut" ]] || fail "frozen source missing: $SRC_HOME"
[[ "$(shasum -a 256 "$SRC_HOME/source-manifest.json" | awk '{print $1}')" == "$EXPECT_SHA" ]] || fail "frozen source manifest sha mismatch"

verify_copy() {
  local root="$1"
  [[ -f "$root/current-sut/.version" ]] || fail "copy .version missing"
  [[ "$(cat "$root/current-sut/.version")" == "$EXPECT_VER" ]] || fail "copy .version != $EXPECT_VER"
  [[ "$(shasum -a 256 "$root/source-manifest.json" | awk '{print $1}')" == "$EXPECT_SHA" ]] || fail "copy manifest sha mismatch"
  local src_n dst_n
  # Excluded from both counts: OS noise, caches, the read-only .git gitfile
  # (ensure_gitfile), pytest cache, and in-copy test evidence written under
  # .pi/research/cca-full-campaign by the SUT's own native real-OC tests
  # (HOME = SUT root; the frozen source has neither path).
  src_n=$(find "$SRC_HOME/current-sut" -type f ! -name .DS_Store ! -name .git ! -path "*__pycache__*" ! -path "*/.pytest_cache/*" ! -path "*/.pi/research/cca-full-campaign/*" | wc -l | tr -d ' ')
  dst_n=$(find "$root/current-sut" -type f ! -name .DS_Store ! -name .git ! -path "*__pycache__*" ! -path "*/.pytest_cache/*" ! -path "*/.pi/research/cca-full-campaign/*" | wc -l | tr -d ' ')
  [[ "$src_n" == "$dst_n" ]] || fail "file count mismatch: frozen=$src_n copy=$dst_n"
  echo "[ev-sut-prepare] verified existing copy: $root/current-sut (files=$dst_n, .version=$EXPECT_VER, manifest=$EXPECT_SHA)"
}

# ev1-merge-split-kernel needs the frozen baseline ac385a1f via `git show`; the
# copy is not a repo, so add a read-only gitfile pointing at the product git dir
# (object existence verified; never writes to the product repo).
ensure_gitfile() {
  local gf="$1/current-sut/.git"
  if [[ ! -e "$gf" ]]; then
    local gitdir="${EV_SUT_GIT_DIR:-}"
    [[ -n "$gitdir" ]] || fail "EV_SUT_GIT_DIR 未设置（外部 CCA 产品 git 目录须显式给出，不做默认猜测）"
    printf 'gitdir: %s\n' "$gitdir" > "$gf"
  fi
  git -C "$1/current-sut" cat-file -e ac385a1f0c3381b9802a99487f3ecf10d6389c98 \
    || fail "baseline object ac385a1f missing in git dir"
}

if [[ -d "$DST/current-sut" ]]; then verify_copy "$DST"; ensure_gitfile "$DST"; exit 0; fi
[[ -e "$DST" ]] && [[ ! -d "$DST" ]] && fail "$DST exists and is not a directory"
mkdir -p "$DST"
cp -R "$SRC_HOME/current-sut" "$DST/current-sut"
cp "$SRC_HOME/source-manifest.json" "$DST/source-manifest.json"
chmod -R u+w "$DST"
verify_copy "$DST"
ensure_gitfile "$DST"
echo "[ev-sut-prepare] fresh private copy ready: $DST/current-sut"
