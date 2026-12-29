"""Core single-mode execution, tranche lifecycle, and daily MTM engine."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from math import floor
from statistics import median
from typing import Literal

import truepnl_contracts as c

from .cost_engine import (
    StatutoryCostEngine,
    apply_slippage,
    compute_stock_option_delivery_margin,
    get_index_lot_size,
    round_tick,
    trading_days_between,
)
from .market_provider import format_ist_iso, parse_ist_datetime

SPOT_CHECK_TIERS: tuple[c.VerificationTier, ...] = (
    "BOT_FORWARD_SPOT_CHECK",
    "BOT_FORWARD_UNATTESTED_ORIGIN",
)
FIXED_SLOT_INR: float = 20_000.0
RUNAWAY_TOLERANCE_PCT: float = 0.02


@dataclass
class SingleRunResult:
    execution_status: c.ExecutionStatus
    entry_fill_ts_ist: str | None
    final_exit_ts_ist: str | None
    verified_entry_fill_inr: float | None
    verified_exit_fill_inr: float | None
    quantity: int
    lots: int
    deployed_capital_inr: float
    effective_slot_denom_inr: float
    gross_pnl_inr: float
    cost_breakdown: c.StatutoryCostBreakdown
    net_pnl_inr: float
    tranche_exits: list[c.TrancheExitRecord]
    daily_mtm_curve: list[c.DailyMtmPoint]
    danger_badges: list[c.DangerBadgeCode]
    physical_delivery_margin_required_inr: float
    entry_price_inflation_inr: float


def allocate_position(
    signal: c.TradeExecutionInput, verified_entry_fill: float, signal_date: date
) -> tuple[int, int, float, float]:
    lot_size = signal.lot_size or get_index_lot_size(signal.underlying, signal_date)
    if signal.segment in ("NSE_EQ_INTRADAY", "NSE_EQ_DELIVERY"):
        qty = max(1, floor(FIXED_SLOT_INR / verified_entry_fill))
        deployed = round(qty * verified_entry_fill, 2)
        return qty, qty, deployed, max(FIXED_SLOT_INR, deployed)

    if (
        signal.segment in ("NFO_OPTIDX", "NFO_OPTSTK", "BFO_OPTIDX", "MCX_OPT")
        and signal.side == "BUY"
    ):
        one_lot_cost = verified_entry_fill * lot_size
        lots = 1 if one_lot_cost > FIXED_SLOT_INR else max(1, floor(FIXED_SLOT_INR / one_lot_cost))
        qty = lots * lot_size
        deployed = round(qty * verified_entry_fill, 2)
        return qty, lots, deployed, max(FIXED_SLOT_INR, deployed)

    lots = 1
    qty = lot_size
    notional = verified_entry_fill * qty
    margin_rate = 0.15 if signal.segment in ("NFO_FUT", "NFO_OPTIDX", "BFO_OPTIDX") else 0.22
    est_margin = round(max(FIXED_SLOT_INR, notional * margin_rate), 2)
    return qty, lots, est_margin, est_margin


def split_tranches(
    total_qty: int, lot_size: int, num_targets: int, segment: c.Segment
) -> list[int]:
    if num_targets <= 1:
        return [total_qty]
    is_lot_bound = segment not in ("NSE_EQ_INTRADAY", "NSE_EQ_DELIVERY")
    total_lots = total_qty // max(1, lot_size)
    if is_lot_bound and total_lots >= num_targets:
        base_lots = total_lots // num_targets
        rem_lots = total_lots % num_targets
        return [(base_lots + (1 if i < rem_lots else 0)) * lot_size for i in range(num_targets)]
    base_q = total_qty // num_targets
    rem_q = total_qty % num_targets
    return [base_q + (1 if i < rem_q else 0) for i in range(num_targets)]


def detect_pre_signal_front_running(
    signal: c.TradeExecutionInput, bars: list[c.MarketBar], t_sig: datetime
) -> bool:
    baseline_vols = [
        b.volume
        for b in bars
        if b.volume is not None
        and (t_sig - timedelta(minutes=25))
        <= parse_ist_datetime(b.bar_ts_ist)
        < (t_sig - timedelta(minutes=5))
    ]
    surge_bars = [
        b
        for b in bars
        if b.volume is not None
        and (t_sig - timedelta(minutes=5)) <= parse_ist_datetime(b.bar_ts_ist) < t_sig
    ]
    recent_3m = [
        b
        for b in bars
        if (t_sig - timedelta(minutes=3)) <= parse_ist_datetime(b.bar_ts_ist) < t_sig
    ]
    if not baseline_vols or not surge_bars or not recent_3m:
        return False
    med_vol = median(baseline_vols)
    max_surge_vol = max(b.volume for b in surge_bars if b.volume is not None)
    if med_vol <= 0 or med_vol >= 10_000 or max_surge_vol <= 5.0 * med_vol:
        return False
    p_start = recent_3m[0].open
    p_end = recent_3m[-1].close
    if p_start <= 0:
        return False
    signed_move = (
        ((p_end - p_start) / p_start) if signal.side == "BUY" else ((p_start - p_end) / p_start)
    )
    thresh = (
        0.15 if signal.segment in ("NFO_OPTIDX", "NFO_OPTSTK", "BFO_OPTIDX", "MCX_OPT") else 0.03
    )
    return signed_move > thresh


def _close_partial_qty(
    book_qty: int,
    tranche_open: list[bool],
    tranche_qtys: list[int],
    tranche_exits: list[c.TrancheExitRecord],
    exit_ts_ist: str,
    reason: str,
    raw_price: float,
    signal: c.TradeExecutionInput,
    verified_entry: float,
    exit_side: Literal["BUY", "SELL"],
    impact_mult: float,
) -> None:
    rem = book_qty
    touched: list[int] = []
    for i in range(len(tranche_open)):
        if not tranche_open[i] or rem <= 0:
            continue
        take = min(tranche_qtys[i], rem)
        tranche_qtys[i] -= take
        rem -= take
        touched.append(i)
        if tranche_qtys[i] == 0:
            tranche_open[i] = False
    actual = book_qty - rem
    if actual <= 0:
        return
    slipped = apply_slippage(raw_price, exit_side, signal.segment, impact_mult)
    slip_inr = round(abs(raw_price - slipped) * actual, 2)
    sign = 1.0 if signal.side == "BUY" else -1.0
    gross = round(sign * (slipped - verified_entry) * actual, 2)
    cost = StatutoryCostEngine.compute_leg_cost(
        segment=signal.segment,
        leg_side=exit_side,
        turnover=slipped * actual,
        trade_date=parse_ist_datetime(exit_ts_ist).date(),
        num_orders=1,
        slippage_inr=slip_inr,
    )
    tranche_exits.append(
        c.TrancheExitRecord(
            tranche_indices=touched,
            exit_ts_ist=exit_ts_ist,
            exit_reason=reason,
            quantity=actual,
            raw_exit_price=round(raw_price, 2),
            slipped_exit_price=slipped,
            gross_pnl_inr=gross,
            exit_cost=cost,
        )
    )


def _close_tranches(
    open_indices: list[int],
    tranche_open: list[bool],
    tranche_qtys: list[int],
    tranche_exits: list[c.TrancheExitRecord],
    exit_ts_ist: str,
    reason: str,
    raw_price: float,
    signal: c.TradeExecutionInput,
    verified_entry: float,
    exit_side: Literal["BUY", "SELL"],
    impact_mult: float,
    *,
    no_slippage: bool = False,
    is_expiry_itm_exercise: bool = False,
    rms_auto_squareoff: bool = False,
) -> None:
    exit_qty = sum(tranche_qtys[i] for i in open_indices)
    for i in open_indices:
        tranche_open[i] = False
    slipped = (
        round_tick(raw_price)
        if no_slippage
        else apply_slippage(raw_price, exit_side, signal.segment, impact_mult)
    )
    slip_inr = round(abs(raw_price - slipped) * exit_qty, 2)
    sign = 1.0 if signal.side == "BUY" else -1.0
    gross = round(sign * (slipped - verified_entry) * exit_qty, 2)
    cost = StatutoryCostEngine.compute_leg_cost(
        segment=signal.segment,
        leg_side=exit_side,
        turnover=slipped * exit_qty,
        trade_date=parse_ist_datetime(exit_ts_ist).date(),
        num_orders=1,
        slippage_inr=slip_inr,
        is_expiry_itm_exercise=is_expiry_itm_exercise,
        intrinsic_turnover=slipped * exit_qty if is_expiry_itm_exercise else 0.0,
        rms_auto_squareoff=rms_auto_squareoff,
    )
    tranche_exits.append(
        c.TrancheExitRecord(
            tranche_indices=open_indices,
            exit_ts_ist=exit_ts_ist,
            exit_reason=reason,
            quantity=exit_qty,
            raw_exit_price=round(raw_price, 2),
            slipped_exit_price=slipped,
            gross_pnl_inr=gross,
            exit_cost=cost,
        )
    )


def _record_eod_mtm(
    bar: c.MarketBar,
    bars: list[c.MarketBar],
    idx: int,
    tranche_open: list[bool],
    tranche_qtys: list[int],
    initial_total_qty: int,
    tranche_exits: list[c.TrancheExitRecord],
    entry_cost: c.StatutoryCostBreakdown,
    verified_entry: float,
    signal: c.TradeExecutionInput,
    exit_side: Literal["BUY", "SELL"],
    daily_mtm: list[c.DailyMtmPoint],
    impact_mult: float,
) -> None:
    cur_date = parse_ist_datetime(bar.bar_ts_ist).date()
    is_last = (
        idx == len(bars) - 1
        or parse_ist_datetime(bars[idx + 1].bar_ts_ist).date() != cur_date
    )
    if not is_last:
        return

    realized_gross = sum(t.gross_pnl_inr for t in tranche_exits)
    realized_exit_costs = sum(t.exit_cost.total_cost_inr for t in tranche_exits)
    rem_qty = sum(q for q, o in zip(tranche_qtys, tranche_open) if o)
    total_qty = max(1, initial_total_qty)
    closed_qty = total_qty - rem_qty

    entry_cost_closed = entry_cost.total_cost_inr * (closed_qty / total_qty)
    entry_cost_open = entry_cost.total_cost_inr - entry_cost_closed
    realized_net = round(realized_gross - realized_exit_costs - entry_cost_closed, 2)

    unrealized_net = 0.0
    if rem_qty > 0:
        mtm_exit = apply_slippage(bar.close, exit_side, signal.segment, impact_mult)
        sign = 1.0 if signal.side == "BUY" else -1.0
        u_gross = sign * (mtm_exit - verified_entry) * rem_qty
        u_exit_cost = StatutoryCostEngine.compute_leg_cost(
            segment=signal.segment,
            leg_side=exit_side,
            turnover=mtm_exit * rem_qty,
            trade_date=cur_date,
            num_orders=1,
        ).total_cost_inr
        unrealized_net = round(u_gross - u_exit_cost - entry_cost_open, 2)

    daily_mtm.append(
        c.DailyMtmPoint(
            trading_date=cur_date.isoformat(),
            mark_price=bar.close,
            realized_net_inr=realized_net,
            unrealized_mtm_net_inr=unrealized_net,
            cumulative_net_equity_contribution_inr=round(realized_net + unrealized_net, 2),
        )
    )


def format_bar_ist(bar: c.MarketBar) -> str:
    return format_ist_iso(parse_ist_datetime(bar.bar_ts_ist))
