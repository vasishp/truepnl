#!/usr/bin/env bash
set -euo pipefail

API_PORT="${INTERNAL_API_PORT:-8081}"
WEB_PORT="${PORT:-8080}"
export TRUEPNL_ENV="${TRUEPNL_ENV:-local}"
export TRUEPNL_SQLITE_PATH="${TRUEPNL_SQLITE_PATH:-/tmp/truepnl_cloudrun.sqlite3}"
export TRUEPNL_LOCAL_REF_CLOCK_IST="${TRUEPNL_LOCAL_REF_CLOCK_IST:-2026-04-06T11:30:00+05:30}"
export INTERNAL_API_UPSTREAM="http://127.0.0.1:${API_PORT}"

echo "[TrueP&L Cloud Run] Starting FastAPI BFF on 127.0.0.1:${API_PORT}..."
/opt/venv/bin/uvicorn truepnl_api.main:app \
  --host 127.0.0.1 \
  --port "${API_PORT}" &
API_PID=$!

API_READY=0
for _ in $(seq 1 60); do
  if curl -fsS "http://127.0.0.1:${API_PORT}/api/v1/health" >/dev/null 2>&1; then
    API_READY=1
    break
  fi
  sleep 0.25
done

if [[ "${API_READY}" -ne 1 ]]; then
  echo "[TrueP&L Cloud Run] ERROR: FastAPI BFF failed health check on :${API_PORT}" >&2
  kill "${API_PID}" 2>/dev/null || true
  exit 1
fi

echo "[TrueP&L Cloud Run] Starting Next.js UI on 0.0.0.0:${WEB_PORT} (proxying /api/v1/* -> ${INTERNAL_API_UPSTREAM})..."
export HOSTNAME="0.0.0.0"
export PORT="${WEB_PORT}"

if [[ -f "/app/web/apps/web/server.js" ]]; then
  exec /usr/local/bin/node /app/web/apps/web/server.js
elif [[ -f "/app/web/server.js" ]]; then
  exec /usr/local/bin/node /app/web/server.js
else
  echo "[TrueP&L Cloud Run] ERROR: Next.js standalone server.js not found under /app/web" >&2
  ls -la /app/web >&2 || true
  exit 1
fi
