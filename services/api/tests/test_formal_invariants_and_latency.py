from __future__ import annotations

import asyncio
import json
from pathlib import Path
import sqlite3
import time

import httpx
import pytest

import truepnl_contracts as c
from truepnl_api.embargo_guard import EmbargoLeakageError, assert_no_embargo_leakage
from truepnl_api.main import create_app
from truepnl_quant import (
    ConservationInvariantError,
    WindowSlicer,
    verify_rupee_conservation_invariant,
    verify_since_joined_isolation_invariant,
)
from truepnl_telegram import TamperVerificationError

ALL_WINDOWS: tuple[c.WindowKey, ...] = (
    "7d",
    "30d",
    "90d",
    "Q1",
    "Q2",
    "last_100_trades",
    "since_joined",
)


async def _run_formal_invariants_and_latency(tmp_dir: Path) -> None:
    db_path = tmp_dir / "bff_formal.sqlite3"
    app = create_app(env="local", sqlite_path=db_path)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            # Invariant 1 & 2 across all 7 windows, lags {30, 60, 180}, and exclude_no_sl {false, true}
            for cid in ("tg_1987654321", "tg_1845120987", "tg_1770043210"):
                full_ledger = app.state.runtime.get_simulated_ledger(
                    cid, c.DEFAULT_LOCAL_REF_CLOCK_IST
                )
                for win in ALL_WINDOWS:
                    for lag in (30, 60, 180):
                        for ex_no_sl in (False, True):
                            r = await client.get(
                                f"/api/v1/channels/{cid}/audit",
                                params={
                                    "window": win,
                                    "lag_sec": str(lag),
                                    "exclude_no_sl": str(ex_no_sl).lower(),
                                },
                            )
                            assert r.status_code == 200
                            aud = c.validate_channel_audit_response(r.json())
                            assert isinstance(aud, c.PopulatedChannelAuditResponse)
                            verify_rupee_conservation_invariant(aud.rupee_simulator_100k)
                            if win == "since_joined":
                                slc = WindowSlicer.slice_window(
                                    full_ledger,
                                    window="since_joined",
                                    eval_clock_ist=c.DEFAULT_LOCAL_REF_CLOCK_IST,
                                    selected_lag_sec=lag,
                                    exclude_no_sl=ex_no_sl,
                                    joined_at_ist=c.DEFAULT_DEMO_JOINED_AT_IST,
                                )
                                verify_since_joined_isolation_invariant(
                                    full_ledger,
                                    slc,
                                    joined_at_ist=c.DEFAULT_DEMO_JOINED_AT_IST,
                                    eval_clock_ist=c.DEFAULT_LOCAL_REF_CLOCK_IST,
                                    selected_lag_sec=lag,
                                    exclude_no_sl=ex_no_sl,
                                )
                                assert (
                                    aud.rupee_simulator_100k.selected_realistic_ending_inr
                                    == slc.rupee_simulator_100k.selected_realistic_ending_inr
                                )

            # Invariant 4: Zero strike / target / SL / LTP leakage at 11:30 IST AND 15:35 IST
            for emb_clock in ("2026-04-06T11:30:00+05:30", "2026-04-06T15:35:00+05:30"):
                aud_emb = await client.get(
                    "/api/v1/channels/tg_1770043210/audit",
                    params={"eval_clock_ist": emb_clock},
                )
                assert aud_emb.status_code == 200
                assert aud_emb.json()["embargoed_open_trades_count"] == 1
                assert_no_embargo_leakage(
                    aud_emb.text,
                    forbidden_tokens=("24600", "132.0", "165.0", "108.0"),
                )

                prf_emb = await client.get(
                    "/api/v1/channels/tg_1770043210/trades/trd_tg_1770043210_3005_v1/proof",
                    params={"eval_clock_ist": emb_clock},
                )
                assert prf_emb.status_code == 403
                assert prf_emb.json()["detail"]["code"] == "EMBARGO_ACTIVE"

                bot_emb = await client.post(
                    "/api/v1/bot/forward-check",
                    json={
                        "raw_text": "BUY NIFTY 07APR 24600 CE CMP 132 SL 108 TGT 165",
                        "forward_date_ist": "2026-04-06T11:20:00+05:30",
                        "source_channel_title": "Institutional QIB Block Pool",
                        "eval_clock_ist": emb_clock,
                    },
                )
                assert bot_emb.status_code == 200
                assert bot_emb.json()["verdict"] == "INTRADAY_EMBARGO_MASKED"
                assert_no_embargo_leakage(
                    bot_emb.text,
                    forbidden_tokens=("24600", "132", "165", "108"),
                )

                wh_emb = await client.post(
                    "/api/v1/webhooks/telegram-bot",
                    params={"eval_clock_ist": emb_clock},
                    headers={"X-Telegram-Bot-Api-Secret-Token": "truepnl-local-bot-secret"},
                    json={
                        "update_id": 9100,
                        "message": {
                            "message_id": 60,
                            "date": 1775454600,
                            "text": "BUY NIFTY 07APR 24600 CE CMP 132 SL 108 TGT 165",
                        },
                    },
                )
                assert wh_emb.status_code == 200
                assert wh_emb.json()["verdict"]["verdict"] == "INTRADAY_EMBARGO_MASKED"
                assert_no_embargo_leakage(
                    wh_emb.text,
                    forbidden_tokens=("24600", "132", "165", "108"),
                )

            # Negative Mutation Proofs: Invariants 1 & 4 provably fail when broken
            with pytest.raises(ConservationInvariantError):
                verify_rupee_conservation_invariant(
                    c.RupeeSimulator100k(
                        effective_capital_denom_inr=100000,
                        selected_lag_sec=60,
                        claimed_ending_inr=125000,
                        selected_realistic_ending_inr=99000,
                        realistic_30s_ending_inr=99500,
                        realistic_60s_ending_inr=99000,
                        realistic_180s_ending_inr=98000,
                        took_and_forgot_1515_ending_inr=92000,
                        lag_and_slippage_loss_inr=10000,
                        brokerage_and_statutory_tax_burn_inr=5000,
                        missed_chat_exit_and_theta_loss_inr=7000,
                        reconciliation_residual_inr=11000,
                    )
                )

            with pytest.raises(EmbargoLeakageError):
                assert_no_embargo_leakage(
                    json.dumps({"leak": "NIFTY 07APR 24600 CE @ 132.0"}),
                    forbidden_tokens=("24600",),
                )

            # Benchmark: 50 warm GET /api/v1/channels/tg_1987654321/audit requests (< 120 ms p95, 0 errors)
            await client.get("/api/v1/channels/tg_1987654321/audit")
            audit_latencies_ms: list[float] = []
            for _ in range(50):
                t0 = time.perf_counter()
                resp = await client.get("/api/v1/channels/tg_1987654321/audit")
                dt_ms = (time.perf_counter() - t0) * 1000.0
                assert resp.status_code == 200
                payload = resp.json()
                assert payload["status"] == "POPULATED_AUDIT"
                assert len(payload["trades"]) >= 10
                audit_latencies_ms.append(dt_ms)
            audit_latencies_ms.sort()
            audit_p95_ms = audit_latencies_ms[int(0.95 * len(audit_latencies_ms)) - 1]
            assert audit_p95_ms < 120.0

            # Benchmark: 50 warm POST /api/v1/bot/forward-check requests (< 150 ms p95, 0 errors)
            bot_latencies_ms: list[float] = []
            for _ in range(50):
                t0 = time.perf_counter()
                b_resp = await client.post(
                    "/api/v1/bot/forward-check",
                    json={
                        "raw_text": "BUY NIFTY 31MAR 24500 CE CMP 140 SL 115 TGT 148",
                        "forward_date_ist": "2026-03-31T10:15:00+05:30",
                        "source_channel_title": "Nifty Jackpot King VIP",
                    },
                )
                dt_ms = (time.perf_counter() - t0) * 1000.0
                assert b_resp.status_code == 200
                assert b_resp.json()["verdict"] == "SETTLED_3LINE_VERDICT"
                bot_latencies_ms.append(dt_ms)
            bot_latencies_ms.sort()
            assert bot_latencies_ms[int(0.95 * len(bot_latencies_ms)) - 1] < 150.0

    # Cloud mode test: eval_clock_ist & simulate_step overrides MUST be ignored when TRUEPNL_ENV == "cloud"
    cloud_db = tmp_dir / "bff_cloud_clock.sqlite3"
    cloud_app = create_app(
        env="cloud",
        sqlite_path=cloud_db,
        use_local_adapters_for_test=True,
        cloud_wall_clock_fn=lambda: "2026-04-06T11:30:00+05:30",
    )
    async with cloud_app.router.lifespan_context(cloud_app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=cloud_app), base_url="http://testserver"
        ) as cloud_client:
            override_aud = await cloud_client.get(
                "/api/v1/channels/tg_1770043210/audit",
                params={"eval_clock_ist": "2026-04-06T16:00:00+05:30"},
            )
            assert override_aud.status_code == 200
            assert override_aud.json()["embargoed_open_trades_count"] == 1

            override_bot = await cloud_client.post(
                "/api/v1/bot/forward-check",
                json={
                    "raw_text": "BUY NIFTY 07APR 24600 CE CMP 132 SL 108 TGT 165",
                    "forward_date_ist": "2026-04-06T11:20:00+05:30",
                    "source_channel_title": "Institutional QIB Block Pool",
                    "eval_clock_ist": "2026-04-06T16:00:00+05:30",
                },
            )
            assert override_bot.status_code == 200
            assert override_bot.json()["verdict"] == "INTRADAY_EMBARGO_MASKED"

            qr_c = (
                await cloud_client.post(
                    "/api/v1/telegram/qr-session", json={"dpdp_consent_accepted": True}
                )
            ).json()
            qr_st_c = await cloud_client.get(
                f"/api/v1/telegram/qr-session/{qr_c['qr_session_id']}",
                params={"simulate_step": "scan"},
            )
            assert qr_st_c.json()["state"] == "AWAITING_SCAN"

    # Invariant 3: Mutating 1 character in SQLite message_events triggers TamperVerificationError & HTTP 500 on /health
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        "UPDATE message_events SET raw_text = raw_text || 'X' WHERE channel_id = 'tg_1987654321' AND seq_no = 2"
    )
    conn.commit()
    conn.close()

    tampered_app = create_app(env="local", sqlite_path=db_path)
    async with tampered_app.router.lifespan_context(tampered_app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=tampered_app), base_url="http://testserver"
        ) as t_client:
            assert (await t_client.get("/api/v1/health")).status_code == 500
            with pytest.raises(TamperVerificationError):
                tampered_app.state.runtime.store.verify_channel_integrity("tg_1987654321")


def test_formal_invariants_cloud_clock_and_p95_benchmark(tmp_path: Path) -> None:
    asyncio.run(_run_formal_invariants_and_latency(tmp_path))
