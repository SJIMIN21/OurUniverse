#!/usr/bin/env bash
# Run both portals against ONE dev server and ONE SQLite database.
#
#   scripts/dev-portals.sh            start server (8000), user portal (5173), admin portal (5174)
#   scripts/dev-portals.sh --fetch    first copy results/phase-2a read-only from origin/feature/distributed-pm
#   scripts/dev-portals.sh --reset    delete the dev database first
#
# The server is DEV ONLY (apps/admin-portal/dev_server). UNIVERSE_ALLOW_MOCK=1 enables the labelled mock compute
# (admin: Simulations -> "Dev mock simulation"; worker: python -m dev_server.dev_worker --code XXX-XXX). No physics runs
# through it. Real engine output (results/run, results/phase-2a) is read from checkpoint files, never imported.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
for a in "$@"; do
  case "$a" in
    --fetch) bash apps/user-portal/dev/fetch-results.sh ;;
    --reset) rm -f apps/admin-portal/dev_server/data/universe.sqlite3* apps/admin-portal/dev_server/data/dev-admins.json ;;
  esac
done
PY="${PYTHON:-$ROOT/.venv/bin/python}"
[ -x "$PY" ] || { echo "Create the venv first: python3 -m venv .venv && .venv/bin/pip install -r apps/admin-portal/dev_server/requirements.txt"; exit 1; }
[ -d node_modules ] || pnpm install
[ -d apps/admin-portal/node_modules ] || pnpm install
cd apps/admin-portal
"$PY" -m dev_server.manage init >/dev/null
"$PY" -m dev_server.manage ensure-dev-admins
cd "$ROOT"
trap 'kill 0' EXIT INT TERM
(cd apps/admin-portal && UNIVERSE_ALLOW_MOCK=1 "$PY" -m uvicorn dev_server.app:app --port 8000 2>&1 | sed 's/^/[server] /') &
(cd apps/user-portal && pnpm exec vite --port 5173 2>&1 | sed 's/^/[user]   /') &
(cd apps/admin-portal && pnpm exec vite --port 5174 2>&1 | sed 's/^/[admin]  /') &
echo "server http://localhost:8000/docs · user http://localhost:5173 · admin http://localhost:5174"
echo "admin sign-in: see apps/admin-portal/dev_server/data/dev-admins.json"
wait
