#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
cd "$ROOT_DIR"

API_PORT=8080
WEB_PORT=3000
API_URL="http://127.0.0.1:${API_PORT}"
WEB_URL="http://127.0.0.1:${WEB_PORT}"
ARTIFACTS_DIR="${ROOT_DIR}/apps/web/e2e/artifacts"
SUMMARY_JSON="${ARTIFACTS_DIR}/verification_summary.json"
TMP_VERIFY_DIR="$(mktemp -d "${TMPDIR:-/tmp}/truepnl_verify.XXXXXX")"
SQLITE_DB_PATH="${TMP_VERIFY_DIR}/truepnl_verify.sqlite3"
API_LOG="${TMP_VERIFY_DIR}/fastapi.log"
WEB_LOG="${TMP_VERIFY_DIR}/nextjs.log"
API_PID=""
WEB_PID=""

cleanup() {
  local exit_code=$?
  if [[ -n "${WEB_PID}" ]] && kill -0 "${WEB_PID}" 2>/dev/null; then
    pkill -P "${WEB_PID}" 2>/dev/null || true
    kill "${WEB_PID}" 2>/dev/null || true
    wait "${WEB_PID}" 2>/dev/null || true
  fi
  if [[ -n "${API_PID}" ]] && kill -0 "${API_PID}" 2>/dev/null; then
    pkill -P "${API_PID}" 2>/dev/null || true
    kill "${API_PID}" 2>/dev/null || true
    wait "${API_PID}" 2>/dev/null || true
  fi
  rm -rf "${TMP_VERIFY_DIR}" 2>/dev/null || true
  exit "${exit_code}"
}
trap cleanup EXIT INT TERM

ensure_port_available() {
  local port="$1"
  local existing_pids
  existing_pids="$(lsof -nP -tiTCP:"${port}" -sTCP:LISTEN 2>/dev/null || true)"
  if [[ -z "${existing_pids}" ]]; then
    return 0
  fi
  for pid in ${existing_pids}; do
    local cmdline
    cmdline="$(ps -ww -p "${pid}" -o command= 2>/dev/null || true)"
    if [[ "${cmdline}" == *"truepnl_api"* ]] || [[ "${cmdline}" == *"next"* ]]; then
      echo "[Doctor] Cleaning stale local test process on :${port} (PID ${pid})"
      pkill -P "${pid}" 2>/dev/null || true
      kill "${pid}" 2>/dev/null || true
      sleep 1
    else
      echo "[Doctor] ERROR: Port ${port} is occupied by unrelated process PID ${pid}: ${cmdline}" >&2
      return 1
    fi
  done
  if lsof -nP -tiTCP:"${port}" -sTCP:LISTEN >/dev/null 2>&1; then
    echo "[Doctor] ERROR: Port ${port} failed to release cleanly." >&2
    return 1
  fi
}

echo "=== [1/5] Doctor: Preflight & Unslop Gate ==="
if [[ ! -x ".venv/bin/python" ]]; then
  echo "[Doctor] ERROR: Missing .venv/bin/python" >&2
  exit 1
fi
if ! command -v node >/dev/null 2>&1; then
  echo "[Doctor] ERROR: Missing node binary" >&2
  exit 1
fi

HAS_BROWSER="$(node -e '
  const fs = require("node:fs");
  const path = require("node:path");
  try {
    const pw = require(path.resolve("apps/web/node_modules/@playwright/test"));
    const p = pw.chromium.executablePath();
    if (p && fs.existsSync(p)) { process.stdout.write("playwright"); process.exit(0); }
  } catch {}
  if (fs.existsSync("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")) {
    process.stdout.write("system_chrome");
    process.exit(0);
  }
  process.stdout.write("missing");
')"
if [[ "${HAS_BROWSER}" == "missing" ]]; then
  echo "[Doctor] Installing Playwright Chromium..."
  npx --prefix apps/web playwright install chromium
else
  echo "[Doctor] Chromium engine ready (${HAS_BROWSER})"
fi

if [[ ! -f "apps/web/.next/BUILD_ID" ]] || [[ -n "$(find apps/web/src packages/contracts/ts -type f -newer apps/web/.next/BUILD_ID 2>/dev/null)" ]]; then
  echo "[Doctor] Building Next.js production bundle..."
  npm --prefix apps/web run build
fi

ensure_port_available "${API_PORT}"
ensure_port_available "${WEB_PORT}"

python3 .agents/skills/unslop/scripts/check_unslop.py \
  plan/ \
  research/ \
  .agents/skills/verify-truepnl/SKILL.md

echo "=== [2/5] Launch: Hermetic Local FastAPI (:8080) & Next.js (:3000) ==="
export PYTHONPATH="${ROOT_DIR}/packages/contracts/py:${ROOT_DIR}/packages/quant_engine:${ROOT_DIR}/packages/parser_fsm:${ROOT_DIR}/packages/telegram_archive:${ROOT_DIR}/services/api${PYTHONPATH:+:${PYTHONPATH}}"
export TRUEPNL_ENV="local"
export TRUEPNL_SQLITE_PATH="${SQLITE_DB_PATH}"
export TRUEPNL_LOCAL_REF_CLOCK_IST="2026-04-06T11:30:00+05:30"
export NEXT_PUBLIC_TRUEPNL_ENV="local"
export NEXT_PUBLIC_API_BASE_URL="${API_URL}"
export PLAYWRIGHT_BASE_URL="${WEB_URL}"
export NODE_PATH="${ROOT_DIR}/apps/web/node_modules${NODE_PATH:+:${NODE_PATH}}"

.venv/bin/python -m uvicorn truepnl_api.main:app \
  --host 127.0.0.1 \
  --port "${API_PORT}" \
  >"${API_LOG}" 2>&1 &
API_PID=$!

API_READY=0
for _ in $(seq 1 60); do
  if curl -fsS "${API_URL}/api/v1/health" 2>/dev/null | grep -q '"seeded_channels":4'; then
    API_READY=1
    break
  fi
  sleep 0.5
done
if [[ "${API_READY}" -ne 1 ]]; then
  echo "[Launch] ERROR: FastAPI BFF failed readiness check on ${API_URL}/api/v1/health" >&2
  cat "${API_LOG}" >&2 || true
  exit 1
fi
echo "[Launch] FastAPI BFF ready (PID ${API_PID})"

npm --prefix apps/web run start -- --hostname 127.0.0.1 >"${WEB_LOG}" 2>&1 &
WEB_PID=$!

WEB_READY=0
for _ in $(seq 1 60); do
  if curl -fsS "${WEB_URL}/" 2>/dev/null | grep -q 'TrueP'; then
    WEB_READY=1
    break
  fi
  sleep 0.5
done
if [[ "${WEB_READY}" -ne 1 ]]; then
  echo "[Launch] ERROR: Next.js failed readiness check on ${WEB_URL}/" >&2
  cat "${WEB_LOG}" >&2 || true
  exit 1
fi
echo "[Launch] Next.js ready (PID ${WEB_PID})"

echo "=== [3/5] Drive: Multi-Package Pytest, Formal Mutations, TS, HTTP Benchmarks & Playwright E2E ==="
rm -rf "${ARTIFACTS_DIR}"
mkdir -p "${ARTIFACTS_DIR}"

.venv/bin/pytest \
  packages/contracts/tests \
  packages/quant_engine/tests \
  packages/parser_fsm/tests \
  packages/telegram_archive/tests \
  infra/tests \
  services/api/tests \
  tests/formal \
  -q

npm --prefix apps/web run typecheck
npm --prefix apps/web run test

.venv/bin/python .agents/skills/verify-truepnl/scripts/benchmark_http.py \
  --api-url "${API_URL}" \
  --output "${SUMMARY_JSON}"

npm --prefix apps/web run test:e2e

echo "=== [4/5] Evidence: Finalize & Verify Artifacts ==="
.venv/bin/python .agents/skills/verify-truepnl/scripts/benchmark_http.py \
  --output "${SUMMARY_JSON}" \
  --finalize-evidence

ls -lh "${ARTIFACTS_DIR}"
echo "=== [5/5] Cleanup: Tear Down Background Stack (via trap) ==="
