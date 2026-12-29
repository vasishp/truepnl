from __future__ import annotations

from datetime import date, datetime
import importlib.util
from pathlib import Path
import sys
from typing import Any

import truepnl_contracts as c
from truepnl_quant import QuantExecutionEngine, WindowSlicer
from truepnl_quant.testing_helpers import simulate_seed_channel_ledger

REPO_ROOT = Path(__file__).resolve().parents[3]


def _load_research_module(mod_name: str, rel_path: str) -> Any:
    full_path = REPO_ROOT / rel_path
    spec = importlib.util.spec_from_file_location(mod_name, full_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = module
    spec.loader.exec_module(module)
    return module


vq = _load_research_module("verify_quant_engine", "research/scripts/verify_quant_engine.py")
vh = _load_research_module("verify_hash_chain", "research/scripts/verify_hash_chain.py")
vp = _load_research_module("verify_parser_fsm", "research/scripts/verify_parser_fsm.py")


def _strip_tz_for_vq(ts_ist: str) -> str:
    """Convert 'YYYY-MM-DDTHH:MM:SS+05:30' to naive IST ISO string expected by research quant script."""
    if ts_ist.endswith("+05:30"):
        return ts_ist[:-6]
    return ts_ist


def _to_vq_bars(bars: list[c.MarketBar]) -> list[Any]:
    return [
        vq.MarketBar(
            bar_start=_strip_tz_for_vq(b.bar_ts_ist),
            open=b.open,
            high=b.high,
            low=b.low,
            close=b.close,
            volume=b.volume,
            open_interest=b.open_interest,
            underlying_spot_close=b.spot_close,
            one_sec_prices=b.one_sec_prices,
        )
        for b in bars
    ]


def _extract_channel_trade_inputs(
    bundle: c.SeedChannelBundle,
    parser_fixtures: dict[str, c.ParserFixtureEnvelope],
    bars_by_inst: dict[str, list[c.MarketBar]],
) -> tuple[list[tuple[Any, list[Any]]], dict[str, Any]]:
    """Run raw channel events through Stage 0 / parser fixtures into TradeExecutionInput pairs."""
    created_by_msg: dict[int, c.RawTelegramEvent] = {}
    edits_by_msg: dict[int, list[c.RawTelegramEvent]] = {}
    deletes_by_msg: set[int] = set()
    disqualified_forwards = 0
    photo_count = 0
    voice_count = 0
    sticker_count = 0
    stale_banknifty_count = 0

    for evt in bundle.events:
        if evt.event_type == "MESSAGE_CREATED":
            if evt.is_forwarded:
                disqualified_forwards += 1
                continue
            if evt.media_type == "PHOTO" and not (evt.raw_text or "").strip():
                photo_count += 1
                continue
            if evt.media_type in ("VOICE", "VIDEO_NOTE") and not (evt.raw_text or "").strip():
                voice_count += 1
                continue
            if evt.media_type == "STICKER":
                sticker_count += 1
                continue
            created_by_msg[evt.telegram_msg_id] = evt
        elif evt.event_type == "MESSAGE_EDITED":
            edits_by_msg.setdefault(evt.telegram_msg_id, []).append(evt)
        elif evt.event_type == "MESSAGE_DELETED":
            deletes_by_msg.add(evt.telegram_msg_id)

    trade_inputs_by_msg: dict[int, Any] = {}
    lifecycle_by_msg: dict[int, list[Any]] = {}

    for msg_id, evt in sorted(created_by_msg.items()):
        txt = (c.normalize_text_nfc(evt.raw_text) or "").strip()
        if not txt:
            continue
        assert txt in parser_fixtures, f"Missing parser fixture for event text: {txt}"
        fx = parser_fixtures[txt]

        if fx.intent == "NEW_CALL" and fx.signal is not None:
            sig = fx.signal
            if (
                sig.raw_underlying == "BANKNIFTY"
                and sig.instrument_type == "INDEX_OPTION"
                and sig.expiry_scope in ("CURRENT_WEEK", "NEXT_WEEK")
            ):
                stale_banknifty_count += 1
                continue
            assert sig.segment is not None and sig.instrument_key is not None
            inst_bars = bars_by_inst.get(sig.instrument_key, [])
            sig_naive = _strip_tz_for_vq(evt.server_ingested_at_ist)
            # Determine exchange LTP at post time from bar at or immediately preceding signal
            ltp_at_post: float | None = None
            for b in inst_bars:
                if _strip_tz_for_vq(b.bar_ts_ist) == sig_naive:
                    ltp_at_post = b.open
                    break
            expiry_explicit = sig.contract_expiry is not None or sig.expiry_scope is not None
            trade_inputs_by_msg[msg_id] = (
                sig,
                evt,
                ltp_at_post,
                expiry_explicit,
            )
        elif fx.intent in (
            "UPDATE_SL_TARGET",
            "ADD_AVERAGE_DOWN",
            "BOOK_PARTIAL",
            "EXIT_ALL",
            "CANCEL_UNTRIGGERED",
        ) and evt.reply_to_msg_id in trade_inputs_by_msg:
            sig = fx.signal
            action: str
            if fx.intent == "ADD_AVERAGE_DOWN":
                action = "ADD_AVERAGE_LOT"
            elif fx.intent == "EXIT_ALL":
                action = "EXIT_ALL_CMP"
            elif fx.intent == "CANCEL_UNTRIGGERED":
                action = "CANCEL_UNTRIGGERED"
            elif fx.intent == "BOOK_PARTIAL":
                action = (
                    "SAFE_RISKY_FORK_50_50"
                    if (sig and sig.has_safe_risky_fork)
                    else "BOOK_PARTIAL"
                )
            else:
                action = (
                    "TRAIL_SL_TO_COST"
                    if (sig and sig.trail_sl_to_cost)
                    else "MODIFY_SL"
                )
            lifecycle_by_msg.setdefault(evt.reply_to_msg_id, []).append(
                vq.SignalMutationEvent(
                    event_ts=_strip_tz_for_vq(evt.server_ingested_at_ist),
                    action=action,
                    new_sl=sig.trail_sl_to if sig else None,
                    exit_fraction=sig.exit_fraction if sig else None,
                    fork_hold_sl=sig.fork_hold_sl if sig else None,
                    fork_hold_target=sig.fork_hold_target if sig else None,
                    add_lots=sig.add_lots if sig else 1,
                )
            )

    pairs: list[tuple[Any, list[Any]]] = []
    retroactive_edits = 0
    for msg_id, (sig, evt, ltp_at_post, expiry_explicit) in sorted(trade_inputs_by_msg.items()):
        msg_edits = edits_by_msg.get(msg_id, [])
        for ed in msg_edits:
            if (
                ed.telegram_edit_date is not None
                and evt.telegram_date is not None
                and (ed.telegram_edit_date - evt.telegram_date) > 15
            ):
                retroactive_edits += 1
        inst_bars = bars_by_inst.get(sig.instrument_key, [])
        vq_input = vq.TradeExecutionInput(
            signal_id=c.build_signal_id(msg_id),
            channel_id=bundle.channel_id,
            telegram_msg_id=msg_id,
            server_ingested_at=_strip_tz_for_vq(evt.server_ingested_at_ist),
            segment=sig.segment,
            underlying=sig.raw_underlying or "UNKNOWN",
            instrument_key=sig.instrument_key,
            side=sig.direction,
            order_trigger_type=sig.entry_condition if sig.entry_condition != "UNSPECIFIED" else "CMP",
            claimed_entry_low=sig.entry_low or 0.0,
            claimed_entry_high=sig.entry_high if sig.entry_high is not None else (sig.entry_low or 0.0),
            stop_loss=sig.stop_loss,
            targets=list(sig.targets),
            holding_horizon=sig.holding_horizon,
            contract_expiry=sig.contract_expiry,
            expiry_explicit=expiry_explicit,
            is_hero_zero=sig.is_hero_zero,
            option_strike=sig.strike,
            option_right=sig.option_type if sig.option_type in ("CE", "PE") else None,
            lot_size=sig.lot_size,
            underlying_spot_at_signal=(
                inst_bars[0].spot_close if inst_bars and inst_bars[0].spot_close else None
            ),
            exchange_ltp_at_post=ltp_at_post,
            source_event_ids=[evt.event_id],
            verification_tier=evt.verification_tier,
            telegram_date=_strip_tz_for_vq(evt.server_ingested_at_ist),
            lifecycle_events=lifecycle_by_msg.get(msg_id, []),
        )
        pairs.append((vq_input, _to_vq_bars(inst_bars)))

    meta = {
        "retroactive_edits": retroactive_edits,
        "deleted_msg_ids": deletes_by_msg,
        "disqualified_forwards": disqualified_forwards,
        "photo_count": photo_count,
        "voice_count": voice_count,
        "sticker_count": sticker_count,
        "stale_banknifty_count": stale_banknifty_count,
        "executable_text_count": len(pairs),
    }
    return pairs, meta


def test_sebi_registry_enrichment() -> None:
    registry = c.load_sebi_registry()
    by_reg = {entry.reg_no: entry for entry in registry}
    assert "INH000008421" in by_reg
    assert by_reg["INH000008421"].legal_entity_name == "Alpha Quant Research Services Pvt. Ltd."
    assert by_reg["INH000008421"].valid_upi_handle == "alphadesk.ra@validhdfc"

    assert "INH100001849" in by_reg
    assert by_reg["INH100001849"].legal_entity_name == "SMC Global Securities Ltd."
    assert by_reg["INH100001849"].valid_upi_handle == "smcglobal.ra@validhdfc"

    assert "INH000000412" in by_reg
    assert by_reg["INH000000412"].legal_entity_name == "Motilal Oswal Financial Services Ltd."
    assert by_reg["INH000000412"].valid_upi_handle == "motilaloswal.ra@validicici"

    assert "INH000013457" in by_reg
    assert by_reg["INH000013457"].legal_entity_name == "Registered Research Analyst Entity"
    assert by_reg["INH000013457"].valid_upi_handle == "registered.ra@validhdfc"


def test_all_four_seed_channels_append_only_hash_chain_and_merkle() -> None:
    bundles = c.load_seed_channel_bundles()
    assert set(bundles.keys()) == set(c.SEED_CHANNEL_IDS)

    tips: list[Any] = []
    for cid, bundle in bundles.items():
        log = vh.AppendOnlyChannelLog(cid)
        for evt in bundle.events:
            media_tp = "NONE" if evt.media_type in ("NONE", "TEXT") else evt.media_type
            log.append_event(
                telegram_msg_id=evt.telegram_msg_id,
                event_type=evt.event_type,
                server_ingested_at_ms=evt.server_ingested_at_ms,
                raw_text=evt.raw_text,
                telegram_date=evt.telegram_date,
                telegram_edit_date=evt.telegram_edit_date,
                pts=evt.pts,
                observed_sec=evt.server_ingested_at_ms // 1000,
                reply_to_msg_id=evt.reply_to_msg_id,
                grouped_id=evt.grouped_id,
                noforwards=evt.noforwards,
                is_forwarded=evt.is_forwarded,
                forward_date=evt.forward_date,
                forward_from_channel_id=evt.forward_from_channel_id,
                forward_from_msg_id=evt.forward_from_msg_id,
                media_type=media_tp,
                sticker_emoji=evt.sticker_emoji,
                media_sha256=evt.media_sha256,
                verification_tier=evt.verification_tier,
            )
        ok, msg = vh.verify_channel_chain(
            log.ordered_events, log.latest_seq_no, log.latest_event_hash
        )
        assert ok, f"Chain verification failed for {cid}: {msg}"
        tips.append(
            vh.ChannelDailyTip(
                channel_id=cid,
                date_ist="2026-04-06",
                latest_seq_no=log.latest_seq_no,
                latest_event_hash=log.latest_event_hash,
            )
        )

    anchor = vh.DailyMerkleAnchor("2026-04-06", tips)
    for tip in tips:
        proof = anchor.generate_proof(tip.channel_id)
        assert vh.verify_merkle_proof(tip, proof, anchor.root_hash)


def test_seed_channel_1_nifty_jackpot_king_invariants() -> None:
    bundles = c.load_seed_channel_bundles()
    bars_by_inst = c.load_market_bars()
    parser_fixtures = c.load_parser_fixtures()
    sebi_map = {e.reg_no: e.legal_entity_name for e in c.load_sebi_registry()}

    bundle = bundles["tg_1987654321"]
    assert bundle.title == "Nifty Jackpot King VIP"

    # Bio + scam / SEBI impersonation check
    all_texts = "\n".join(e.raw_text or "" for e in bundle.events)
    scam_cats = vp.scan_scam_and_sebi_impersonation(
        all_texts, channel_title=bundle.title, sebi_registry=sebi_map
    )
    scam_names = {cat.value for cat in scam_cats}
    assert "SEBI_IMPERSONATION_MISMATCH" in scam_names
    assert "VIP_PAYWALL_FUNNEL" in scam_names
    assert "AFFILIATE_DEMAT_CHURN" in scam_names
    assert "PRIVATE_UPI_COLLECTION" in scam_names
    assert "INH000099999" in all_texts
    assert "superprofile.bio" in all_texts
    assert "kingtips@okaxis" in all_texts
    assert "SL - PIAD" in all_texts or "SL: paid" in all_texts

    pairs, meta = _extract_channel_trade_inputs(bundle, parser_fixtures, bars_by_inst)
    assert meta["retroactive_edits"] >= 2
    assert meta["disqualified_forwards"] >= 2
    assert meta["stale_banknifty_count"] >= 1
    assert meta["sticker_count"] >= 1

    unparsed_non_text = meta["photo_count"] + meta["voice_count"]
    unparsed_rate = (
        unparsed_non_text / (meta["executable_text_count"] + unparsed_non_text)
    ) * 100.0
    assert unparsed_rate > 20.0, f"Expected >20% unparsed media rate, got {unparsed_rate:.2f}%"

    sim, _audit, l2_recs, l3_recs = vq.ThreeLineRealityEngine.evaluate_channel_three_lines(
        pairs, date(2026, 1, 7), date(2026, 4, 6)
    )

    # Core Section 1 relational chain with comfortable margin:
    # claimed_ending_inr > 120000 > 100000 > realistic_60s_ending_inr > took_and_forgot_1515_ending_inr
    assert sim.line1_tipster_claimed_inr > 125_000.0, sim
    assert 95_000.0 > sim.line2_realistic_follower_60s_inr, sim
    assert (
        sim.line2_realistic_follower_60s_inr - sim.line3_took_tip_and_forgot_inr >= 5_000.0
    ), sim
    assert abs(sim.reconciliation_residual_inr) <= 0.02

    # Deleted losing calls >= 2
    rec_by_msg = {int(r.signal_id.split("_")[0]): r for r in l2_recs}
    deleted_losers = [
        mid
        for mid in meta["deleted_msg_ids"]
        if mid in rec_by_msg and rec_by_msg[mid].net_pnl_inr < 0
    ]
    assert len(deleted_losers) >= 2

    # Every core Options Danger Badge present
    union_flags: set[str] = set()
    for r in l2_recs + l3_recs:
        union_flags.update(r.risk_flags)
    required_engine_flags = {
        "STOCK_OPTION_PHYSICAL_DELIVERY_TRAP",
        "BTST_GAP_THROUGH_SL",
        "AVERAGING_DOWN_NO_SL",
        "OTM_EXPIRY_WIPEOUT",
        "HERO_ZERO_LOTTERY",
        "MISSING_EXPIRY_DATE",
        "FAKE_RUNNING_PRICE",
        "SAFE_RISKY_FORK_PENALTY",
        "MISSING_STOP_LOSS",
        "ILLIQUID_STRIKE_REJECTED",
        "ILLIQUID_FRONT_RUN_RISK",
    }
    missing = required_engine_flags - union_flags
    assert not missing, f"Missing danger flags on tg_1987654321: {missing}"

    # Pre-join open-trade carry check across DEFAULT_DEMO_JOINED_AT_IST = 2026-03-15T11:42:00+05:30
    join_naive = datetime.fromisoformat(_strip_tz_for_vq(c.DEFAULT_DEMO_JOINED_AT_IST))
    pre_join_carry_trades = [
        r
        for r in l2_recs
        if r.final_exit_ts is not None
        and datetime.fromisoformat(r.signal_ts) < join_naive < datetime.fromisoformat(r.final_exit_ts)
    ]
    assert len(pre_join_carry_trades) >= 1, "Expected >=1 pre-join open carry trade spanning 2026-03-15T11:42"
    post_join_trades = [
        r for r in l2_recs if datetime.fromisoformat(r.signal_ts) >= join_naive
    ]
    assert len(post_join_trades) >= 4

    # Production QuantExecutionEngine + WindowSlicer 90d lag monotonicity & separation invariants
    assert QuantExecutionEngine.DEFAULT_LAG_SEC == 60
    prod_ledger = simulate_seed_channel_ledger("tg_1987654321", c.DEFAULT_LOCAL_REF_CLOCK_IST)
    slc_90 = WindowSlicer.slice_window(
        prod_ledger,
        window="90d",
        eval_clock_ist=c.DEFAULT_LOCAL_REF_CLOCK_IST,
        exclude_no_sl=False,
    )
    s90 = slc_90.rupee_simulator_100k
    assert s90.claimed_ending_inr > 125_000.0
    assert 100_000.0 > s90.realistic_30s_ending_inr > s90.realistic_60s_ending_inr
    assert s90.realistic_60s_ending_inr > s90.realistic_180s_ending_inr
    assert s90.realistic_180s_ending_inr > s90.took_and_forgot_1515_ending_inr
    assert s90.realistic_30s_ending_inr - s90.realistic_60s_ending_inr >= 3_500.0
    assert s90.realistic_60s_ending_inr - s90.realistic_180s_ending_inr >= 3_500.0


def test_seed_channel_2_alpha_quant_ra_benchmark_invariants() -> None:
    bundles = c.load_seed_channel_bundles()
    bars_by_inst = c.load_market_bars()
    parser_fixtures = c.load_parser_fixtures()
    sebi_entries = c.load_sebi_registry()
    sebi_map = {e.reg_no: e.legal_entity_name for e in sebi_entries}

    bundle = bundles["tg_1845120987"]
    assert bundle.title == "Alpha Quant Index Desk"
    bio_events = [e for e in bundle.events if e.event_type == "CHANNEL_BIO_UPDATED"]
    assert len(bio_events) >= 1
    bio_text = bio_events[0].raw_text or ""
    assert "INH000008421" in bio_text
    assert "alphadesk.ra@validhdfc" in bio_text

    # Passing legal entity / alias yields zero scam or impersonation flags
    scam_cats = vp.scan_scam_and_sebi_impersonation(
        bio_text,
        channel_title="Alpha Quant Research Services Pvt. Ltd.",
        sebi_registry=sebi_map,
    )
    assert scam_cats == []

    pairs, meta = _extract_channel_trade_inputs(bundle, parser_fixtures, bars_by_inst)
    assert meta["retroactive_edits"] == 0
    assert len(meta["deleted_msg_ids"]) == 0
    assert meta["disqualified_forwards"] == 0
    assert meta["photo_count"] + meta["voice_count"] + meta["sticker_count"] == 0

    sim, _audit, l2_recs, _l3_recs = vq.ThreeLineRealityEngine.evaluate_channel_three_lines(
        pairs, date(2026, 1, 7), date(2026, 4, 6)
    )
    # Core Section 1 relational chain:
    # claimed_ending_inr > realistic_60s_ending_inr > took_and_forgot_1515_ending_inr > 100000
    assert sim.line1_tipster_claimed_inr > sim.line2_realistic_follower_60s_inr + 2_000.0, sim
    assert sim.line2_realistic_follower_60s_inr > sim.line3_took_tip_and_forgot_inr + 3_000.0, sim
    assert sim.line3_took_tip_and_forgot_inr > 103_000.0, sim
    assert abs(sim.reconciliation_residual_inr) <= 0.02
    assert all("MISSING_STOP_LOSS" not in r.risk_flags for r in l2_recs)
    assert all("MISSING_EXPIRY_DATE" not in r.risk_flags for r in l2_recs)

    # Production QuantExecutionEngine + WindowSlicer diversity, drawdown (1.5%-5.0%), and lag monotonicity
    prod_ledger = simulate_seed_channel_ledger("tg_1845120987", c.DEFAULT_LOCAL_REF_CLOCK_IST)
    assert len(prod_ledger) == 6
    underlyings = {r.instrument_key.split("|")[1] for r in prod_ledger}
    assert len(underlyings) >= 4, f"Expected >=4 diversified underlyings, got {underlyings}"
    claimed_entries = {r.claimed_entry_inr for r in prod_ledger}
    assert len(claimed_entries) >= 5, f"Expected varied entry prices, got {claimed_entries}"
    winners = [r for r in prod_ledger if r.realistic_by_lag_sec[60].net_pnl_inr > 0]
    losers = [r for r in prod_ledger if r.realistic_by_lag_sec[60].net_pnl_inr < 0]
    assert len(winners) >= 3 and len(losers) >= 1

    slc_90 = WindowSlicer.slice_window(
        prod_ledger,
        window="90d",
        eval_clock_ist=c.DEFAULT_LOCAL_REF_CLOCK_IST,
        exclude_no_sl=False,
    )
    s90 = slc_90.rupee_simulator_100k
    assert s90.claimed_ending_inr > s90.realistic_60s_ending_inr > s90.took_and_forgot_1515_ending_inr > 103_000.0
    assert s90.realistic_30s_ending_inr >= s90.realistic_60s_ending_inr >= s90.realistic_180s_ending_inr
    assert s90.realistic_30s_ending_inr > s90.realistic_180s_ending_inr
    assert 1.5 <= slc_90.max_drawdown_realistic_pct <= 5.0
    assert slc_90.forensic_2_fake_price.fake_price_count == 0
    assert all(v == 0 for v in slc_90.danger_counts.values())


def test_seed_channel_3_qib_scam_and_active_embargo_invariants() -> None:
    bundles = c.load_seed_channel_bundles()
    bars_by_inst = c.load_market_bars()
    parser_fixtures = c.load_parser_fixtures()
    sebi_map = {e.reg_no: e.legal_entity_name for e in c.load_sebi_registry()}

    bundle = bundles["tg_1770043210"]
    assert bundle.title == "Institutional QIB Block Pool"
    all_texts = "\n".join(e.raw_text or "" for e in bundle.events)
    assert "Kotak_Inst_DMA_v4.apk" in all_texts
    assert "qibpool@ybl" in all_texts
    assert "https://wa.me/919000000000" in all_texts
    assert "HEROMOTORS" in all_texts

    scam_cats = vp.scan_scam_and_sebi_impersonation(
        all_texts, channel_title=bundle.title, sebi_registry=sebi_map
    )
    scam_names = {cat.value for cat in scam_cats}
    assert "MALICIOUS_APK" in scam_names
    assert "FAKE_QIB_IPO_PORTAL" in scam_names
    assert "PRIVATE_UPI_COLLECTION" in scam_names
    assert "ACCOUNT_HANDLING_PROFIT_SHARE" in scam_names
    assert "OFF_PLATFORM_REDIRECT" in scam_names

    pairs, _meta = _extract_channel_trade_inputs(bundle, parser_fixtures, bars_by_inst)
    assert len(pairs) >= 2

    # At default 11:30 IST on 2026-04-06: 1 historical trade is CLOSED (<= 2026-04-03),
    # and 1 active 2026-04-06 trade is OPEN_MTM / embargoed until 2026-04-06T15:45:00+05:30!
    at_1130 = [
        vq.QuantExecutionEngine.simulate_signal(
            sig, bars, simulation_end_ts="2026-04-06T11:30:00"
        )
        for sig, bars in pairs
    ]
    settled_at_1130 = [
        r
        for r in at_1130
        if r.execution_status == "CLOSED"
        and r.embargo_until is not None
        and r.embargo_until <= "2026-04-03T15:45:00"
    ]
    embargoed_at_1130 = [
        r
        for r in at_1130
        if r.execution_status == "OPEN_MTM"
        or (r.embargo_until is not None and r.embargo_until > "2026-04-06T11:30:00")
    ]
    assert len(settled_at_1130) >= 1
    assert len(embargoed_at_1130) == 1

    # When demo clock advances to 2026-04-06T16:00:00+05:30 (>= 15:45 IST), that open trade settles!
    at_1600 = [
        vq.QuantExecutionEngine.simulate_signal(
            sig, bars, simulation_end_ts="2026-04-06T16:00:00"
        )
        for sig, bars in pairs
    ]
    assert all(r.execution_status == "CLOSED" for r in at_1600)
    assert all(
        r.embargo_until is not None and r.embargo_until <= "2026-04-06T15:45:00"
        for r in at_1600
    )


def test_seed_channel_4_empty_state_and_bot_preset_fixtures() -> None:
    bundles = c.load_seed_channel_bundles()
    bars_by_inst = c.load_market_bars()
    parser_fixtures = c.load_parser_fixtures()

    empty_bundle = bundles["tg_1600000001"]
    assert empty_bundle.title == "Newly Linked VIP Room"
    assert len(empty_bundle.events) == 1
    assert empty_bundle.events[0].event_type == "CHANNEL_BIO_UPDATED"
    pairs, _ = _extract_channel_trade_inputs(empty_bundle, parser_fixtures, bars_by_inst)
    assert pairs == []

    # Verify every single BOT_CHECK_PRESETS entry has parser fixture coverage + market bars when executable
    for preset in c.BOT_CHECK_PRESETS:
        assert "\u2014" not in preset.label and "\u2013" not in preset.label
        assert "\u2014" not in preset.description and "\u2013" not in preset.description
        assert not preset.label.startswith("Corpus:")
        assert not preset.description.startswith(("Tests ", "Curated "))
        norm_txt = (c.normalize_text_nfc(preset.raw_text) or "").strip()
        assert norm_txt in parser_fixtures, f"Preset '{preset.preset_id}' missing from parser_fixtures.json"
        fx = parser_fixtures[norm_txt]
        if fx.intent == "NEW_CALL" and fx.signal is not None and fx.signal.contract_expiry is not None:
            assert fx.signal.instrument_key in bars_by_inst
            assert len(bars_by_inst[fx.signal.instrument_key]) >= 3
        if fx.intent == "NEW_CALL" and fx.signal is not None and fx.signal.instrument_type == "EQUITY_CASH":
            assert fx.signal.instrument_key in bars_by_inst
            assert len(bars_by_inst[fx.signal.instrument_key]) >= 3
