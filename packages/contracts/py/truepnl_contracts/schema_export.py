"""Deterministic JSON Schema and cross-language parity sample exporter."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter

import truepnl_contracts as c


def build_parity_samples() -> dict[str, Any]:
    """Build canonical Pydantic-validated payloads for TS Zod cross-validation."""
    cost = c.StatutoryCostBreakdown(
        regime_id="FY26_27_BUDGET2026_APR2026_PLUS",
        brokerage_inr=40.0,
        stt_inr=31.20,
        exchange_txn_inr=14.12,
        sebi_turnover_inr=0.04,
        gst_inr=9.75,
        stamp_duty_inr=0.58,
        ancillary_dp_rms_inr=0.0,
        slippage_inr=97.50,
        total_cost_inr=95.69,
    )
    sim = c.RupeeSimulator100k(
        starting_inr=100000,
        effective_capital_denom_inr=100000.0,
        selected_lag_sec=60,
        claimed_ending_inr=131400.0,
        selected_realistic_ending_inr=87650.0,
        realistic_30s_ending_inr=90420.0,
        realistic_60s_ending_inr=87650.0,
        realistic_180s_ending_inr=82110.0,
        took_and_forgot_1515_ending_inr=71240.0,
        lag_and_slippage_loss_inr=38420.0,
        brokerage_and_statutory_tax_burn_inr=5330.0,
        missed_chat_exit_and_theta_loss_inr=16410.0,
        reconciliation_residual_inr=0.0,
    )
    badges = c.ForensicScorecard5Badges(
        badge_1_edit_delete=c.Badge1EditDelete(
            edit_delete_rate_pct=28.57,
            retroactive_edit_count=2,
            deleted_signal_count=2,
            deleted_losing_count=2,
            total_audited_signals=14,
        ),
        badge_2_fake_price=c.Badge2FakePrice(
            fake_price_mismatch_pct=21.43,
            fake_price_count=3,
            mean_entry_inflation_inr=6.5,
        ),
        badge_3_no_sl_hero_zero=c.Badge3NoSlHeroZero(
            no_sl_or_hero_zero_ratio_pct=35.71,
            missing_sl_count=3,
            hero_zero_count=2,
            averaging_down_no_sl_count=1,
            missing_expiry_quarantine_count=1,
        ),
        badge_4_brokerage_burn=c.Badge4BrokerageBurn(
            tax_and_brokerage_burn_pct_of_100k=5.33,
            tax_and_brokerage_burn_inr=5330.0,
            calls_per_trading_day=1.4,
            has_affiliate_demat_link=True,
        ),
        badge_5_scam_and_sebi=c.Badge5ScamAndSebi(
            sebi_status="SEBI_IMPERSONATION_MISMATCH",
            claimed_sebi_id="INH000099999",
            registered_entity_name=None,
            malicious_apk_count=0,
            non_valid_upi_count=1,
            detected_upi_handles=["kingtips@okaxis"],
            vip_paywall_domains=["superprofile.bio"],
        ),
    )
    media = c.UnparsedMediaTelemetry(
        unparsed_media_call_rate_pct=25.0,
        unparsed_photo_count=2,
        unparsed_voice_or_video_note_count=2,
        open_trade_celebration_sticker_count=1,
        executable_text_signal_count=15,
    )
    danger_counts: dict[c.DangerBadgeCode, int] = {
        code: (1 if idx < 9 else 0) for idx, code in enumerate(c.DANGER_BADGE_CODES)
    }
    settled_row = c.SettledInspectableTradeRow(
        trade_id="trd_tg_1987654321_1001_v1",
        signal_id="1001_v1",
        signal_ts_ist="2026-03-31T10:15:00+05:30",
        closed_ts_ist="2026-03-31T11:05:00+05:30",
        instrument_display="NIFTY 31MAR 24500 CE",
        segment="NFO_OPTIDX",
        execution_status="CLOSED",
        claimed_entry_inr=140.0,
        realistic_fill_inr=147.0,
        realistic_exit_inr=147.5,
        forgot_1515_exit_inr=92.0,
        lots=2,
        quantity=130,
        claimed_pnl_inr=1040.0,
        realistic_net_pnl_inr=-30.69,
        forgot_1515_net_pnl_inr=-7245.50,
        total_statutory_and_brokerage_inr=95.69,
        total_slippage_inr=130.0,
        is_edited_after_post=False,
        is_deleted_by_admin=False,
        is_disputed_parse=False,
        danger_badges=["FAKE_RUNNING_PRICE"],
    )
    embargo_row = c.EmbargoedIntradayTradeRow(
        trade_id="trd_tg_1770043210_3005_v1",
        signal_ts_ist="2026-04-06T11:15:00+05:30",
        embargo_until_ist="2026-04-06T15:45:00+05:30",
        segment="NFO_OPTIDX",
        danger_badges=["MISSING_STOP_LOSS"],
    )
    summary_card = c.ChannelSummaryCard(
        channel_id="tg_1987654321",
        title="Nifty Jackpot King VIP",
        handle="@niftyjackpotkingvip",
        is_demo_seed=True,
        is_user_linked=False,
        sebi_status="SEBI_IMPERSONATION_MISMATCH",
        has_scam_alert=True,
        unparsed_media_call_rate_pct=25.0,
        embargoed_open_trades_count=0,
        settled_signals_count=12,
        summary_90d_claimed_inr=131400.0,
        summary_90d_realistic_60s_inr=87650.0,
        summary_90d_forgot_1515_inr=71240.0,
    )
    audit_populated = c.PopulatedChannelAuditResponse(
        channel_id="tg_1987654321",
        title="Nifty Jackpot King VIP",
        handle="@niftyjackpotkingvip",
        is_demo_seed=True,
        is_user_linked=False,
        window="90d",
        effective_joined_at_ist=None,
        reaction_lag_sec=60,
        exclude_no_sl=False,
        embargoed_open_trades_count=0,
        has_stream_gap_warning=False,
        latest_chain_head_sha256="a" * 64,
        worm_merkle_root_sha256="b" * 64,
        rupee_simulator_100k=sim,
        max_drawdown_realistic_pct=18.4,
        max_drawdown_forgot_pct=29.8,
        series=[
            c.ThreeLineSeriesPoint(
                date_ist="2026-03-31",
                claimed_balance_inr=131400.0,
                realistic_balance_inr=87650.0,
                forgot_1515_balance_inr=71240.0,
                peak_open_capital_inr=40000.0,
            )
        ],
        forensic_5_badges=badges,
        unparsed_media=media,
        danger_counts=danger_counts,
        trades=[settled_row, embargo_row],
    )
    audit_empty = c.EmptyChannelAuditResponse(
        channel_id="tg_1600000001",
        title="Newly Linked VIP Room",
        handle="@newlylinkedvip",
        sebi_status="UNREGISTERED",
        last_ingested_at_ist="2026-04-06T09:00:00+05:30",
        message_events_count=1,
        latest_chain_head_sha256="c" * 64,
    )
    proof = c.TradeTamperAndCostProof(
        trade_id="trd_tg_1987654321_1001_v1",
        channel_id="tg_1987654321",
        instrument_display="NIFTY 31MAR 24500 CE",
        execution_status="CLOSED",
        noforwards_active=False,
        is_disputed_parse=False,
        dispute_notes=[],
        events=[
            c.ArchivedEventProofItem(
                event_id="1001_MESSAGE_CREATED_0",
                seq_no=2,
                event_type="MESSAGE_CREATED",
                observed_at_ist="2026-03-31T10:15:00+05:30",
                raw_text_or_masked="BUY NIFTY 31MAR 24500 CE CMP 140 SL 115 TGT 148",
                is_text_masked_for_noforwards=False,
                prev_event_hash="0" * 64,
                event_sha256="d" * 64,
            )
        ],
        merkle_root_sha256="e" * 64,
        merkle_siblings=[c.MerkleSiblingItem(position="RIGHT", hash_hex="f" * 64)],
        cost_breakdown=cost,
        claimed_pnl_inr=1040.0,
        realistic_60s_net_pnl_inr=-30.69,
        forgot_1515_net_pnl_inr=-7245.50,
    )
    bot_req = c.BotForwardCheckRequest(
        raw_text="BUY NIFTY 31MAR 24500 CE CMP 140 SL 115 TGT 148",
        forward_date_ist="2026-03-31T10:15:00+05:30",
        source_channel_title="Nifty Jackpot King VIP",
        eval_clock_ist="2026-04-06T11:30:00+05:30",
    )
    bot_settled = c.BotSettled3LineVerdict(
        instrument_display="NIFTY 31MAR 24500 CE",
        execution_status="CLOSED",
        claimed_entry_inr=140.0,
        realistic_60s_fill_inr=147.0,
        claimed_pnl_inr=1040.0,
        realistic_60s_net_pnl_inr=-30.69,
        forgot_1515_net_pnl_inr=-7245.50,
        statutory_and_brokerage_inr=95.69,
        danger_badges=["FAKE_RUNNING_PRICE"],
        scam_flags=[],
        objective_summary_copy=(
            "Exchange 1-minute candle at post timestamp traded at INR 146.50 vs INR 140.00 "
            "claimed entry. After t+60s entry lag, half-spread slippage, and statutory fees, "
            "an INR 20,000 paper slot closed at -INR 30.69."
        ),
    )
    bot_embargoed = c.BotIntradayEmbargoMaskedVerdict(
        embargo_lifts_at_ist="2026-04-06T15:45:00+05:30",
        fake_running_price_detected=False,
        danger_badges=[],
        scam_flags=[],
        sebi_status="UNREGISTERED",
        objective_summary_copy=(
            "Active same-day intraday option levels and live LTP ticks remain redacted until "
            "15:45 IST post-market close per SEBI rules."
        ),
    )
    bot_scam = c.BotNonSignalScamOrNoiseVerdict(
        classification="SCAM_BAIT_ALERT",
        danger_badges=[],
        scam_flags=["MALICIOUS_APK", "FAKE_QIB_IPO_PORTAL", "PRIVATE_UPI_COLLECTION"],
        objective_summary_copy=(
            "Detected sideloaded .apk binary link, institutional QIB block allotment claim, "
            "and personal @okaxis UPI handle outside SEBI @valid intermediary directory."
        ),
    )

    return {
        "channel_summary_card": summary_card.model_dump(mode="json"),
        "audit_populated": audit_populated.model_dump(mode="json"),
        "audit_empty": audit_empty.model_dump(mode="json"),
        "trade_proof": proof.model_dump(mode="json"),
        "bot_request": bot_req.model_dump(mode="json"),
        "bot_settled": bot_settled.model_dump(mode="json"),
        "bot_embargoed": bot_embargoed.model_dump(mode="json"),
        "bot_scam": bot_scam.model_dump(mode="json"),
        "qr_awaiting": c.QrAwaitingScanStatus(
            qr_login_uri="tg://login?token=demo_token_abc123",
            expires_in_sec=30,
        ).model_dump(mode="json"),
        "qr_scanned": c.QrScannedPickChannelStatus(
            channels=[
                c.SanitizedChannelOption(
                    channel_id="tg_1987654321",
                    title="Nifty Jackpot King VIP",
                    handle="@niftyjackpotkingvip",
                    noforwards=True,
                )
            ]
        ).model_dump(mode="json"),
        "qr_bound": c.QrBoundStatus(
            channel_id="tg_1987654321",
            joined_at_ist="2026-03-15T11:42:00+05:30",
            quarantined_backfill_edits_count=2,
        ).model_dump(mode="json"),
        "qr_expired": c.QrExpiredStatus().model_dump(mode="json"),
        "qr_flood": c.QrFloodWaitErrorStatus(retry_after_sec=42).model_dump(mode="json"),
        "bot_presets": [p.model_dump(mode="json") for p in c.BOT_CHECK_PRESETS],
    }


def export_all_schemas(output_dir: Path | None = None) -> list[str]:
    target_dir = output_dir or c.DEFAULT_SCHEMAS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    schema_targets: list[tuple[str, Any]] = [
        ("StatutoryCostBreakdown", c.StatutoryCostBreakdown),
        ("RupeeSimulator100k", c.RupeeSimulator100k),
        ("ThreeLineSeriesPoint", c.ThreeLineSeriesPoint),
        ("ForensicScorecard5Badges", c.ForensicScorecard5Badges),
        ("UnparsedMediaTelemetry", c.UnparsedMediaTelemetry),
        ("ChannelSummaryCard", c.ChannelSummaryCard),
        ("AuditedTradeRow", c.AuditedTradeRow),
        ("ChannelAuditApiResponse", c.ChannelAuditApiResponse),
        ("ArchivedEventProofItem", c.ArchivedEventProofItem),
        ("TradeTamperAndCostProof", c.TradeTamperAndCostProof),
        ("BotForwardCheckRequest", c.BotForwardCheckRequest),
        ("BotQuickCheckResponse", c.BotQuickCheckResponse),
        ("SanitizedChannelOption", c.SanitizedChannelOption),
        ("QrSessionStatusResponse", c.QrSessionStatusResponse),
        ("RawTelegramEvent", c.RawTelegramEvent),
        ("MarketBar", c.MarketBar),
        ("SebiRegistryEntry", c.SebiRegistryEntry),
        ("SeedChannelBundle", c.SeedChannelBundle),
        ("LagExecutionOutcome", c.LagExecutionOutcome),
        ("TradeLedgerRecord", c.TradeLedgerRecord),
        ("BotCheckPreset", c.BotCheckPreset),
    ]

    written_files: list[str] = []
    for name, tp in schema_targets:
        adapter = TypeAdapter(tp)
        schema_dict = adapter.json_schema()
        fname = f"{name}.schema.json"
        (target_dir / fname).write_text(
            json.dumps(schema_dict, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        written_files.append(fname)

    parity_payload = build_parity_samples()
    (target_dir / "parity_samples.json").write_text(
        json.dumps(parity_payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    written_files.append("parity_samples.json")
    return written_files


if __name__ == "__main__":
    files = export_all_schemas()
    print(f"Exported {len(files)} contract schema & parity files to {c.DEFAULT_SCHEMAS_DIR}")
