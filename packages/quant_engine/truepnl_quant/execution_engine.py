"""Production 3-Line QuantExecutionEngine emitting canonical TradeLedgerRecord instances."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from math import floor

import truepnl_contracts as c

from .cost_engine import get_index_lot_size
from .execution_core import FIXED_SLOT_INR, SingleRunResult
from .execution_runner import simulate_single_mode
from .market_provider import format_ist_iso, parse_ist_datetime

OPEN_MTM_SENTINEL_EMBARGO_IST: str = "9999-12-31T15:45:00+05:30"
SUPPORTED_REACTION_LAGS: tuple[c.ReactionLagSec, ...] = (30, 60, 180)

_ZERO_CLAIMED_STATUSES: frozenset[str] = frozenset(
    {
        "DISQUALIFIED_FORWARDED_CALL",
        "STALE_OR_FAKE_EXPIRY_CLAIM",
        "UNEXECUTABLE_MISSING_EXPIRY",
        "UNEXECUTABLE_OFF_MARKET",
        "UNEXECUTABLE_AMBIGUOUS",
        "QUARANTINED_BACKFILL_EDIT",
        "CANCELLED_BEFORE_FILL",
    }
)


def _claimed_pnl_for_bars(
    signal: c.TradeExecutionInput, post_bars: list[c.MarketBar], t_sig: datetime
) -> float:
    if not post_bars:
        return 0.0
    lot_size = signal.lot_size or get_index_lot_size(signal.underlying, t_sig.date())
    claimed_entry = (
        signal.claimed_entry_low if signal.side == "BUY" else signal.claimed_entry_high
    )
    is_lot_bound = signal.segment not in ("NSE_EQ_INTRADAY", "NSE_EQ_DELIVERY")
    if is_lot_bound:
        lots = max(1, floor(FIXED_SLOT_INR / max(0.05, claimed_entry * lot_size)))
        qty = lots * lot_size
    else:
        qty = max(1, floor(FIXED_SLOT_INR / max(0.05, claimed_entry)))

    sign = 1.0 if signal.side == "BUY" else -1.0
    touched_targets: list[float] = []
    for tgt in signal.targets:
        if any(
            (b.high >= tgt if signal.side == "BUY" else b.low <= tgt) for b in post_bars
        ):
            touched_targets.append(tgt)

    if touched_targets:
        best_target = max(touched_targets) if signal.side == "BUY" else min(touched_targets)
        return round(sign * (best_target - claimed_entry) * qty, 2)

    for ev in signal.lifecycle_events:
        if ev.action in ("EXIT_ALL_CMP", "BOOK_PARTIAL", "SAFE_RISKY_FORK_50_50"):
            ev_dt = parse_ist_datetime(ev.event_ts_ist)
            ev_bars = [b for b in post_bars if parse_ist_datetime(b.bar_ts_ist) >= ev_dt]
            if ev_bars:
                px = ev_bars[0].open
                if sign * (px - claimed_entry) > 0:
                    return round(sign * (px - claimed_entry) * qty, 2)

    return round(sign * (post_bars[-1].close - claimed_entry) * qty, 2)


def simulate_tipster_claimed_curve(
    signal: c.TradeExecutionInput,
    bars: list[c.MarketBar],
    *,
    eval_dt: datetime | None = None,
    headline_status: c.ExecutionStatus,
) -> tuple[float, list[c.DailyMtmPoint]]:
    """Compute Line 1 (Tipster Claimed t+0) P&L and telescoping daily MTM curve."""
    if headline_status in _ZERO_CLAIMED_STATUSES:
        return 0.0, []

    eff_sig_str = (
        signal.telegram_date_ist
        if signal.verification_tier == "HISTORICAL_BACKFILL_UNWITNESSED"
        and signal.telegram_date_ist
        else signal.server_ingested_at_ist
    )
    t_sig = parse_ist_datetime(eff_sig_str)
    post_bars = [
        b
        for b in bars
        if parse_ist_datetime(b.bar_ts_ist) >= t_sig
        and (eval_dt is None or parse_ist_datetime(b.bar_ts_ist) <= eval_dt)
    ]
    if not post_bars:
        return 0.0, []

    unique_dates = sorted({parse_ist_datetime(b.bar_ts_ist).date() for b in post_bars})
    curve: list[c.DailyMtmPoint] = []
    for d in unique_dates:
        prefix_bars = [b for b in post_bars if parse_ist_datetime(b.bar_ts_ist).date() <= d]
        val = _claimed_pnl_for_bars(signal, prefix_bars, t_sig)
        curve.append(
            c.DailyMtmPoint(
                trading_date=d.isoformat(),
                mark_price=prefix_bars[-1].close,
                realized_net_inr=val if headline_status == "CLOSED" and d == unique_dates[-1] else 0.0,
                unrealized_mtm_net_inr=(
                    0.0 if (headline_status == "CLOSED" and d == unique_dates[-1]) else val
                ),
                cumulative_net_equity_contribution_inr=val,
            )
        )
    return curve[-1].cumulative_net_equity_contribution_inr, curve


def _to_lag_outcome(lag_sec: c.ReactionLagSec, res: SingleRunResult) -> c.LagExecutionOutcome:
    return c.LagExecutionOutcome(
        lag_sec=lag_sec,
        execution_status=res.execution_status,
        entry_fill_ts_ist=res.entry_fill_ts_ist,
        final_exit_ts_ist=res.final_exit_ts_ist,
        verified_entry_fill_inr=res.verified_entry_fill_inr,
        verified_exit_fill_inr=res.verified_exit_fill_inr,
        quantity=res.quantity,
        lots=res.lots,
        deployed_capital_inr=res.deployed_capital_inr,
        effective_slot_denom_inr=res.effective_slot_denom_inr,
        gross_pnl_inr=res.gross_pnl_inr,
        cost_breakdown=res.cost_breakdown,
        net_pnl_inr=res.net_pnl_inr,
        tranche_exits=res.tranche_exits,
        daily_mtm_curve=res.daily_mtm_curve,
    )


class QuantExecutionEngine:
    """Production 3-Line paper-trading execution engine producing canonical TradeLedgerRecord."""

    REFERENCE_CAPITAL_INR: float = 100_000.0
    FIXED_SLOT_INR: float = FIXED_SLOT_INR
    DEFAULT_LAG_SEC: c.ReactionLagSec = 60

    @classmethod
    def simulate_trade(
        cls,
        signal: c.TradeExecutionInput,
        bars: Sequence[c.MarketBar],
        *,
        eval_clock_ist: str | None = None,
        forced_status: c.ExecutionStatus | None = None,
        extra_danger_badges: Sequence[c.DangerBadgeCode] = (),
        is_edited_after_post: bool = False,
        is_deleted_by_admin: bool = False,
        is_disputed_parse: bool = False,
        dispute_notes: Sequence[str] = (),
    ) -> c.TradeLedgerRecord:
        sorted_bars = sorted(bars, key=lambda b: parse_ist_datetime(b.bar_ts_ist))
        eval_dt = parse_ist_datetime(eval_clock_ist) if eval_clock_ist is not None else None

        eff_sig_str = (
            signal.telegram_date_ist
            if signal.verification_tier == "HISTORICAL_BACKFILL_UNWITNESSED"
            and signal.telegram_date_ist
            else signal.server_ingested_at_ist
        )
        sig_dt = parse_ist_datetime(eff_sig_str)
        sig_ts_ist = format_ist_iso(sig_dt)

        outcomes_by_lag: dict[int, c.LagExecutionOutcome] = {}
        raw_runs: dict[int, SingleRunResult] = {}
        for lag in SUPPORTED_REACTION_LAGS:
            run = simulate_single_mode(
                signal,
                sorted_bars,
                lag_sec=lag,
                execution_mode="REALISTIC_FOLLOWER",
                eval_dt=eval_dt,
                forced_status=forced_status,
            )
            raw_runs[lag] = run
            outcomes_by_lag[lag] = _to_lag_outcome(lag, run)

        forgot_run = simulate_single_mode(
            signal,
            sorted_bars,
            lag_sec=60,
            execution_mode="TOOK_TIP_AND_FORGOT",
            eval_dt=eval_dt,
            forced_status=forced_status,
        )

        canon_60 = raw_runs[60]
        headline_status = canon_60.execution_status

        # If Realistic 60s closed intraday before 15:15 IST while Forgot 15:15 is still OPEN_MTM,
        # keep trade OPEN_MTM / embargoed until closure completes or embargo lifts.
        claimed_pnl, claimed_curve = simulate_tipster_claimed_curve(
            signal,
            sorted_bars,
            eval_dt=eval_dt,
            headline_status=headline_status,
        )

        claimed_entry_ref = (
            0.5 * (signal.claimed_entry_low + signal.claimed_entry_high)
            if signal.order_trigger_type == "RANGE"
            else (
                signal.claimed_entry_low
                if signal.side == "BUY"
                else signal.claimed_entry_high
            )
        )

        closed_ts_ist: str | None = None
        if headline_status == "OPEN_MTM":
            embargo_until_ist = OPEN_MTM_SENTINEL_EMBARGO_IST
        elif headline_status == "CLOSED" and canon_60.final_exit_ts_ist is not None:
            closed_ts_ist = canon_60.final_exit_ts_ist
            closure_date = parse_ist_datetime(closed_ts_ist).date().isoformat()
            embargo_until_ist = f"{closure_date}T15:45:00+05:30"
        else:
            sig_date_iso = sig_dt.date().isoformat()
            embargo_until_ist = f"{sig_date_iso}T15:45:00+05:30"

        schema_ver = int(signal.signal_id.split("_v")[1])
        trade_id = c.build_trade_id(signal.channel_id, signal.telegram_msg_id, schema_ver)
        src_events = list(signal.source_event_ids) or [
            c.build_event_id(signal.telegram_msg_id, "MESSAGE_CREATED")
        ]

        merged_badges: list[c.DangerBadgeCode] = list(
            dict.fromkeys(
                [
                    *extra_danger_badges,
                    *canon_60.danger_badges,
                    *forgot_run.danger_badges,
                ]
            )
        )

        return c.TradeLedgerRecord(
            trade_id=trade_id,
            signal_id=signal.signal_id,
            channel_id=signal.channel_id,
            source_event_ids=src_events,
            verification_tier=signal.verification_tier,
            instrument_key=signal.instrument_key,
            instrument_display=signal.instrument_display,
            segment=signal.segment,
            signal_ts_ist=sig_ts_ist,
            closed_ts_ist=closed_ts_ist,
            embargo_until_ist=embargo_until_ist,
            execution_status=headline_status,
            claimed_entry_inr=round(claimed_entry_ref, 2),
            claimed_pnl_inr=claimed_pnl,
            stop_loss_defined=(signal.stop_loss is not None),
            realistic_by_lag_sec=outcomes_by_lag,
            forgot_1515_exit_inr=forgot_run.verified_exit_fill_inr,
            forgot_1515_gross_pnl_inr=forgot_run.gross_pnl_inr,
            forgot_1515_cost_breakdown=forgot_run.cost_breakdown,
            forgot_1515_net_pnl_inr=forgot_run.net_pnl_inr,
            forgot_1515_daily_mtm_curve=forgot_run.daily_mtm_curve,
            claimed_daily_mtm_curve=claimed_curve,
            physical_delivery_margin_required_inr=max(
                canon_60.physical_delivery_margin_required_inr,
                forgot_run.physical_delivery_margin_required_inr,
            ),
            entry_price_inflation_inr=canon_60.entry_price_inflation_inr,
            is_edited_after_post=is_edited_after_post,
            is_deleted_by_admin=is_deleted_by_admin,
            is_disputed_parse=is_disputed_parse,
            dispute_notes=list(dispute_notes),
            danger_badges=merged_badges,
        )
