from __future__ import annotations

import asyncio
from pathlib import Path

import httpx
import pytest

import truepnl_contracts as c
from truepnl_api.main import create_app


async def _run_endpoint_suite(tmp_sqlite: Path) -> None:
    app = create_app(env="local", sqlite_path=tmp_sqlite)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            # 1. GET /api/v1/health + CORS preflight
            cors_res = await client.options(
                "/api/v1/health",
                headers={
                    "Origin": "http://localhost:3000",
                    "Access-Control-Request-Method": "GET",
                },
            )
            assert cors_res.status_code == 200
            assert cors_res.headers.get("access-control-allow-origin") == "http://localhost:3000"

            health_res = await client.get("/api/v1/health")
            assert health_res.status_code == 200
            health = c.HealthApiResponse.model_validate(health_res.json())
            assert health.ok is True
            assert health.env == "local"
            assert health.seeded_channels == 4
            assert health.schema_version == 1

            # 2. GET /api/v1/channels ordered is_user_linked DESC, populated DESC, channel_id DESC
            ch_res = await client.get("/api/v1/channels")
            assert ch_res.status_code == 200
            ch_list = c.ChannelsListApiResponse.model_validate(ch_res.json())
            assert [item.channel_id for item in ch_list.channels] == [
                "tg_1987654321",
                "tg_1845120987",
                "tg_1770043210",
                "tg_1600000001",
            ]
            by_id = {item.channel_id: item for item in ch_list.channels}
            assert by_id["tg_1770043210"].embargoed_open_trades_count == 1
            assert by_id["tg_1600000001"].settled_signals_count == 0
            assert by_id["tg_1600000001"].summary_90d_claimed_inr is None

            # Verify linking empty tg_1600000001 moves it to index 0, and unlinking restores order
            qr_start = c.QrSessionStartResponse.model_validate(
                (
                    await client.post(
                        "/api/v1/telegram/qr-session",
                        json={"dpdp_consent_accepted": True},
                    )
                ).json()
            )
            await client.get(
                f"/api/v1/telegram/qr-session/{qr_start.qr_session_id}",
                params={"simulate_step": "scan"},
            )
            bind_empty = await client.post(
                f"/api/v1/telegram/qr-session/{qr_start.qr_session_id}/bind",
                json={"channel_id": "tg_1600000001"},
            )
            assert bind_empty.status_code == 200
            ch_linked = c.ChannelsListApiResponse.model_validate(
                (await client.get("/api/v1/channels")).json()
            )
            assert [item.channel_id for item in ch_linked.channels] == [
                "tg_1600000001",
                "tg_1987654321",
                "tg_1845120987",
                "tg_1770043210",
            ]
            assert ch_linked.channels[0].is_user_linked is True
            await client.post(
                "/api/v1/telegram/unlink", json={"channel_id": "tg_1600000001"}
            )
            ch_restored = c.ChannelsListApiResponse.model_validate(
                (await client.get("/api/v1/channels")).json()
            )
            assert [item.channel_id for item in ch_restored.channels] == [
                "tg_1987654321",
                "tg_1845120987",
                "tg_1770043210",
                "tg_1600000001",
            ]

            # 3. GET /api/v1/channels/{channel_id}/audit across all 4 seed channels
            # Channel 1: tg_1987654321 relational invariants
            a1_res = await client.get("/api/v1/channels/tg_1987654321/audit")
            assert a1_res.status_code == 200
            a1 = c.validate_channel_audit_response(a1_res.json())
            assert isinstance(a1, c.PopulatedChannelAuditResponse)
            sim1 = a1.rupee_simulator_100k
            assert sim1.claimed_ending_inr > 120_000.0
            assert 100_000.0 > sim1.realistic_60s_ending_inr > sim1.took_and_forgot_1515_ending_inr
            assert abs(sim1.reconciliation_residual_inr) <= 0.02
            assert a1.forensic_5_badges.badge_1_edit_delete.retroactive_edit_count >= 2
            assert a1.forensic_5_badges.badge_1_edit_delete.deleted_losing_count >= 2
            assert a1.unparsed_media.unparsed_media_call_rate_pct > 20.0
            assert a1.forensic_5_badges.badge_5_scam_and_sebi.sebi_status == "SEBI_IMPERSONATION_MISMATCH"
            assert "kingtips@okaxis" in a1.forensic_5_badges.badge_5_scam_and_sebi.detected_upi_handles
            assert "superprofile.bio" in a1.forensic_5_badges.badge_5_scam_and_sebi.vip_paywall_domains
            for req_badge in (
                "STOCK_OPTION_PHYSICAL_DELIVERY_TRAP",
                "BTST_GAP_THROUGH_SL",
                "AVERAGING_DOWN_NO_SL",
                "OTM_EXPIRY_WIPEOUT",
                "HERO_ZERO_LOTTERY",
                "MISSING_EXPIRY_DATE",
                "DISQUALIFIED_FORWARDED_CALL",
            ):
                assert a1.danger_counts[req_badge] >= 1

            # Channel 2: tg_1845120987 relational invariants
            a2_res = await client.get("/api/v1/channels/tg_1845120987/audit")
            assert a2_res.status_code == 200
            a2 = c.validate_channel_audit_response(a2_res.json())
            assert isinstance(a2, c.PopulatedChannelAuditResponse)
            sim2 = a2.rupee_simulator_100k
            assert (
                sim2.claimed_ending_inr
                > sim2.realistic_60s_ending_inr
                > sim2.took_and_forgot_1515_ending_inr
                > 100_000.0
            )
            assert a2.forensic_5_badges.badge_5_scam_and_sebi.sebi_status == "REGISTRY_MATCH"

            # Channel 3: tg_1770043210 dynamic clock 11:30 IST vs 16:00 IST
            a3_1130_res = await client.get("/api/v1/channels/tg_1770043210/audit")
            assert a3_1130_res.status_code == 200
            a3_1130 = c.validate_channel_audit_response(a3_1130_res.json())
            assert isinstance(a3_1130, c.PopulatedChannelAuditResponse)
            assert a3_1130.embargoed_open_trades_count == 1
            assert any(t.kind == "EMBARGOED_INTRADAY_TRADE" for t in a3_1130.trades)

            a3_1600_res = await client.get(
                "/api/v1/channels/tg_1770043210/audit",
                params={"eval_clock_ist": "2026-04-06T16:00:00+05:30"},
            )
            assert a3_1600_res.status_code == 200
            a3_1600 = c.validate_channel_audit_response(a3_1600_res.json())
            assert isinstance(a3_1600, c.PopulatedChannelAuditResponse)
            assert a3_1600.embargoed_open_trades_count == 0
            assert all(t.kind == "SETTLED_INSPECTABLE_TRADE" for t in a3_1600.trades)

            # Channel 4: tg_1600000001 EMPTY_CHANNEL
            a4_res = await client.get("/api/v1/channels/tg_1600000001/audit")
            assert a4_res.status_code == 200
            a4 = c.validate_channel_audit_response(a4_res.json())
            assert isinstance(a4, c.EmptyChannelAuditResponse)
            assert a4.status == "EMPTY_CHANNEL"

            # Audit 400 / 404 + default since_joined joined_at
            sj_res = await client.get(
                "/api/v1/channels/tg_1987654321/audit",
                params={"window": "since_joined"},
            )
            assert sj_res.status_code == 200
            sj = c.validate_channel_audit_response(sj_res.json())
            assert isinstance(sj, c.PopulatedChannelAuditResponse)
            assert sj.effective_joined_at_ist == c.DEFAULT_DEMO_JOINED_AT_IST

            assert (
                await client.get(
                    "/api/v1/channels/tg_1987654321/audit", params={"window": "bad_win"}
                )
            ).status_code == 400
            assert (
                await client.get(
                    "/api/v1/channels/tg_1987654321/audit", params={"lag_sec": "45"}
                )
            ).status_code == 400
            assert (
                await client.get(
                    "/api/v1/channels/tg_1987654321/audit",
                    params={"window": "since_joined", "joined_at": "not-a-timestamp"},
                )
            ).status_code == 400
            assert (await client.get("/api/v1/channels/tg_9999999999/audit")).status_code == 404

            # 4 & 5. Proof + Dispute endpoints (noforwards masking, edit/delete events, non-destructive dispute)
            tampered_tid = "trd_tg_1987654321_1005_v1"
            prf_res = await client.get(
                f"/api/v1/channels/tg_1987654321/trades/{tampered_tid}/proof"
            )
            assert prf_res.status_code == 200
            prf = c.TradeTamperAndCostProof.model_validate(prf_res.json())
            assert prf.noforwards_active is True
            ev_types = [ev.event_type for ev in prf.events]
            assert "MESSAGE_CREATED" in ev_types
            assert "MESSAGE_EDITED" in ev_types
            assert "MESSAGE_DELETED" in ev_types
            created_ev = next(ev for ev in prf.events if ev.event_type == "MESSAGE_CREATED")
            edited_ev = next(ev for ev in prf.events if ev.event_type == "MESSAGE_EDITED")
            assert edited_ev.observed_at_ist > created_ev.observed_at_ist

            prf_1007 = c.TradeTamperAndCostProof.model_validate(
                (
                    await client.get(
                        "/api/v1/channels/tg_1987654321/trades/trd_tg_1987654321_1007_v1/proof"
                    )
                ).json()
            )
            c_1007 = next(ev for ev in prf_1007.events if ev.event_type == "MESSAGE_CREATED")
            e_1007 = next(ev for ev in prf_1007.events if ev.event_type == "MESSAGE_EDITED")
            assert c_1007.observed_at_ist == "2026-03-24T13:30:00+05:30"
            assert e_1007.observed_at_ist == "2026-03-24T15:00:00+05:30"
            assert all(ev.is_text_masked_for_noforwards is True for ev in prf.events)
            assert all(
                ev.raw_text_or_masked
                == "[Protected channel content masked due to Telegram noforwards setting]"
                for ev in prf.events
            )
            orig_pnl = prf.realistic_60s_net_pnl_inr

            # Unmasked channel proof (tg_1845120987 has noforwards_default=False)
            alpha_tid = next(
                t.trade_id for t in a2.trades if t.kind == "SETTLED_INSPECTABLE_TRADE"
            )
            alpha_prf_res = await client.get(
                f"/api/v1/channels/tg_1845120987/trades/{alpha_tid}/proof"
            )
            assert alpha_prf_res.status_code == 200
            alpha_prf = c.TradeTamperAndCostProof.model_validate(alpha_prf_res.json())
            assert alpha_prf.noforwards_active is False
            assert any(ev.is_text_masked_for_noforwards is False for ev in alpha_prf.events)

            # Embargoed trade proof returns 403 EMBARGO_ACTIVE at 11:30 IST, 200 at 16:00 IST
            emb_tid = next(
                t.trade_id for t in a3_1130.trades if t.kind == "EMBARGOED_INTRADAY_TRADE"
            )
            emb_prf_403 = await client.get(
                f"/api/v1/channels/tg_1770043210/trades/{emb_tid}/proof"
            )
            assert emb_prf_403.status_code == 403
            assert emb_prf_403.json()["detail"]["code"] == "EMBARGO_ACTIVE"

            emb_prf_200 = await client.get(
                f"/api/v1/channels/tg_1770043210/trades/{emb_tid}/proof",
                params={"eval_clock_ist": "2026-04-06T16:00:00+05:30"},
            )
            assert emb_prf_200.status_code == 200

            # POST /dispute preserves realistic_60s_net_pnl_inr and flags is_disputed_parse=True
            disp_res = await client.post(
                f"/api/v1/channels/tg_1987654321/trades/{tampered_tid}/dispute",
                json={"admin_or_user_note": "Admin claims partial booking applied to entire lot."},
            )
            assert disp_res.status_code == 200
            disp = c.DisputeNoteResponse.model_validate(disp_res.json())
            assert disp.preserved_realistic_net_pnl_inr == orig_pnl

            prf_after = c.TradeTamperAndCostProof.model_validate(
                (
                    await client.get(
                        f"/api/v1/channels/tg_1987654321/trades/{tampered_tid}/proof"
                    )
                ).json()
            )
            assert prf_after.is_disputed_parse is True
            assert "Admin claims partial booking applied to entire lot." in prf_after.dispute_notes
            assert prf_after.realistic_60s_net_pnl_inr == orig_pnl

            a1_after = c.validate_channel_audit_response(
                (await client.get("/api/v1/channels/tg_1987654321/audit")).json()
            )
            assert isinstance(a1_after, c.PopulatedChannelAuditResponse)
            row_after = next(t for t in a1_after.trades if t.trade_id == tampered_tid)
            assert row_after.kind == "SETTLED_INSPECTABLE_TRADE"
            assert row_after.is_disputed_parse is True
            assert row_after.realistic_net_pnl_inr == orig_pnl


def test_core_endpoints_and_seed_contracts(tmp_path: Path) -> None:
    asyncio.run(_run_endpoint_suite(tmp_path / "bff_core.sqlite3"))
