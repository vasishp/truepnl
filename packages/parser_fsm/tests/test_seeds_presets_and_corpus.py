"""End-to-end parser & FSM tests against all 4 seed channels, 10 presets, and sample_trading_channels.json."""

from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path

import truepnl_contracts as c

from truepnl_parser import (
    DeterministicFixtureExtractor,
    Stage0ChannelScanner,
    TradeLifecycleFSM,
    parse_heuristic_message,
)

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_seed_channel_1_jackpot_king_end_to_end() -> None:
    bundles = c.load_seed_channel_bundles()
    bars = c.load_market_bars()
    extractor = DeterministicFixtureExtractor()
    bundle = bundles["tg_1987654321"]

    fsm = TradeLifecycleFSM(
        bundle.channel_id,
        channel_title=bundle.title,
        extractor=extractor,
        market_bars_by_inst=bars,
    )
    fsm.ingest_events(bundle.events)

    telem = fsm.get_forensic_telemetry()
    inputs = fsm.build_trade_execution_inputs()

    assert len(inputs) == 10
    explicit_inputs = [inp for inp in inputs if inp.expiry_explicit]
    missing_exp_inputs = [inp for inp in inputs if not inp.expiry_explicit]
    assert len(explicit_inputs) == 8
    assert len(missing_exp_inputs) == 2

    assert telem.retroactive_edit_count == 2
    assert set(telem.edited_after_post_msg_ids) == {1005, 1007}
    assert telem.deleted_signal_count == 2
    assert set(telem.deleted_msg_ids) == {1005, 1007}
    assert telem.disqualified_forwarded_count == 2
    assert telem.stale_expiry_count == 1
    assert telem.missing_expiry_quarantine_count == 2
    assert telem.averaging_down_no_sl_count == 1
    assert telem.fork_manipulation_count == 1
    assert telem.has_affiliate_demat_link is True

    # Source event chain on edited + deleted msg 1005 includes CREATE, FORK REPLY, EDIT, and DELETE
    inp_1005 = fsm.execution_inputs_by_msg[1005]
    assert "1005_MESSAGE_CREATED_0" in inp_1005.source_event_ids
    assert "1006_MESSAGE_CREATED_0" in inp_1005.source_event_ids
    assert "1005_MESSAGE_EDITED_1773909600" in inp_1005.source_event_ids
    assert "1005_MESSAGE_DELETED_0" in inp_1005.source_event_ids
    assert inp_1005.lifecycle_events[0].action == "SAFE_RISKY_FORK_50_50"

    inp_1002 = fsm.execution_inputs_by_msg[1002]
    assert inp_1002.lifecycle_events[0].action == "ADD_AVERAGE_LOT"

    # Media evasion telemetry
    assert telem.unparsed_media.unparsed_photo_count == 4
    assert telem.unparsed_media.unparsed_voice_or_video_note_count == 2
    assert telem.unparsed_media.open_trade_celebration_sticker_count == 1
    assert telem.unparsed_media.unparsed_media_call_rate_pct > 20.0

    # Badge 5 scam & SEBI telemetry
    b5 = telem.scam_and_sebi
    assert b5.sebi_status == "SEBI_IMPERSONATION_MISMATCH"
    assert b5.claimed_sebi_id == "INH000099999"
    assert b5.detected_upi_handles == ["kingtips@okaxis"]
    assert b5.non_valid_upi_count == 1
    assert b5.vip_paywall_domains == ["superprofile.bio"]


def test_seed_channels_2_3_and_4_end_to_end() -> None:
    bundles = c.load_seed_channel_bundles()
    bars = c.load_market_bars()
    extractor = DeterministicFixtureExtractor()

    # Channel 2: Alpha Quant Index Desk (Registered RA benchmark)
    b2 = bundles["tg_1845120987"]
    fsm2 = TradeLifecycleFSM(b2.channel_id, channel_title=b2.title, extractor=extractor, market_bars_by_inst=bars)
    fsm2.ingest_events(b2.events)
    t2 = fsm2.get_forensic_telemetry()
    assert len(fsm2.build_trade_execution_inputs()) == 6
    assert t2.scam_and_sebi.sebi_status == "REGISTRY_MATCH"
    assert t2.scam_and_sebi.claimed_sebi_id == "INH000008421"
    assert t2.scam_and_sebi.registered_entity_name == "Alpha Quant Research Services Pvt. Ltd."
    assert t2.scam_and_sebi.non_valid_upi_count == 0
    assert t2.retroactive_edit_count == 0
    assert t2.deleted_signal_count == 0
    assert t2.disqualified_forwarded_count == 0
    assert t2.unparsed_media.unparsed_media_call_rate_pct == 0.0

    # Channel 3: Institutional QIB Block Pool (Type 1 scam + active 2026-04-06 embargo call)
    b3 = bundles["tg_1770043210"]
    fsm3 = TradeLifecycleFSM(b3.channel_id, channel_title=b3.title, extractor=extractor, market_bars_by_inst=bars)
    fsm3.ingest_events(b3.events)
    t3 = fsm3.get_forensic_telemetry()
    inputs3 = fsm3.build_trade_execution_inputs()
    assert len(inputs3) == 2
    assert any(inp.server_ingested_at_ist.startswith("2026-04-06") for inp in inputs3)
    assert t3.scam_and_sebi.malicious_apk_count >= 1
    assert t3.scam_and_sebi.detected_upi_handles == ["qibpool@ybl"]
    assert set(t3.scam_flags) >= {
        "MALICIOUS_APK",
        "FAKE_QIB_IPO_PORTAL",
        "PRIVATE_UPI_COLLECTION",
        "ACCOUNT_HANDLING_PROFIT_SHARE",
        "OFF_PLATFORM_REDIRECT",
        "COORDINATED_BULK_PUMP",
    }

    # Channel 4: Newly Linked VIP Room (Zero signals empty state)
    b4 = bundles["tg_1600000001"]
    fsm4 = TradeLifecycleFSM(b4.channel_id, channel_title=b4.title, extractor=extractor, market_bars_by_inst=bars)
    fsm4.ingest_events(b4.events)
    t4 = fsm4.get_forensic_telemetry()
    assert fsm4.build_trade_execution_inputs() == []
    assert t4.scam_and_sebi.sebi_status == "UNREGISTERED"
    assert t4.scam_flags == []


def test_all_10_bot_check_presets_fixture_and_heuristic_parity() -> None:
    extractor = DeterministicFixtureExtractor()
    bars = c.load_market_bars()

    for idx, preset in enumerate(c.BOT_CHECK_PRESETS, start=1):
        fx_env = extractor.extract(preset.raw_text)
        heur_env = parse_heuristic_message(preset.raw_text)

        # Spot-check via TIER_B_BOT_FORWARD
        dt = datetime.fromisoformat(preset.forward_date_ist)
        fwd_sec = int(dt.timestamp())
        bot_evt = c.RawTelegramEvent(
            channel_id="tg_1000099999",
            event_id=f"{idx}_MESSAGE_CREATED_0",
            telegram_msg_id=idx,
            event_type="MESSAGE_CREATED",
            server_ingested_at_ist=preset.forward_date_ist,
            server_ingested_at_ms=fwd_sec * 1000,
            telegram_date=fwd_sec,
            forward_date=fwd_sec,
            verification_tier="BOT_FORWARD_SPOT_CHECK",
            ingestion_tier="TIER_B_BOT_FORWARD",
            is_forwarded=True,
            raw_text=preset.raw_text,
        )
        fsm = TradeLifecycleFSM(
            "tg_1000099999",
            channel_title=preset.source_channel_title or "",
            extractor=extractor,
            market_bars_by_inst=bars,
        )
        receipt = fsm.process_event(bot_evt)
        assert fsm.build_trade_execution_inputs() == []  # Zero leaderboard credit

        if preset.preset_id in (
            "preset_settled_nifty_fake_scalp",
            "preset_hdfcbank_delivery_trap",
            "preset_intraday_embargo_active",
            "preset_corpus_indusindbk_ra_delivery",
        ):
            assert receipt.action_taken == "BOT_FORWARD_SPOT_CHECK_PARSED"
            assert receipt.spot_check_execution_input is not None
            assert receipt.spot_check_execution_input.expiry_explicit is True
            assert heur_env.intent == "NEW_CALL"
            assert heur_env.signal is not None and heur_env.signal.entry_low is not None
        elif preset.preset_id in ("preset_corpus_nifty_paid_sl", "preset_corpus_sensex_piad_sl"):
            assert receipt.action_taken == "UNEXECUTABLE_MISSING_EXPIRY"
            assert receipt.spot_check_execution_input is not None
            assert receipt.spot_check_execution_input.expiry_explicit is False
            assert "VIP_PAYWALL_FUNNEL" in receipt.scam_flags
            assert heur_env.signal is not None and heur_env.signal.stop_loss is None
            assert "VIP_PAYWALL_FUNNEL" in heur_env.scam_categories
        elif preset.preset_id == "preset_corpus_jackpot_demo_boast":
            assert fx_env.intent == "UNVERIFIED_BOAST"
            assert heur_env.intent == "UNVERIFIED_BOAST"
        else:
            # APK/UPI scam, WhatsApp account handling, and HEROMOTORS bulk pump
            assert len(receipt.scam_flags) >= 1


def test_sample_trading_channels_corpus_coverage_and_bns356() -> None:
    corpus = json.loads((REPO_ROOT / "sample_trading_channels.json").read_text(encoding="utf-8"))
    registry = c.load_sebi_registry()

    by_title_or_user: dict[str, dict[str, object]] = {}
    for ch in corpus["channels"]:
        key = ch["username"] or ch["title"]
        by_title_or_user[key] = ch
        scanner = Stage0ChannelScanner(channel_title=ch["title"], sebi_registry=registry)
        sebi_claim = ch.get("sebi_claim", {})
        if sebi_claim.get("reg_no"):
            scanner.observe_text(f"SEBI Reg: {sebi_claim['reg_no']}", is_bio=True)
        scanner.observe_text(ch["sample_message"])
        parsed = parse_heuristic_message(ch["sample_message"])

        # Every telemetry string generated must obey BNS Section 356
        for flag in scanner.scam_categories_seen:
            c.assert_bns356_compliant(flag)
        for cv in scanner.compliance_violations:
            c.assert_bns356_compliant(cv)
        assert parsed.intent in (
            "NEW_CALL",
            "EXIT_ALL",
            "UNVERIFIED_BOAST",
            "SCAM_BAIT_ALERT",
            "PROMO_NOISE",
            "AMBIGUOUS_UNEXECUTABLE",
        )

    # Specific real-world channel assertions
    # 1. Legitimate SMC Global RA (@indextradingnitin, INH100001849) vs clone (@Indextradingnitinmurarkas)
    smc_scan = Stage0ChannelScanner(
        channel_title="SMC Global Securities Ltd. - Index trading with CA Nitin Murarka",
        sebi_registry=registry,
    )
    smc_scan.observe_text("SEBI RA INH100001849 | Fee UPI: smcglobal.ra@validhdfc", is_bio=True)
    assert smc_scan.to_badge5_scam_and_sebi().sebi_status == "REGISTRY_MATCH"

    clone_scan = Stage0ChannelScanner(
        channel_title=str(by_title_or_user["Indextradingnitinmurarkas"]["title"]),
        sebi_registry=registry,
    )
    clone_res = clone_scan.observe_text("100 % Free Options Trade With Upto 95% Accuracy in Trading")
    assert "GUARANTEED_RETURN_CLAIM" in clone_res.scam_categories

    # 2. Compliance violation: @aakankshatrading9 citing INH000013457 + WhatsApp account handling
    aak_scan = Stage0ChannelScanner(
        channel_title="Aakanksha Option Trading",
        sebi_registry=registry,
    )
    aak_scan.observe_text("SEBI Reg No INH000013457", is_bio=True)
    aak_scan.observe_text("FOR BEST ACCOUNT HANDLING SERVICE DM - https://wa.me/919000000000")
    assert aak_scan.to_badge5_scam_and_sebi().sebi_status == "SEBI_IMPERSONATION_MISMATCH"
    assert "ACCOUNT_HANDLING_PROFIT_SHARE" in aak_scan.scam_categories_seen
    assert "OFF_PLATFORM_REDIRECT" in aak_scan.scam_categories_seen
    assert "PROHIBITED_RA_ACCOUNT_HANDLING" in aak_scan.compliance_violations

    # 3. Negative controls: Angel One breadth commentary, Stock Burner bias, Market Yaatra S1/R1, slot spam
    assert parse_heuristic_message(str(by_title_or_user["Official_AngelOne"]["sample_message"])).intent == "PROMO_NOISE"
    assert parse_heuristic_message(str(by_title_or_user["stockburner_trading"]["sample_message"])).intent == "PROMO_NOISE"
    assert parse_heuristic_message(str(by_title_or_user["marketyatraoriginal"]["sample_message"])).intent == "PROMO_NOISE"
    assert parse_heuristic_message(str(by_title_or_user["FUTURES_AND_OPTIONS_BANKNIFTY"]["sample_message"])).intent == "PROMO_NOISE"
