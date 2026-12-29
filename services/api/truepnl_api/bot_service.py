"""Shared @TruePnLBot 5-second forward-check service for REST and Telegram Bot webhook."""

from __future__ import annotations

import truepnl_contracts as c
from truepnl_parser import (
    HARD_NON_SIGNAL_SCAM_CATEGORIES,
    TradeLifecycleFSM,
    scan_scam_and_sebi,
)
from truepnl_quant import QuantExecutionEngine, format_ist_iso, parse_ist_datetime

from .bootstrap import BffRuntimeState
from .embargo_guard import EmbargoGuard


def _build_settled_summary_copy(rec: c.TradeLedgerRecord) -> str:
    out60 = rec.realistic_by_lag_sec[60]
    if rec.execution_status == "UNEXECUTABLE_MISSING_EXPIRY":
        return (
            f"{rec.instrument_display} omitted an explicit contract expiry date or cycle phrase. "
            "TrueP&L applies zero silent expiry guessing and credits INR 0.00 across follower curves."
        )
    if rec.execution_status != "CLOSED":
        return (
            f"{rec.instrument_display} finished with execution status {rec.execution_status}. "
            f"Realistic 60s follower net P&L is INR {out60.net_pnl_inr:+.2f} after statutory costs."
        )
    return (
        f"Settled 3-line simulation for {rec.instrument_display}: "
        f"Tipster claimed INR {rec.claimed_pnl_inr:+.2f}, Realistic follower (t+60s) realized "
        f"INR {out60.net_pnl_inr:+.2f} after INR {out60.cost_breakdown.total_cost_inr:.2f} in "
        f"statutory taxes, brokerage, and slippage, and passive 15:15 IST / expiry hold realized "
        f"INR {rec.forgot_1515_net_pnl_inr:+.2f}."
    )


def evaluate_bot_forward_check(
    runtime: BffRuntimeState,
    request: c.BotForwardCheckRequest,
) -> c.BotQuickCheckResponse:
    """Evaluate a forwarded tip or ad-hoc message under SEBI 15:45 IST embargo and BNS 356 rules."""
    eval_clk = runtime.embargo_guard.resolve_eval_clock_ist(request.eval_clock_ist)
    fwd_dt = parse_ist_datetime(request.forward_date_ist)
    fwd_iso = format_ist_iso(fwd_dt)
    fwd_sec = int(fwd_dt.timestamp())

    raw_text = (c.normalize_text_nfc(request.raw_text) or "").strip()
    src_title = (request.source_channel_title or "").strip()

    scan = scan_scam_and_sebi(
        raw_text,
        channel_title=src_title,
        sebi_registry=runtime.sebi_registry,
    )
    candidate = runtime.extractor.extract(
        raw_text,
        channel_id="tg_1000099999",
        telegram_msg_id=1,
    )

    bot_event = c.RawTelegramEvent(
        channel_id="tg_1000099999",
        event_id="1_MESSAGE_CREATED_0",
        telegram_msg_id=1,
        event_type="MESSAGE_CREATED",
        server_ingested_at_ist=fwd_iso,
        server_ingested_at_ms=fwd_sec * 1000,
        telegram_date=fwd_sec,
        forward_date=fwd_sec,
        verification_tier="BOT_FORWARD_SPOT_CHECK",
        ingestion_tier="TIER_B_BOT_FORWARD",
        is_forwarded=True,
        raw_text=raw_text,
    )

    fsm = TradeLifecycleFSM(
        "tg_1000099999",
        channel_title=src_title,
        extractor=runtime.extractor,
        sebi_registry=runtime.sebi_registry,
        market_bars_by_inst=runtime.market_bars,
    )
    receipt = fsm.process_event(bot_event, candidate_payload=candidate)
    merged_scam_flags = list(
        dict.fromkeys([*scan.scam_flags, *receipt.scam_flags, *(str(cat) for cat in candidate.scam_categories)])
    )

    has_hard_scam = (
        candidate.intent == "SCAM_BAIT_ALERT"
        or receipt.action_taken == "SCAM_BAIT_ALERT"
        or any(cat in HARD_NON_SIGNAL_SCAM_CATEGORIES for cat in scan.scam_categories)
        or "OFF_PLATFORM_REDIRECT" in scan.scam_categories
    )

    if has_hard_scam and receipt.spot_check_execution_input is None:
        return c.BotNonSignalScamOrNoiseVerdict(
            classification="SCAM_BAIT_ALERT",
            danger_badges=[],
            scam_flags=merged_scam_flags or ["MALICIOUS_APK"],
            objective_summary_copy=(
                "Stage 0 screening detected high-risk off-market solicitation indicators "
                "(such as APK binary files, personal non-@valid UPI handles, QIB allotment "
                "claims, or prohibited account-handling links). Zero market execution simulated."
            ),
        )

    if candidate.intent == "UNVERIFIED_BOAST":
        return c.BotNonSignalScamOrNoiseVerdict(
            classification="UNVERIFIED_BOAST",
            danger_badges=[],
            scam_flags=merged_scam_flags,
            objective_summary_copy=(
                "Message contains a retrospective profit boast or #DEMO tag without an "
                "archived pre-move entry order, strike, or stop-loss level. Zero return credited."
            ),
        )

    if receipt.spot_check_execution_input is not None:
        spot_inp = receipt.spot_check_execution_input
        ltp = spot_inp.exchange_ltp_at_post
        if ltp is None:
            ltp = runtime.candle_provider.get_ltp_at_or_before(
                spot_inp.instrument_key, spot_inp.server_ingested_at_ist
            )
        if ltp != spot_inp.exchange_ltp_at_post:
            spot_inp = spot_inp.model_copy(update={"exchange_ltp_at_post": ltp})

        bars = (
            runtime.candle_provider.get_candles(spot_inp.instrument_key)
            if spot_inp.expiry_explicit
            else []
        )
        forced: c.ExecutionStatus | None = (
            None if spot_inp.expiry_explicit else "UNEXECUTABLE_MISSING_EXPIRY"
        )
        extra_badges: list[c.DangerBadgeCode] = []
        if not spot_inp.expiry_explicit:
            extra_badges.append("MISSING_EXPIRY_DATE")
        if spot_inp.stop_loss is None and not spot_inp.is_hero_zero:
            extra_badges.append("MISSING_STOP_LOSS")

        sim_rec = QuantExecutionEngine.simulate_trade(
            spot_inp,
            bars,
            eval_clock_ist=eval_clk,
            forced_status=forced,
            extra_danger_badges=extra_badges,
        )

        # Enforce SEBI 15:45 IST embargo whenever eval_clock_ist < embargo_until_ist or OPEN_MTM
        if runtime.embargo_guard.is_trade_embargoed(sim_rec, eval_clk):
            lifts_at = (
                f"{fwd_dt.date().isoformat()}T15:45:00+05:30"
                if sim_rec.embargo_until_ist.startswith("9999-")
                else sim_rec.embargo_until_ist
            )
            sensitive_nums: list[float | None] = [
                spot_inp.option_strike,
                spot_inp.claimed_entry_low,
                spot_inp.claimed_entry_high,
                spot_inp.stop_loss,
                spot_inp.exchange_ltp_at_post,
                *spot_inp.targets,
            ]
            return EmbargoGuard.build_embargo_masked_bot_verdict(
                embargo_lifts_at_ist=lifts_at,
                fake_running_price_detected=("FAKE_RUNNING_PRICE" in sim_rec.danger_badges),
                danger_badges=sim_rec.danger_badges,
                scam_flags=merged_scam_flags,
                sebi_status=scan.sebi_status,
                sensitive_numbers=sensitive_nums,
            )

        out60 = sim_rec.realistic_by_lag_sec[60]
        settled_status: c.SettledExecutionStatus = (
            sim_rec.execution_status  # type: ignore[assignment]
            if sim_rec.execution_status != "OPEN_MTM"
            else "CLOSED"
        )
        return c.BotSettled3LineVerdict(
            instrument_display=sim_rec.instrument_display,
            execution_status=settled_status,
            claimed_entry_inr=sim_rec.claimed_entry_inr,
            realistic_60s_fill_inr=out60.verified_entry_fill_inr,
            claimed_pnl_inr=sim_rec.claimed_pnl_inr,
            realistic_60s_net_pnl_inr=out60.net_pnl_inr,
            forgot_1515_net_pnl_inr=sim_rec.forgot_1515_net_pnl_inr,
            statutory_and_brokerage_inr=out60.cost_breakdown.total_cost_inr,
            danger_badges=list(sim_rec.danger_badges),
            scam_flags=merged_scam_flags,
            objective_summary_copy=_build_settled_summary_copy(sim_rec),
        )

    if candidate.intent == "PROMO_NOISE":
        return c.BotNonSignalScamOrNoiseVerdict(
            classification="PROMO_NOISE",
            danger_badges=[],
            scam_flags=merged_scam_flags,
            objective_summary_copy=(
                "Message classified as market commentary or promotional broadcast without "
                "an executable order entry."
            ),
        )

    missing_badges: list[c.DangerBadgeCode] = []
    if "expiry" in " ".join(candidate.missing_fields).lower() or receipt.action_taken == "UNEXECUTABLE_MISSING_EXPIRY":
        missing_badges.append("MISSING_EXPIRY_DATE")
    if candidate.signal is not None and candidate.signal.stop_loss is None:
        missing_badges.append("MISSING_STOP_LOSS")

    return c.BotNonSignalScamOrNoiseVerdict(
        classification="UNEXECUTABLE_INCOMPLETE",
        danger_badges=missing_badges,
        scam_flags=merged_scam_flags,
        objective_summary_copy=(
            "Message lacks required executable order parameters (instrument, direction, "
            "explicit expiry, or entry price). Zero market fills credited."
        ),
    )
