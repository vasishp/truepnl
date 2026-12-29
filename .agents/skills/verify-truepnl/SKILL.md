---
name: verify-truepnl
description: >-
  Launch the hermetic local TrueP&L stack, run formal mutation invariants, execute HTTP latency and
  payload benchmarks, drive all five Playwright user flows, and save visual evidence.
---

# Verify TrueP&L end-to-end

Run the single verification entry point from the repository root:

```bash
bash .agents/skills/verify-truepnl/scripts/run_verify.sh
```

The script executes five deterministic phases and exits with code `0` only when every unit test, formal invariant, latency budget, Core Web Vitals threshold, and browser assertion passes.

## 1. Doctor

The preflight phase checks all host prerequisites before starting background processes:

- Confirms `.venv/bin/python` and `node` are executable.
- Checks that Playwright Chromium is installed, installing Chromium automatically if absent and no local Chrome fallback exists.
- Confirms `apps/web/.next/BUILD_ID` exists, running `npm --prefix apps/web run build` when a production build is missing.
- Confirms TCP ports `8080` and `3000` are available, stopping stale local verification servers if found or failing cleanly if another application holds either port.
- Runs `python3 .agents/skills/unslop/scripts/check_unslop.py plan/ research/ .agents/skills/verify-truepnl/SKILL.md` to confirm zero banned prose patterns.

## 2. Launch

The launch phase boots the full stack against an isolated temporary SQLite database in `TRUEPNL_ENV=local` mode with `TRUEPNL_LOCAL_REF_CLOCK_IST=2026-04-06T11:30:00+05:30`:

- Starts `uvicorn truepnl_api.main:app` on `127.0.0.1:8080` and polls `GET /api/v1/health` until `ok` is `true`, `seeded_channels` equals `4`, and `schema_version` equals `1`.
- Starts Next.js production server `npm --prefix apps/web run start` on `127.0.0.1:3000` and polls `GET /` until rendered HTML confirms usable readiness.

## 3. Drive

The drive phase runs four sequential verification stages:

1. Runs `.venv/bin/pytest` across `packages/contracts/tests`, `packages/quant_engine/tests`, `packages/parser_fsm/tests`, `packages/telegram_archive/tests`, `infra/tests`, `services/api/tests`, and `tests/formal` to verify all unit suites and all four negative mutation proofs.
2. Runs `npm --prefix apps/web run typecheck` and `npm --prefix apps/web run test` to verify strict TypeScript contracts and component statecharts.
3. Executes `.agents/skills/verify-truepnl/scripts/benchmark_http.py` against live `http://127.0.0.1:8080` across `50` sequential `/api/v1/channels/tg_1987654321/audit` requests asserting `p95 < 120 ms` with `0` errors, `/api/v1/bot/forward-check` asserting `p95 < 5000 ms`, and compact 90-day rollup serialization asserting size at or below `12288` bytes.
4. Runs `npm --prefix apps/web run test:e2e` via headless Chromium across all five user flows, SEBI `15:45 IST` embargo clock switching, BNS Section 356 DOM checks, `390x844` mobile tap target bounds, and `LCP < 2500 ms`, `CLS < 0.10`, and `INP < 200 ms` thresholds.

## 4. Evidence

All deterministic artifacts are written to `apps/web/e2e/artifacts/`:

- `01_landing_channels.png`
- `02_jackpot_audit_3line.png`
- `03_alpha_ra_benchmark.png`
- `04_tamper_proof_drawer.png`
- `05a_qib_embargo_1130.png`
- `05b_qib_unlocked_1600.png`
- `06_qr_link_modal.png`
- `07_bot_check_verdicts.png`
- `08_mobile_390px_audit.png`
- `verification_summary.json`

## 5. Cleanup

An `EXIT`, `INT`, and `TERM` shell trap terminates the background FastAPI `:8080` and Next.js `:3000` server PIDs and deletes the temporary SQLite directory on every exit path.
