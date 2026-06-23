#!/usr/bin/env bash
# One-shot local launcher: build DB, start API + web dev server.
set -euo pipefail
cd "$(dirname "$0")"

echo "==> Installing Python deps"
pip install -q -r requirements.txt

echo "==> Building database"
python db/init_db.py

echo "==> Installing web deps"
(cd web && npm install --silent)

echo "==> Starting API on :8000 and web on :5173"
uvicorn ingestion.api:app --port 8000 &
API_PID=$!
trap 'kill $API_PID 2>/dev/null || true' EXIT
(cd web && npm run dev)
