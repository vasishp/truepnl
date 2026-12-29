"""Shared @TruePnLBot 5-second forward-check service for REST and Telegram Bot webhook."""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal, ROUND_HALF_UP

import truepnl_contracts as c
from truepnl_parser import (
    HARD_NON_SIGNAL_SCAM_CATEGORIES,
    TradeLifecycleFSM,
    scan_scam_and_sebi,
)
from truepnl_quant import QuantExecutionEngine, format_ist_iso, parse_ist_datetime

from .bootstrap import BffRuntimeState
from .embargo_guard import EmbargoGuard

_SCAM_FLAG_PLAIN_LABELS: dict[str, str] = {
    "MALICIOUS_APK": "a sideloaded .apk app file",
    "FAKE_QIB_IPO_PORTAL": "an unverified QIB block-allotment claim",
    "PRIVATE_UPI_COLLECTION": "a personal non-@valid UPI handle",
    "ACCOUNT_HANDLING_PROFIT_SHARE": "prohibited account-handling or profit-sharing",
    "OFF_PLATFORM_REDIRECT": "an off-platform WhatsApp or DM redirect",
    "COORDINATED_BULK_PUMP": "a coordinated bulk-sell exit alert",
    "GUARANTEED_RETURN_BAIT": "guaranteed-return promises",
    "VIP_PAYWALL_FUNNEL": "a paid VIP upsell funnel",
}


def _format_indian_int(value: int) -> str:
    digits = str(abs(int(value)))
    if len(digits) <= 3:
        return digits
    last_three = digits[-3:]
    prefix = digits[:-3]
    groups: list[str] = []
    while len(prefix) > 2:
        groups.append(prefix[-2:])
        prefix = prefix[:-2]
    if prefix:
        groups.append(prefix)
    groups.reverse()
    return f"{','.join(groups)},{last_three}"


def _round_half_up_int(value: float) -> int:
    dec = Decimal(str(value))
    sign = -1 if dec < 0 else 1
    rounded_abs = int(abs(dec).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return sign * rounded_abs


def _format_signed_rupee_int(value: float) -> str:
    rounded = _round_half_up_int(value)
    if rounded > 0:
        return f"+\u20b9{_format_indian_int(rounded)}"
    if rounded < 0:
        return f"-\u20b9{_format_indian_int(abs(rounded))}"
    return "\u20b90"


def _format_unsigned_rupee_int(value: float) -> str:
    rounded = abs(_round_half_up_int(value))
    return f"\u20b9{_format_indian_int(rounded)}"


def _format_price_inr(value: float) -> str:
    quantized = abs(Decimal(str(value))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if quantized == quantized.to_integral_value():
        return f"\u20b9{_format_indian_int(int(quantized))}"
    whole_str, frac_str = f"{quantized:.2f}".split(".")
    return f"\u20b9{_format_indian_int(int(whole_str))}.{frac_str}"


def _exchange_label_for_segment(segment: c.Segment) -> str:
    if segment == "BFO_OPTIDX":
        return "BSE"
    if segment in ("MCX_FUT", "MCX_OPT"):
        return "MCX"
    return "NSE"


def _join_plain_clauses(items: Sequence[str]) -> str:
    if not items:
        return "off-market solicitation red flags"
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return f"{', '.join(items[:-1])}, and {items[-1]}"


def _build_scam_summary_copy(scam_flags: Sequence[str]) -> str:
    clauses = [
        _SCAM_FLAG_PLAIN_LABELS[flag]
        for flag in scam_flags
        if flag in _SCAM_FLAG_PLAIN_LABELS
    ]
    joined = _join_plain_clauses(clauses)
    if "MALICIOUS_APK" in scam_flags or "PRIVATE_UPI_COLLECTION" in scam_flags:
        return (
            f"Red-flag solicitation alert: message contains {joined}. "
            "Never install .apk files or transfer money to non-@valid UPI handles. "
            "Zero trade simulated."
        )
    return (
        f"Red-flag solicitation alert: message contains {joined}, "
        "outside SEBI-regulated research channels. Zero trade simulated."
    )


def _build_settled_summary_copy(
    rec: c.TradeLedgerRecord,
    scam_flags: Sequence[str] = (),
) -> str:
    out60 = rec.realistic_by_lag_sec[60]
    exch = _exchange_label_for_segment(rec.segment)

    if rec.execution_status == "UNEXECUTABLE_MISSING_EXPIRY":
        if "VIP_PAYWALL_FUNNEL" in scam_flags:
            return (
                f"Skipped {rec.instrument_display}: tip hid stop-loss or targets behind a paid "
                "VIP prompt and omitted the contract expiry date. TrueP&L never guesses expiries, "
                "so \u20b90 is credited."
            )
        return (
            f"Skipped {rec.instrument_display}: tip omitted an explicit contract expiry date. "
            "TrueP&L never guesses option expiries, so \u20b90 is credited."
        )

    if rec.execution_status == "UNTRIGGERED":
        return (
            f"Tipster posted {rec.instrument_display} at {_format_price_inr(rec.claimed_entry_inr)}, "
            f"but real {exch} candles never hit that entry trigger after the post, "
            "so no trade filled (\u20b90 net)."
        )

    if rec.execution_status == "ILLIQUID_REJECTED":
        return (
            f"Skipped {rec.instrument_display}: real {exch} option liquidity was too thin "
            "to fill a standard retail lot safely at post time (\u20b90 net)."
        )

    if rec.execution_status == "DISQUALIFIED_PRE_SIGNAL_EDIT":
        return (
            f"Disqualified {rec.instrument_display}: message was edited or forwarded after "
            "the price move had already happened, so \u20b90 is credited."
        )

    claimed_pnl_s = _format_signed_rupee_int(rec.claimed_pnl_inr)
    claimed_entry_s = _format_price_inr(rec.claimed_entry_inr)
    net60_s = _format_signed_rupee_int(out60.net_pnl_inr)
    taxes_s = _format_unsigned_rupee_int(out60.cost_breakdown.total_cost_inr)
    forgot_s = _format_signed_rupee_int(rec.forgot_1515_net_pnl_inr)

    if "STOCK_OPTION_PHYSICAL_DELIVERY_TRAP" in rec.danger_badges:
        hold_clause = f"or {forgot_s} after physical-delivery margin square-off"
    elif rec.segment == "NSE_EQ_DELIVERY":
        hold_clause = f"or {forgot_s} on passive delivery hold"
    else:
        hold_clause = f"or {forgot_s} if held till 3:15 PM"

    if out60.verified_entry_fill_inr is None:
        return (
            f"Tipster claimed {claimed_pnl_s} at {claimed_entry_s}, but real {exch} candles "
            f"60s later never filled an entry and closed at {net60_s} ({hold_clause})."
        )

    fill_s = _format_price_inr(out60.verified_entry_fill_inr)
    return (
        f"Tipster claimed {claimed_pnl_s} at {claimed_entry_s}, but real {exch} candles "
        f"60s later filled at {fill_s} and closed at {net60_s} after {taxes_s} in taxes "
        f"({hold_clause})."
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
        dict.fromkeys(
            [
                *scan.scam_flags,
                *receipt.scam_flags,
                *(str(cat) for cat in candidate.scam_categories),
            ]
        )
    )

    has_hard_scam = (
        candidate.intent == "SCAM_BAIT_ALERT"
        or receipt.action_taken == "SCAM_BAIT_ALERT"
        or any(cat in HARD_NON_SIGNAL_SCAM_CATEGORIES for cat in scan.scam_categories)
        or "OFF_PLATFORM_REDIRECT" in scan.scam_categories
    )

    if has_hard_scam and receipt.spot_check_execution_input is None:
        effective_flags = merged_scam_flags or ["MALICIOUS_APK"]
        return c.BotNonSignalScamOrNoiseVerdict(
            classification="SCAM_BAIT_ALERT",
            danger_badges=[],
            scam_flags=effective_flags,
            objective_summary_copy=_build_scam_summary_copy(effective_flags),
        )

    if candidate.intent == "UNVERIFIED_BOAST":
        return c.BotNonSignalScamOrNoiseVerdict(
            classification="UNVERIFIED_BOAST",
            danger_badges=[],
            scam_flags=merged_scam_flags,
            objective_summary_copy=(
                "Hindsight profit boast (#DEMO or target-done post) with no archived "
                "entry call, strike, or stop-loss before the price move. \u20b90 return credited."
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
            objective_summary_copy=_build_settled_summary_copy(sim_rec, merged_scam_flags),
        )

    if candidate.intent == "PROMO_NOISE":
        return c.BotNonSignalScamOrNoiseVerdict(
            classification="PROMO_NOISE",
            danger_badges=[],
            scam_flags=merged_scam_flags,
            objective_summary_copy=(
                "General market commentary or promotional post with no actionable "
                "buy or sell order to audit."
            ),
        )

    missing_badges: list[c.DangerBadgeCode] = []
    if (
        "expiry" in " ".join(candidate.missing_fields).lower()
        or receipt.action_taken == "UNEXECUTABLE_MISSING_EXPIRY"
    ):
        missing_badges.append("MISSING_EXPIRY_DATE")
    if candidate.signal is not None and candidate.signal.stop_loss is None:
        missing_badges.append("MISSING_STOP_LOSS")

    return c.BotNonSignalScamOrNoiseVerdict(
        classification="UNEXECUTABLE_INCOMPLETE",
        danger_badges=missing_badges,
        scam_flags=merged_scam_flags,
        objective_summary_copy=(
            "Incomplete call: message is missing a clear instrument, buy/sell side, "
            "expiry date, or entry price, so no real market trade could fill (\u20b90 credited)."
        ),
    )
