#!/usr/bin/env bash
# Copy engine results (read-only) from an engine branch into dev/.engine-results/ without merging engine code,
# then export them for the 3D viewer. Usage: pnpm fetch-results [branch] [results-path]
# Writes <results-path>/SOURCE.json with the branch and commit, so the portals can name where the numbers came from.
set -euo pipefail
BRANCH="${1:-feature/distributed-pm}"
SUB="${2:-results/phase-2a}"
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../../.." && pwd)"
OUT="$HERE/.engine-results"
PY="${PYTHON:-python3}"
[ -x "$REPO/.venv/bin/python" ] && PY="${PYTHON:-$REPO/.venv/bin/python}"
cd "$REPO"
git fetch --depth=1 origin "$BRANCH"
mkdir -p "$OUT"
git archive FETCH_HEAD "$SUB" | tar -x -C "$OUT"
COMMIT="$(git rev-parse FETCH_HEAD)"
printf '{"branch": "%s", "commit": "%s", "fetched_at": "%s"}\n' "$BRANCH" "$COMMIT" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$OUT/$SUB/SOURCE.json"
echo "fetched $SUB from $BRANCH (${COMMIT:0:7}) into $OUT"
find "$OUT/$SUB" -name state.h5 -exec dirname {} \; | while read -r run; do
  "$PY" -m visualization.portal_export "$run"
done
