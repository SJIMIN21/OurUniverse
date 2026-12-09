#!/usr/bin/env bash
# Run both portals against ONE dev server and ONE SQLite database.
#
#   scripts/dev-portals.sh            start server (8000), user portal (5173), admin portal (5174)
#   scripts/dev-portals.sh --fetch    first copy results/phase-2a (feature/distributed-pm) and results/phase-2b
#                                     (feature/remote-pm) read-only with git archive; engine code is never merged
#   scripts/dev-portals.sh --reset    delete the dev database first
#
# The server is DEV ONLY (apps/admin-portal/dev_server). UNIVERSE_ALLOW_MOCK=1 enables the labelled mock compute
# (admin: Simulations -> "Dev mock simulation"; worker: python -m dev_server.dev_worker --code XXX-XXX). No physics runs
# through it. Real engine output (results/run, results/phase-2a, results/phase-2b) is read from result files, never imported.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
for a in "$@"; do
  case "$a" in
    --fetch) bash apps/user-portal/dev/fetch-results.sh feature/distributed-pm results/phase-2a
             bash apps/user-portal/dev/fetch-results.sh feature/remote-pm results/phase-2b ;;
    --reset) rm -f apps/admin-portal/dev_server/data/universe.sqlite3* apps/admin-portal/dev_server/data/dev-admins.json apps/admin-portal/dev_server/data/dev-user.json ;;
  esac
done
PY="${PYTHON:-$ROOT/.venv/bin/python}"
[ -x "$PY" ] || { echo "Create the venv first: python3 -m venv .venv && .venv/bin/pip install -r apps/admin-portal/dev_server/requirements.txt"; exit 1; }
# pnpm is pinned in package.json; without a global pnpm, run that version through npx.
if command -v pnpm >/dev/null; then PNPM=(pnpm); else PNPM=(npx -y pnpm@10.28.0); fi
[ -d node_modules ] || "${PNPM[@]}" install
[ -d apps/admin-portal/node_modules ] || "${PNPM[@]}" install
cd apps/admin-portal
"$PY" -m dev_server.manage init >/dev/null
"$PY" -m dev_server.manage ensure-dev-admins
"$PY" -m dev_server.manage ensure-dev-user
cd "$ROOT"
trap 'kill 0' EXIT INT TERM
(cd apps/admin-portal && UNIVERSE_ALLOW_MOCK=1 "$PY" -m uvicorn dev_server.app:app --port 8000 2>&1 | sed 's/^/[server] /') &
(cd apps/user-portal && "${PNPM[@]}" exec vite --port 5173 2>&1 | sed 's/^/[user]   /') &
(cd apps/admin-portal && "${PNPM[@]}" exec vite --port 5174 2>&1 | sed 's/^/[admin]  /') &
echo "server http://localhost:8000/docs · user http://localhost:5173 · admin http://localhost:5174"
echo "admin sign-in: apps/admin-portal/dev_server/data/dev-admins.json · user sign-in: apps/admin-portal/dev_server/data/dev-user.json"
wait
