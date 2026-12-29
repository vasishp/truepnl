from __future__ import annotations

import asyncio
from pathlib import Path

import httpx

import truepnl_contracts as c
from truepnl_api.main import app as default_app, create_app
from truepnl_telegram import evaluate_since_joined_3line_o_k


async def _run_bot_qr_webhook_suite(tmp_sqlite: Path) -> None:
    # Verify bare ASGITransport on module-level app works without explicit lifespan_context
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=default_app), base_url="http://testserver"
    ) as bare_client:
        bare_h = await bare_client.get("/api/v1/health")
        assert bare_h.status_code == 200
        assert bare_h.json()["ok"] is True

    app = create_app(env="local", sqlite_path=tmp_sqlite)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            # 1. All 10 BOT_CHECK_PRESETS at 11:30 IST
            for preset in c.BOT_CHECK_PRESETS:
                res = await client.post(
                    "/api/v1/bot/forward-check",
                    json={
                        "raw_text": preset.raw_text,
                        "forward_date_ist": preset.forward_date_ist,
                        "source_channel_title": preset.source_channel_title,
                        "eval_clock_ist": c.DEFAULT_LOCAL_REF_CLOCK_IST,
                    },
                )
                assert res.status_code == 200
                verdict = c.validate_bot_quick_check_response(res.json())
                c.assert_bns356_compliant(res.text)
                assert "\u2014" not in res.text and "\u2013" not in res.text

                if preset.preset_id == "preset_intraday_embargo_active":
                    assert verdict.verdict == "INTRADAY_EMBARGO_MASKED"
                    assert "24600" not in res.text
                    assert "132" not in res.text
                    assert "108" not in res.text
                    assert "165" not in res.text
                    assert "15:45 IST" in verdict.objective_summary_copy
                elif preset.preset_id == "preset_settled_nifty_fake_scalp":
                    assert verdict.verdict == "SETTLED_3LINE_VERDICT"
                    assert verdict.objective_summary_copy == (
                        "Tipster claimed +\u20b91,040 at \u20b9140, but real NSE candles 60s later "
                        "filled at \u20b9142.50 and closed at -\u20b93,717 after \u20b977 in taxes "
                        "(or -\u20b99,818 if held till 3:15 PM)."
                    )
                elif preset.preset_id in (
                    "preset_hdfcbank_delivery_trap",
                    "preset_corpus_indusindbk_ra_delivery",
                ):
                    assert verdict.verdict == "SETTLED_3LINE_VERDICT"
                    assert "Tipster claimed " in verdict.objective_summary_copy
                    assert "\u20b9" in verdict.objective_summary_copy
                elif preset.preset_id in (
                    "preset_corpus_nifty_paid_sl",
                    "preset_corpus_sensex_piad_sl",
                ):
                    assert verdict.verdict in ("SETTLED_3LINE_VERDICT", "NON_SIGNAL_SCAM_OR_NOISE")
                    assert "VIP_PAYWALL_FUNNEL" in verdict.scam_flags
                    assert "MISSING_EXPIRY_DATE" in verdict.danger_badges
                elif preset.preset_id == "preset_corpus_jackpot_demo_boast":
                    assert verdict.verdict == "NON_SIGNAL_SCAM_OR_NOISE"
                    assert verdict.classification == "UNVERIFIED_BOAST"
                else:
                    assert verdict.verdict == "NON_SIGNAL_SCAM_OR_NOISE"
                    assert verdict.classification == "SCAM_BAIT_ALERT"

            # Active embargo preset unlocks at 16:00 IST
            unlocked_res = await client.post(
                "/api/v1/bot/forward-check",
                json={
                    "raw_text": "BUY NIFTY 07APR 24600 CE CMP 132 SL 108 TGT 165",
                    "forward_date_ist": "2026-04-06T11:20:00+05:30",
                    "source_channel_title": "Institutional QIB Block Pool",
                    "eval_clock_ist": "2026-04-06T16:00:00+05:30",
                },
            )
            assert unlocked_res.status_code == 200
            assert unlocked_res.json()["verdict"] == "SETTLED_3LINE_VERDICT"

            # Novel ad-hoc tip + promo noise
            novel_res = await client.post(
                "/api/v1/bot/forward-check",
                json={
                    "raw_text": "BUY NIFTY 31MAR 24500 CE CMP 142 SL 112 TGT 155",
                    "forward_date_ist": "2026-03-31T10:15:00+05:30",
                    "source_channel_title": "Ad-Hoc Test Desk",
                },
            )
            assert novel_res.status_code == 200
            assert novel_res.json()["verdict"] == "SETTLED_3LINE_VERDICT"

            noise_res = await client.post(
                "/api/v1/bot/forward-check",
                json={
                    "raw_text": "NIFTY Market View: Support S1 24100 S2 23950 Resistance R1 24500",
                    "forward_date_ist": "2026-04-02T09:10:00+05:30",
                    "source_channel_title": "Commentary Desk",
                },
            )
            assert noise_res.status_code == 200
            assert noise_res.json()["verdict"] == "NON_SIGNAL_SCAM_OR_NOISE"

            # 2. Telegram Bot Webhook auth + embargo masking
            webhook_body = {
                "update_id": 9001,
                "message": {
                    "message_id": 55,
                    "date": 1775454600,
                    "text": "BUY NIFTY 07APR 24600 CE CMP 132 SL 108 TGT 165",
                    "forward_origin": {
                        "type": "channel",
                        "date": 1775454600,
                        "chat": {"id": -1001770043210, "title": "Institutional QIB Block Pool"},
                        "message_id": 3005,
                    },
                },
            }
            assert (
                await client.post("/api/v1/webhooks/telegram-bot", json=webhook_body)
            ).status_code == 401
            assert (
                await client.post(
                    "/api/v1/webhooks/telegram-bot",
                    json=webhook_body,
                    headers={"X-Telegram-Bot-Api-Secret-Token": "wrong-token"},
                )
            ).status_code == 401

            wh_ok = await client.post(
                "/api/v1/webhooks/telegram-bot",
                json=webhook_body,
                headers={"X-Telegram-Bot-Api-Secret-Token": "truepnl-local-bot-secret"},
            )
            assert wh_ok.status_code == 200
            wh_json = wh_ok.json()
            assert wh_json["ok"] is True
            wh_v = c.validate_bot_quick_check_response(wh_json["verdict"])
            assert wh_v.verdict == "INTRADAY_EMBARGO_MASKED"
            assert "24600" not in wh_ok.text
            assert "132" not in wh_ok.text

            # 3. QR Session lowercase & uppercase simulate_step + bind + cohort snapshot + unlink
            assert (
                await client.post(
                    "/api/v1/telegram/qr-session", json={"dpdp_consent_accepted": False}
                )
            ).status_code == 400

            s1 = c.QrSessionStartResponse.model_validate(
                (
                    await client.post(
                        "/api/v1/telegram/qr-session", json={"dpdp_consent_accepted": True}
                    )
                ).json()
            )
            assert s1.status.state == "AWAITING_SCAN"
            assert (
                await client.get(
                    f"/api/v1/telegram/qr-session/{s1.qr_session_id}",
                    params={"simulate_step": "invalid_step"},
                )
            ).status_code == 400
            assert (
                await client.get("/api/v1/telegram/qr-session/qrs_missing")
            ).status_code == 404

            for step_arg, expected_state in (
                ("expire", "EXPIRED"),
                ("EXPIRED", "EXPIRED"),
                ("flood_wait", "FLOOD_WAIT_ERROR"),
                ("FLOOD_WAIT_ERROR", "FLOOD_WAIT_ERROR"),
            ):
                sx = c.QrSessionStartResponse.model_validate(
                    (
                        await client.post(
                            "/api/v1/telegram/qr-session", json={"dpdp_consent_accepted": True}
                        )
                    ).json()
                )
                stx = c.validate_qr_session_status(
                    (
                        await client.get(
                            f"/api/v1/telegram/qr-session/{sx.qr_session_id}",
                            params={"simulate_step": step_arg},
                        )
                    ).json()
                )
                assert stx.state == expected_state

            # Uppercase SCANNED_PICK_CHANNEL and lowercase scan -> bind -> cohort snapshot -> unlink
            s_bind = c.QrSessionStartResponse.model_validate(
                (
                    await client.post(
                        "/api/v1/telegram/qr-session", json={"dpdp_consent_accepted": True}
                    )
                ).json()
            )
            scan_st = c.validate_qr_session_status(
                (
                    await client.get(
                        f"/api/v1/telegram/qr-session/{s_bind.qr_session_id}",
                        params={"simulate_step": "scan"},
                    )
                ).json()
            )
            assert scan_st.state == "SCANNED_PICK_CHANNEL"

            bound_res = await client.post(
                f"/api/v1/telegram/qr-session/{s_bind.qr_session_id}/bind",
                json={"channel_id": "tg_1845120987"},
            )
            assert bound_res.status_code == 200
            bound = c.QrBoundStatus.model_validate(bound_res.json())
            assert bound.channel_id == "tg_1845120987"

            link_rec = app.state.runtime.store.get_channel_link(
                "default_local_user", "tg_1845120987"
            )
            assert link_rec is not None and link_rec.status == "ACTIVE"
            delta_0 = evaluate_since_joined_3line_o_k(
                channel_cum_3line_now=link_rec.join_cum_3line,
                link_record=link_rec,
                carry_trade_values_now=link_rec.pre_join_open_3line_by_trade,
            )
            assert delta_0 == (0.0, 0.0, 0.0)

            ch_after = c.ChannelsListApiResponse.model_validate(
                (await client.get("/api/v1/channels")).json()
            )
            assert [item.channel_id for item in ch_after.channels] == [
                "tg_1845120987",
                "tg_1987654321",
                "tg_1770043210",
                "tg_1600000001",
            ]
            assert ch_after.channels[0].is_user_linked is True

            unlink_res = await client.post(
                "/api/v1/telegram/unlink", json={"channel_id": "tg_1845120987"}
            )
            assert unlink_res.status_code == 200
            unlinked = c.UnlinkChannelResponse.model_validate(unlink_res.json())
            assert unlinked.unlinked is True
            assert unlinked.dek_destroyed is True

            ch_unlinked = c.ChannelsListApiResponse.model_validate(
                (await client.get("/api/v1/channels")).json()
            )
            assert [item.channel_id for item in ch_unlinked.channels] == [
                "tg_1987654321",
                "tg_1845120987",
                "tg_1770043210",
                "tg_1600000001",
            ]


def test_bot_qr_and_webhook_flows(tmp_path: Path) -> None:
    asyncio.run(_run_bot_qr_webhook_suite(tmp_path / "bff_bot_qr.sqlite3"))
