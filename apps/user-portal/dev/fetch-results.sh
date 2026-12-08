#!/usr/bin/env bash
# Copy engine results (read-only) from an engine branch into dev/.engine-results/ without merging engine code,
# then export them for the 3D viewer. Usage: pnpm fetch-results [branch] [results-path]
set -euo pipefail
BRANCH="${1:-feature/distributed-pm}"
SUB="${2:-results/phase-2a}"
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../../.." && pwd)"
OUT="$HERE/.engine-results"
cd "$REPO"
git fetch --depth=1 origin "$BRANCH"
mkdir -p "$OUT"
git archive FETCH_HEAD "$SUB" | tar -x -C "$OUT"
echo "fetched $SUB from $BRANCH ($(git rev-parse --short FETCH_HEAD)) into $OUT"
find "$OUT/$SUB" -name state.h5 -exec dirname {} \; | while read -r run; do
  python3 -m visualization.portal_export "$run"
done
