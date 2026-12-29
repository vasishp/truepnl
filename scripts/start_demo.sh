#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

SMOKE_TEST=0
for arg in "$@"; do
  case "${arg}" in
    --smoke-test)
      SMOKE_TEST=1
      ;;
    -h|--help)
      echo "Usage: ./scripts/start_demo.sh [--smoke-test]"
      exit 0
      ;;
    *)
      echo "[TrueP&L] Unknown argument: ${arg}" >&2
      echo "Usage: ./scripts/start_demo.sh [--smoke-test]" >&2
      exit 2
      ;;
  esac
done

API_HOST="127.0.0.1"
API_PORT="${API_PORT:-8080}"
WEB_HOST="127.0.0.1"
WEB_PORT="${WEB_PORT:-3000}"
API_URL="http://${API_HOST}:${API_PORT}"
WEB_URL="http://${WEB_HOST}:${WEB_PORT}"

TMP_DEMO_DIR="$(mktemp -d "${TMPDIR:-/tmp}/truepnl_demo.XXXXXX")"
SQLITE_DB_PATH="${TMP_DEMO_DIR}/truepnl_demo.sqlite3"
API_LOG="${TMP_DEMO_DIR}/fastapi.log"
WEB_LOG="${TMP_DEMO_DIR}/nextjs.log"
API_PID=""
WEB_PID=""
CLEANED_UP=0

cleanup() {
  local exit_code=$?
  if [[ "${CLEANED_UP}" -eq 1 ]]; then
    return
  fi
  CLEANED_UP=1
  trap - EXIT INT TERM

  if [[ -n "${WEB_PID}" ]] && kill -0 "${WEB_PID}" 2>/dev/null; then
    kill "${WEB_PID}" 2>/dev/null || true
    wait "${WEB_PID}" 2>/dev/null || true
  fi
  if [[ -n "${API_PID}" ]] && kill -0 "${API_PID}" 2>/dev/null; then
    kill "${API_PID}" 2>/dev/null || true
    wait "${API_PID}" 2>/dev/null || true
  fi
  rm -rf "${TMP_DEMO_DIR}" 2>/dev/null || true
  exit "${exit_code}"
}
trap cleanup EXIT INT TERM

ensure_port_free() {
  local port="$1"
  local pids
  pids="$(lsof -tiTCP:"${port}" -sTCP:LISTEN 2>/dev/null || true)"
  if [[ -z "${pids}" ]]; then
    return 0
  fi
  for pid in ${pids}; do
    local cmd
    cmd="$(ps -p "${pid}" -o command= 2>/dev/null || true)"
    if [[ "${cmd}" == *"truepnl_api"* ]] || [[ "${cmd}" == *"next"* ]]; then
      echo "[Preflight] Stopping stale local server on :${port} (PID ${pid})"
      kill "${pid}" 2>/dev/null || true
      sleep 1
    else
      echo "[Preflight] ERROR: Port ${port} is already bound by PID ${pid}: ${cmd}" >&2
      return 1
    fi
  done
  if lsof -tiTCP:"${port}" -sTCP:LISTEN >/dev/null 2>&1; then
    echo "[Preflight] ERROR: Port ${port} did not release cleanly." >&2
    return 1
  fi
}

echo "[1/4] Verifying Python virtualenv and Next.js dependencies..."
if [[ ! -x ".venv/bin/uvicorn" ]] || [[ ! -x ".venv/bin/python" ]]; then
  echo "[Preflight] ERROR: Missing .venv/bin/uvicorn or .venv/bin/python in ${ROOT_DIR}/.venv" >&2
  exit 1
fi
if [[ ! -d "apps/web/node_modules" ]]; then
  echo "[Preflight] ERROR: Missing apps/web/node_modules. Run 'npm --prefix apps/web install' first." >&2
  exit 1
fi

if [[ ! -f "apps/web/.next/BUILD_ID" ]]; then
  echo "[2/4] apps/web/.next/BUILD_ID not found. Building Next.js production bundle..."
  NEXT_PUBLIC_TRUEPNL_ENV="local" NEXT_PUBLIC_API_BASE_URL="${API_URL}" npm --prefix apps/web run build
else
  echo "[2/4] Next.js production bundle verified (BUILD_ID=$(cat apps/web/.next/BUILD_ID))."
fi

ensure_port_free "${API_PORT}"
ensure_port_free "${WEB_PORT}"

export PYTHONPATH="${ROOT_DIR}/packages/contracts/py:${ROOT_DIR}/packages/quant_engine:${ROOT_DIR}/packages/parser_fsm:${ROOT_DIR}/packages/telegram_archive:${ROOT_DIR}/services/api${PYTHONPATH:+:${PYTHONPATH}}"
export TRUEPNL_ENV="local"
export TRUEPNL_SQLITE_PATH="${SQLITE_DB_PATH}"
export TRUEPNL_LOCAL_REF_CLOCK_IST="${TRUEPNL_LOCAL_REF_CLOCK_IST:-2026-04-06T11:30:00+05:30}"
export NEXT_PUBLIC_TRUEPNL_ENV="local"
export NEXT_PUBLIC_API_BASE_URL="${API_URL}"
export NODE_PATH="${ROOT_DIR}/apps/web/node_modules${NODE_PATH:+:${NODE_PATH}}"

echo "[3/4] Starting FastAPI BFF (${API_URL}) and Next.js UI (${WEB_URL})..."
.venv/bin/uvicorn truepnl_api.main:app \
  --host "${API_HOST}" \
  --port "${API_PORT}" \
  >"${API_LOG}" 2>&1 &
API_PID=$!

API_OK=0
for _ in $(seq 1 60); do
  if curl -fsS "${API_URL}/api/v1/health" 2>/dev/null | grep -q '"ok":true'; then
    API_OK=1
    break
  fi
  sleep 0.5
done
if [[ "${API_OK}" -ne 1 ]]; then
  echo "[Startup] ERROR: FastAPI failed readiness check at ${API_URL}/api/v1/health" >&2
  cat "${API_LOG}" >&2 || true
  exit 1
fi

npm --prefix apps/web run start -- --hostname "${WEB_HOST}" --port "${WEB_PORT}" >"${WEB_LOG}" 2>&1 &
WEB_PID=$!

WEB_OK=0
for _ in $(seq 1 60); do
  if curl -fsS "${WEB_URL}/" 2>/dev/null | grep -q 'TrueP'; then
    WEB_OK=1
    break
  fi
  sleep 0.5
done
if [[ "${WEB_OK}" -ne 1 ]]; then
  echo "[Startup] ERROR: Next.js failed readiness check at ${WEB_URL}/" >&2
  cat "${WEB_LOG}" >&2 || true
  exit 1
fi

echo "[4/4] TrueP&L Hermetic Demo Stack is LIVE!"
cat <<EOF

+---------------------------------------------------------------------------------------------+
| TrueP&L Judge Demo Endpoints (Hermetic Local Mode | Ref Clock: 2026-04-06T11:30:00+05:30)   |
+-----------------------------------------+---------------------------------------------------+
| Route                                   | URL                                               |
+-----------------------------------------+---------------------------------------------------+
| Landing & Channel Directory             | http://localhost:${WEB_PORT}                             |
| Nifty Jackpot King VIP (3-Line Audit)   | http://localhost:${WEB_PORT}/channels/tg_1987654321      |
| Alpha Quant Index Desk (SEBI RA Bench)  | http://localhost:${WEB_PORT}/channels/tg_1845120987      |
| Institutional QIB Pool (15:45 Embargo)  | http://localhost:${WEB_PORT}/channels/tg_1770043210      |
| @TruePnLBot 5s Forward-a-Tip Verifier   | http://localhost:${WEB_PORT}/tip-check                   |
| FastAPI BFF Health & Seed Telemetry     | http://localhost:${API_PORT}/api/v1/health               |
+-----------------------------------------+---------------------------------------------------+
EOF

if [[ "${SMOKE_TEST}" -eq 1 ]]; then
  API_STATUS="$(curl -s -o /dev/null -w '%{http_code}' "${API_URL}/api/v1/health")"
  WEB_STATUS="$(curl -s -o /dev/null -w '%{http_code}' "${WEB_URL}/")"
  echo "[Smoke Test] Health HTTP ${API_STATUS} | Web HTTP ${WEB_STATUS}"
  if [[ "${API_STATUS}" != "200" ]] || [[ "${WEB_STATUS}" != "200" ]]; then
    echo "[Smoke Test] FAILED: Expected HTTP 200 on both endpoints." >&2
    exit 1
  fi
  echo "[Smoke Test] PASSED: Cleanly shutting down child PIDs (${API_PID}, ${WEB_PID}) and temp SQLite."
  exit 0
fi

echo "Press Ctrl+C to stop both servers and clean temporary SQLite storage."
wait "${API_PID}" "${WEB_PID}"
