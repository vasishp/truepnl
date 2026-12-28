#!/usr/bin/env python3
"""
Deterministic verification suite for the TrueP&L Indian Market Quant Engine.

Implements:
1. Date-versioned Indian statutory cost model (FY25-26 Oct 2024 regime and
   FY26-27 April 2026 Budget regime: STT/CTT, NSE/BSE transaction fees, IPFT,
   SEBI turnover fees, state stamp duty, flat brokerage, and 18% GST).
2. Date-versioned F&O lot-size registry (SEBI CIR/2024/132 and NSE/FAOP/70616).
3. Latency-buffered (t_signal + 60s canonical human default; 30s/180s/5s benchmarks),
   tick-rounded, half-spread slippage fill engine supporting CMP, ABOVE, BELOW, and
   RANGE triggers with runaway hype, missing-expiry, and illiquid-strike rejection.
4. Three-line reality engine (Claimed, Realistic Follower, Took Tip & Forgot), INR 1L
   rupee simulator, equal-tranche multi-target ledger, SL_FIRST tie-breaker, 15:15 IST
   intraday auto-square-off, 15:30 IST daily MTM, and 15:29 IST expiry settlement.
5. Fixed-slot normalized capital allocation (C_0 = INR 1,00,000, S = INR 20,000)
   with peak concurrent capital denominator adjustment and all 6 reporting windows
   (7d, 30d, 90d, Quarterly Q1-Q4, 100_trades, and since_joined).
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime, date, time, timedelta
from math import floor
from statistics import median
from typing import Literal, Optional
import json


Segment = Literal[
    "NSE_EQ_INTRADAY",
    "NSE_EQ_DELIVERY",
    "NFO_OPTIDX",
    "NFO_OPTSTK",
    "NFO_FUT",
    "BFO_OPTIDX",
    "MCX_OPT",
    "MCX_FUT",
]

OrderTriggerType = Literal["CMP", "ABOVE", "BELOW", "RANGE"]
HoldingHorizon = Literal["INTRADAY", "BTST", "POSITIONAL"]
VerificationTier = Literal[
    "LIVE_STREAM_VERIFIED",
    "GAP_RECOVERED_BACKFILL",
    "HISTORICAL_BACKFILL_UNWITNESSED",
    "BOT_FORWARD_SPOT_CHECK",
    "BOT_FORWARD_UNATTESTED_ORIGIN",
]
SPOT_CHECK_TIERS = ("BOT_FORWARD_SPOT_CHECK", "BOT_FORWARD_UNATTESTED_ORIGIN")
ExecutionStatus = Literal[
    "CLOSED",
    "OPEN_MTM",
    "UNTRIGGERED_EXPIRED",
    "UNEXECUTABLE_CHASING",
    "UNEXECUTABLE_MISSING_EXPIRY",
    "ILLIQUID_STRIKE_REJECTED",
    "CANCELLED_BEFORE_FILL",
    "QUARANTINED_BACKFILL_EDIT",
]


def trading_days_between(start_d: date, end_d: date) -> int:
    """Count weekday trading sessions from start_d (exclusive) to end_d (inclusive)."""
    if end_d <= start_d:
        return 0
    days = 0
    cur = start_d
    while cur < end_d:
        cur += timedelta(days=1)
        if cur.weekday() < 5:
            days += 1
    return days


def compute_stock_option_delivery_margin(
    days_to_expiry: int,
    spot: float,
    strike: float,
    option_right: Optional[Literal["CE", "PE"]],
    quantity: int,
    var_elm_pct: float = 0.20,
) -> float:
    """
    NSE Clearing (NCL) / retail broker (Zerodha/Upstox/Dhan) expiry-week physical
    delivery margin on long NFO_OPTSTK contracts from E-4 through E-0.
    """
    if days_to_expiry > 4 or quantity <= 0:
        return 0.0
    contract_notional = strike * quantity
    is_itm = False
    is_ctm = False
    if option_right == "CE":
        is_itm = spot > strike
        is_ctm = (not is_itm) and spot > 0 and ((strike - spot) / spot) <= 0.03
    elif option_right == "PE":
        is_itm = spot < strike
        is_ctm = (not is_itm) and spot > 0 and ((spot - strike) / spot) <= 0.03

    if not (is_itm or is_ctm):
        return 0.0

    if days_to_expiry == 4:
        return round(0.10 * var_elm_pct * contract_notional, 2) if is_itm else 0.0
    if days_to_expiry == 3:
        return round(0.25 * var_elm_pct * contract_notional, 2) if is_itm else 0.0
    if days_to_expiry == 2:
        return round(0.45 * var_elm_pct * contract_notional, 2) if is_itm else 0.0
    if days_to_expiry == 1:
        return round(0.25 * contract_notional, 2) if is_itm else 0.0
    # E-0 (Expiry Tuesday): 50% contract value on ITM, 25% on Close-to-Money (CTM)
    return round((0.50 if is_itm else 0.25) * contract_notional, 2)


def round_tick(price: float, tick: float = 0.05) -> float:
    """Round a market price to the nearest NSE/BSE tick increment (INR 0.05)."""
    return round(round(price / tick) * tick, 2)


def parse_ts(ts_str: str) -> datetime:
    """Parse ISO-8601 IST timestamp string (YYYY-MM-DDTHH:MM:SS)."""
    return datetime.fromisoformat(ts_str)


@dataclass(frozen=True)
class TaxRegime:
    """Statutory Indian transaction charge rates effective for a date range."""

    regime_id: str
    effective_from: date
    effective_to: date
    stt_opt_sell_pct: float        # Fraction of option sell premium (e.g. 0.0015 = 0.15%)
    stt_opt_exercise_pct: float    # Fraction of ITM intrinsic value on expiry exercise
    stt_fut_sell_pct: float        # Fraction of futures sell value (e.g. 0.0005 = 0.05%)
    stt_eq_intraday_sell_pct: float
    stt_eq_delivery_both_pct: float
    ctt_mcx_opt_sell_pct: float
    ctt_mcx_fut_sell_pct: float
    nse_txn_opt_pct: float         # NSE option exchange fee (0.03503% = 0.0003503)
    nse_ipft_opt_pct: float        # NSE option IPFT (0.0005% = 0.000005)
    nse_txn_fut_pct: float         # NSE futures exchange fee (0.00173% = 0.0000173)
    nse_ipft_fut_pct: float        # NSE futures IPFT (0.0001% = 0.000001)
    nse_txn_eq_pct: float          # NSE cash exchange fee (0.00297% = 0.0000297)
    nse_ipft_eq_pct: float         # NSE cash IPFT (0.0001% = 0.000001)
    bse_txn_opt_pct: float         # BSE Sensex option exchange fee (0.0325% = 0.000325)
    mcx_txn_opt_pct: float         # MCX option exchange fee (~0.0418% = 0.000418)
    mcx_txn_fut_pct: float         # MCX futures exchange fee (~0.0021% = 0.000021)
    sebi_turnover_pct: float       # INR 10 / crore = 0.0001% = 0.000001
    stamp_opt_buy_pct: float       # 0.003% = 0.00003
    stamp_fut_buy_pct: float       # 0.002% = 0.00002
    stamp_eq_intraday_buy_pct: float
    stamp_eq_delivery_buy_pct: float
    gst_rate: float                # 18% = 0.18


REGIME_FY25_26 = TaxRegime(
    regime_id="FY25_26_OCT2024_TO_MAR2026",
    effective_from=date(2024, 10, 1),
    effective_to=date(2026, 3, 31),
    stt_opt_sell_pct=0.0010,           # 0.10% post Oct 1, 2024 (Finance No. 2 Act 2024)
    stt_opt_exercise_pct=0.00125,      # 0.125% on intrinsic value
    stt_fut_sell_pct=0.0002,           # 0.02%
    stt_eq_intraday_sell_pct=0.00025,  # 0.025%
    stt_eq_delivery_both_pct=0.0010,   # 0.10% buy & sell
    ctt_mcx_opt_sell_pct=0.0005,       # 0.05%
    ctt_mcx_fut_sell_pct=0.0001,       # 0.01%
    nse_txn_opt_pct=0.0003503,
    nse_ipft_opt_pct=0.0000050,
    nse_txn_fut_pct=0.0000173,
    nse_ipft_fut_pct=0.0000010,
    nse_txn_eq_pct=0.0000297,
    nse_ipft_eq_pct=0.0000010,
    bse_txn_opt_pct=0.0003250,
    mcx_txn_opt_pct=0.0004180,
    mcx_txn_fut_pct=0.0000210,
    sebi_turnover_pct=0.0000010,
    stamp_opt_buy_pct=0.00003,
    stamp_fut_buy_pct=0.00002,
    stamp_eq_intraday_buy_pct=0.00003,
    stamp_eq_delivery_buy_pct=0.00015,
    gst_rate=0.18,
)

REGIME_FY26_27 = TaxRegime(
    regime_id="FY26_27_BUDGET2026_APR2026_PLUS",
    effective_from=date(2026, 4, 1),
    effective_to=date(2099, 12, 31),
    stt_opt_sell_pct=0.0015,           # 0.15% from Apr 1, 2026 (Finance Act 2026)
    stt_opt_exercise_pct=0.0015,       # 0.15% on intrinsic value from Apr 1, 2026
    stt_fut_sell_pct=0.0005,           # 0.05% from Apr 1, 2026
    stt_eq_intraday_sell_pct=0.00025,  # Unchanged 0.025%
    stt_eq_delivery_both_pct=0.0010,   # Unchanged 0.10%
    ctt_mcx_opt_sell_pct=0.0005,
    ctt_mcx_fut_sell_pct=0.0001,
    nse_txn_opt_pct=0.0003503,
    nse_ipft_opt_pct=0.0000050,
    nse_txn_fut_pct=0.0000173,
    nse_ipft_fut_pct=0.0000010,
    nse_txn_eq_pct=0.0000297,
    nse_ipft_eq_pct=0.0000010,
    bse_txn_opt_pct=0.0003250,
    mcx_txn_opt_pct=0.0004180,
    mcx_txn_fut_pct=0.0000210,
    sebi_turnover_pct=0.0000010,
    stamp_opt_buy_pct=0.00003,
    stamp_fut_buy_pct=0.00002,
    stamp_eq_intraday_buy_pct=0.00003,
    stamp_eq_delivery_buy_pct=0.00015,
    gst_rate=0.18,
)

TAX_REGIMES = [REGIME_FY25_26, REGIME_FY26_27]


def get_tax_regime(trade_date: date) -> TaxRegime:
    for r in TAX_REGIMES:
        if r.effective_from <= trade_date <= r.effective_to:
            return r
    return REGIME_FY26_27


def get_index_lot_size(underlying: str, trade_date: date) -> int:
    """Resolve exchange-mandated index lot sizes across 2025-2026 revisions."""
    u = underlying.upper()
    if u == "NIFTY":
        # NSE/FAOP/70616: revised from 75 to 65 for Jan 2026+ series
        return 65 if trade_date >= date(2025, 12, 31) else 75
    if u == "BANKNIFTY":
        if trade_date >= date(2025, 12, 31):
            return 30
        if trade_date >= date(2025, 4, 25):
            return 35
        return 30
    if u == "FINNIFTY":
        return 60 if trade_date >= date(2025, 12, 31) else 65
    if u == "MIDCPNIFTY":
        return 120 if trade_date >= date(2025, 12, 31) else 140
    if u == "SENSEX":
        return 20
    return 1


@dataclass
class StatutoryCostBreakdown:
    """Exact cost_breakdown map aligned with Worker 5 Firestore trades/{tradeId}."""

    regime_id: str
    brokerage_inr: float = 0.0
    stt_inr: float = 0.0
    exchange_txn_inr: float = 0.0      # Inclusive of exchange IPFT contribution
    sebi_turnover_inr: float = 0.0
    gst_inr: float = 0.0
    stamp_duty_inr: float = 0.0
    ancillary_dp_rms_inr: float = 0.0
    slippage_inr: float = 0.0          # Execution half-spread + impact slippage in INR
    total_cost_inr: float = 0.0        # Contract-note statutory + brokerage + ancillary + GST


class StatutoryCostEngine:
    """Pure deterministic Indian statutory charge calculator (Zerodha flat-broker model)."""

    @staticmethod
    def order_brokerage(segment: Segment, order_turnover: float) -> float:
        if segment == "NSE_EQ_DELIVERY":
            return 0.0
        if segment in ("NFO_OPTIDX", "NFO_OPTSTK", "BFO_OPTIDX", "MCX_OPT"):
            return 20.0
        # Equity intraday & futures: min(INR 20, 0.03% of turnover)
        return round(min(20.0, 0.0003 * order_turnover), 2)

    @classmethod
    def compute_leg_cost(
        cls,
        segment: Segment,
        leg_side: Literal["BUY", "SELL"],
        turnover: float,
        trade_date: date,
        num_orders: int = 1,
        slippage_inr: float = 0.0,
        is_expiry_itm_exercise: bool = False,
        intrinsic_turnover: float = 0.0,
        rms_auto_squareoff: bool = False,
    ) -> StatutoryCostBreakdown:
        regime = get_tax_regime(trade_date)

        # On ITM index option cash exercise at expiry, no broker order is placed unless RMS squared
        if is_expiry_itm_exercise and segment in ("NFO_OPTIDX", "BFO_OPTIDX"):
            stt = round(regime.stt_opt_exercise_pct * intrinsic_turnover, 2)
            return StatutoryCostBreakdown(
                regime_id=regime.regime_id,
                stt_inr=stt,
                slippage_inr=round(slippage_inr, 2),
                total_cost_inr=stt,
            )

        brokerage = sum(
            cls.order_brokerage(segment, turnover / max(1, num_orders))
            for _ in range(num_orders)
        )

        stt = 0.0
        if segment in ("NFO_OPTIDX", "NFO_OPTSTK", "BFO_OPTIDX") and leg_side == "SELL":
            stt = regime.stt_opt_sell_pct * turnover
        elif segment == "MCX_OPT" and leg_side == "SELL":
            stt = regime.ctt_mcx_opt_sell_pct * turnover
        elif segment == "NFO_FUT" and leg_side == "SELL":
            stt = regime.stt_fut_sell_pct * turnover
        elif segment == "MCX_FUT" and leg_side == "SELL":
            stt = regime.ctt_mcx_fut_sell_pct * turnover
        elif segment == "NSE_EQ_INTRADAY" and leg_side == "SELL":
            stt = regime.stt_eq_intraday_sell_pct * turnover
        elif segment == "NSE_EQ_DELIVERY":
            stt = regime.stt_eq_delivery_both_pct * turnover

        exch_txn = 0.0
        ipft = 0.0
        if segment in ("NFO_OPTIDX", "NFO_OPTSTK"):
            exch_txn = regime.nse_txn_opt_pct * turnover
            ipft = regime.nse_ipft_opt_pct * turnover
        elif segment == "BFO_OPTIDX":
            exch_txn = regime.bse_txn_opt_pct * turnover
        elif segment == "NFO_FUT":
            exch_txn = regime.nse_txn_fut_pct * turnover
            ipft = regime.nse_ipft_fut_pct * turnover
        elif segment in ("NSE_EQ_INTRADAY", "NSE_EQ_DELIVERY"):
            exch_txn = regime.nse_txn_eq_pct * turnover
            ipft = regime.nse_ipft_eq_pct * turnover
        elif segment == "MCX_OPT":
            exch_txn = regime.mcx_txn_opt_pct * turnover
        elif segment == "MCX_FUT":
            exch_txn = regime.mcx_txn_fut_pct * turnover

        sebi = regime.sebi_turnover_pct * turnover

        stamp = 0.0
        if leg_side == "BUY":
            if segment in ("NFO_OPTIDX", "NFO_OPTSTK", "BFO_OPTIDX", "MCX_OPT"):
                stamp = regime.stamp_opt_buy_pct * turnover
            elif segment in ("NFO_FUT", "MCX_FUT"):
                stamp = regime.stamp_fut_buy_pct * turnover
            elif segment == "NSE_EQ_INTRADAY":
                stamp = regime.stamp_eq_intraday_buy_pct * turnover
            elif segment == "NSE_EQ_DELIVERY":
                stamp = regime.stamp_eq_delivery_buy_pct * turnover

        dp_charge = 13.50 if (segment == "NSE_EQ_DELIVERY" and leg_side == "SELL") else 0.0
        rms_fee = 50.0 if rms_auto_squareoff else 0.0

        gst_base = brokerage + exch_txn + ipft + sebi + dp_charge + rms_fee
        gst = regime.gst_rate * gst_base

        b = round(brokerage, 2)
        s_inr = round(stt, 2)
        ex_total_inr = round(exch_txn + ipft, 2)
        sb_inr = round(sebi, 2)
        st_inr = round(stamp, 2)
        anc_inr = round(dp_charge + rms_fee, 2)
        g_inr = round(gst, 2)
        total = round(b + s_inr + ex_total_inr + sb_inr + st_inr + anc_inr + g_inr, 2)

        return StatutoryCostBreakdown(
            regime_id=regime.regime_id,
            brokerage_inr=b,
            stt_inr=s_inr,
            exchange_txn_inr=ex_total_inr,
            sebi_turnover_inr=sb_inr,
            gst_inr=g_inr,
            stamp_duty_inr=st_inr,
            ancillary_dp_rms_inr=anc_inr,
            slippage_inr=round(slippage_inr, 2),
            total_cost_inr=total,
        )

    @staticmethod
    def merge(costs: list[StatutoryCostBreakdown]) -> StatutoryCostBreakdown:
        if not costs:
            return StatutoryCostBreakdown(regime_id="NONE")
        out = StatutoryCostBreakdown(regime_id=costs[0].regime_id)
        for c in costs:
            out.brokerage_inr = round(out.brokerage_inr + c.brokerage_inr, 2)
            out.stt_inr = round(out.stt_inr + c.stt_inr, 2)
            out.exchange_txn_inr = round(out.exchange_txn_inr + c.exchange_txn_inr, 2)
            out.sebi_turnover_inr = round(out.sebi_turnover_inr + c.sebi_turnover_inr, 2)
            out.gst_inr = round(out.gst_inr + c.gst_inr, 2)
            out.stamp_duty_inr = round(out.stamp_duty_inr + c.stamp_duty_inr, 2)
            out.ancillary_dp_rms_inr = round(out.ancillary_dp_rms_inr + c.ancillary_dp_rms_inr, 2)
            out.slippage_inr = round(out.slippage_inr + c.slippage_inr, 2)
            out.total_cost_inr = round(out.total_cost_inr + c.total_cost_inr, 2)
        return out


@dataclass(frozen=True)
class MarketBar:
    """1-minute OHLCV bar covering [bar_start, bar_start + 60s)."""

    bar_start: str  # ISO-8601 IST string
    open: float
    high: float
    low: float
    close: float
    volume: Optional[float] = None
    open_interest: Optional[float] = None
    underlying_spot_close: Optional[float] = None
    # Optional higher-resolution 1-second sequence inside this minute for tie-breaking
    one_sec_prices: Optional[list[float]] = None


@dataclass(frozen=True)
class SignalMutationEvent:
    """Subsequent channel message modifying an active trade (Worker 4 -> Worker 3)."""

    event_ts: str  # server_ingested_at of reply message
    action: Literal[
        "TRAIL_SL_TO_COST",
        "MODIFY_SL",
        "BOOK_PARTIAL",
        "SAFE_RISKY_FORK_50_50",
        "ADD_AVERAGE_LOT",
        "EXIT_ALL_CMP",
        "CANCEL_UNTRIGGERED",
    ]
    new_sl: Optional[float] = None
    exit_fraction: Optional[float] = None
    fork_hold_sl: Optional[float] = None
    fork_hold_target: Optional[float] = None
    add_lots: int = 1


@dataclass(frozen=True)
class TradeExecutionInput:
    """Validated domain input passed from Gemini Parser (Worker 4) to Quant Engine (Worker 3)."""

    signal_id: str                  # Canonical "{telegram_msg_id}_v{parse_schema_version}"
    channel_id: str                 # Canonical "tg_{bare_positive_int64}"
    telegram_msg_id: int
    server_ingested_at: str
    segment: Segment
    underlying: str
    instrument_key: str
    side: Literal["BUY", "SELL"]
    order_trigger_type: OrderTriggerType
    claimed_entry_low: float
    claimed_entry_high: float
    stop_loss: Optional[float]
    targets: list[float]
    holding_horizon: HoldingHorizon = "INTRADAY"
    contract_expiry: Optional[str] = None      # YYYY-MM-DD (None if omitted by tipster)
    expiry_explicit: bool = True               # False when option call omits explicit expiry
    is_hero_zero: bool = False                 # Explicit lottery / Hero-Zero call
    option_strike: Optional[float] = None
    option_right: Optional[Literal["CE", "PE"]] = None
    lot_size: Optional[int] = None
    underlying_spot_at_signal: Optional[float] = None
    exchange_ltp_at_post: Optional[float] = None
    source_event_ids: list[str] = field(default_factory=list)
    verification_tier: VerificationTier = "LIVE_STREAM_VERIFIED"
    telegram_date: Optional[str] = None
    telegram_edit_date: Optional[str] = None
    lifecycle_events: list[SignalMutationEvent] = field(default_factory=list)


@dataclass
class TrancheExitRecord:
    tranche_indices: list[int]
    exit_ts: str
    exit_reason: str
    quantity: int
    raw_exit_price: float
    slipped_exit_price: float
    gross_pnl_inr: float
    exit_cost: StatutoryCostBreakdown


@dataclass
class DailyMtmPoint:
    trading_date: str
    mark_price: float
    realized_net_inr: float
    unrealized_mtm_net_inr: float
    cumulative_net_equity_contribution_inr: float


@dataclass
class TradeLedgerRecord:
    """Immutable audit record emitted by Quant Engine (Worker 3) to Firestore & Compliance Layer (Worker 5)."""

    signal_id: str
    channel_id: str
    source_event_ids: list[str]
    verification_tier: VerificationTier
    instrument_key: str
    segment: Segment
    execution_status: ExecutionStatus
    risk_flags: list[str]
    signal_ts: str
    entry_fill_ts: Optional[str]
    final_exit_ts: Optional[str]
    embargo_until: Optional[str]
    claimed_entry_ref: float
    verified_entry_fill: Optional[float]
    allocated_slot_inr: float
    deployed_capital_inr: float
    effective_slot_denom_inr: float
    quantity: int
    lots: int
    tranche_exits: list[TrancheExitRecord]
    gross_pnl_inr: float
    cost_breakdown: StatutoryCostBreakdown
    net_pnl_inr: float
    slot_return_pct: float
    tipster_claimed_pts: float
    verified_net_pts_per_unit: float
    physical_delivery_margin_required_inr: float = 0.0
    entry_price_inflation_inr_per_unit: float = 0.0
    daily_mtm_curve: list[DailyMtmPoint] = field(default_factory=list)


def compute_half_spread_slippage(
    price: float, segment: Segment, impact_multiplier: float = 1.0
) -> float:
    """Half-spread + retail execution slippage per unit, scaled by liquidity impact."""
    if segment in ("NSE_EQ_INTRADAY", "NSE_EQ_DELIVERY", "NFO_FUT", "MCX_FUT"):
        base = 0.0005 * price  # 0.05%
    elif segment in ("NFO_OPTIDX", "BFO_OPTIDX"):
        base = max(0.50, 0.0030 * price)  # max(INR 0.50, 0.30%)
    else:
        base = max(0.75, 0.0060 * price)  # max(INR 0.75, 0.60%)
    return base * impact_multiplier


def apply_slippage(
    raw_price: float,
    exec_side: Literal["BUY", "SELL"],
    segment: Segment,
    impact_multiplier: float = 1.0,
) -> float:
    slip = compute_half_spread_slippage(raw_price, segment, impact_multiplier)
    if exec_side == "BUY":
        return round_tick(raw_price + slip)
    return max(0.05, round_tick(raw_price - slip))


class QuantExecutionEngine:
    """Deterministic paper-trading execution, MTM, and tranche accounting engine."""

    REFERENCE_CAPITAL_INR = 100_000.0
    FIXED_SLOT_INR = 20_000.0
    ALGO_FLOOR_LATENCY_SECONDS = 5
    FAST_HUMAN_LATENCY_SECONDS = 30
    LATENCY_BUFFER_SECONDS = 60  # Canonical 60s human mobile-notification + broker order lag
    SLOW_HUMAN_LATENCY_SECONDS = 180
    RUNAWAY_TOLERANCE_PCT = 0.02  # > upper_bound * 1.02 rejected as UNEXECUTABLE_CHASING

    @classmethod
    def allocate_position(
        cls, signal: TradeExecutionInput, verified_entry_fill: float, signal_date: date
    ) -> tuple[int, int, float, float, list[str]]:
        """Return (quantity, lots, deployed_capital_inr, effective_slot_denom_inr, flags)."""
        flags: list[str] = []
        lot_size = signal.lot_size or get_index_lot_size(signal.underlying, signal_date)

        if signal.segment in ("NSE_EQ_INTRADAY", "NSE_EQ_DELIVERY"):
            qty = max(1, floor(cls.FIXED_SLOT_INR / verified_entry_fill))
            deployed = round(qty * verified_entry_fill, 2)
            denom = max(cls.FIXED_SLOT_INR, deployed)
            return qty, qty, deployed, denom, flags

        if signal.segment in ("NFO_OPTIDX", "NFO_OPTSTK", "BFO_OPTIDX", "MCX_OPT") and signal.side == "BUY":
            one_lot_cost = verified_entry_fill * lot_size
            if one_lot_cost > cls.FIXED_SLOT_INR:
                lots = 1
                flags.append("OVERSIZED_LOT_CAPITAL")
            else:
                lots = max(1, floor(cls.FIXED_SLOT_INR / one_lot_cost))
            qty = lots * lot_size
            deployed = round(qty * verified_entry_fill, 2)
            denom = max(cls.FIXED_SLOT_INR, deployed)
            return qty, lots, deployed, denom, flags

        # Futures or Short Options: 1 minimum exchange lot, SPAN+Exposure margin denominator
        lots = 1
        qty = lot_size
        notional = verified_entry_fill * qty
        margin_rate = 0.15 if signal.segment in ("NFO_FUT", "NFO_OPTIDX", "BFO_OPTIDX") else 0.22
        est_margin = round(max(cls.FIXED_SLOT_INR, notional * margin_rate), 2)
        flags.append("HIGH_MARGIN_INSTRUMENT")
        return qty, lots, est_margin, est_margin, flags

    @classmethod
    def split_tranches(cls, total_qty: int, lot_size: int, num_targets: int, segment: Segment) -> tuple[list[int], list[str]]:
        """Split position across N targets cleanly; preserve lot multiples when possible."""
        flags: list[str] = []
        if num_targets <= 1:
            return [total_qty], flags

        is_lot_bound = segment not in ("NSE_EQ_INTRADAY", "NSE_EQ_DELIVERY")
        total_lots = total_qty // max(1, lot_size)
        if is_lot_bound and total_lots >= num_targets:
            base_lots = total_lots // num_targets
            rem_lots = total_lots % num_targets
            lots_per_t = [base_lots + (1 if i < rem_lots else 0) for i in range(num_targets)]
            return [l * lot_size for l in lots_per_t], flags

        # Sub-lot fractional unit accounting for unit-risk audit when 1 lot < N targets
        if is_lot_bound and total_lots < num_targets:
            flags.append("SUB_LOT_TRANCHE_AUDIT")
        base_q = total_qty // num_targets
        rem_q = total_qty % num_targets
        return [base_q + (1 if i < rem_q else 0) for i in range(num_targets)], flags

    @classmethod
    def detect_pre_signal_front_running(
        cls, signal: TradeExecutionInput, bars: list[MarketBar], t_sig: datetime
    ) -> bool:
        """
        Pre-signal volume/price surge detector (Sadhna / illiquid option front-running check).
        Flags ILLIQUID_FRONT_RUN_RISK when volume in [t_sig - 5m, t_sig) exceeds 5x the
        trailing 20-minute median bar volume on thin liquidity AND price already moved
        >15% (options) or >3% (cash/futures) favorably in [t_sig - 3m, t_sig).
        """
        baseline_vols = [
            b.volume for b in bars
            if b.volume is not None
            and (t_sig - timedelta(minutes=25)) <= parse_ts(b.bar_start) < (t_sig - timedelta(minutes=5))
        ]
        surge_bars = [
            b for b in bars
            if b.volume is not None
            and (t_sig - timedelta(minutes=5)) <= parse_ts(b.bar_start) < t_sig
        ]
        recent_3m = [
            b for b in bars
            if (t_sig - timedelta(minutes=3)) <= parse_ts(b.bar_start) < t_sig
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
        signed_move = ((p_end - p_start) / p_start) if signal.side == "BUY" else ((p_start - p_end) / p_start)
        thresh = 0.15 if signal.segment in ("NFO_OPTIDX", "NFO_OPTSTK", "BFO_OPTIDX", "MCX_OPT") else 0.03
        return signed_move > thresh

    @classmethod
    def simulate_signal(
        cls,
        signal: TradeExecutionInput,
        bars: list[MarketBar],
        simulation_end_ts: Optional[str] = None,
        latency_buffer_seconds: Optional[int] = None,
        execution_mode: Literal["REALISTIC_FOLLOWER", "TOOK_TIP_AND_FORGOT"] = "REALISTIC_FOLLOWER",
    ) -> TradeLedgerRecord:
        lag_s = cls.LATENCY_BUFFER_SECONDS if latency_buffer_seconds is None else latency_buffer_seconds
        effective_sig_str = (
            signal.telegram_date
            if signal.verification_tier == "HISTORICAL_BACKFILL_UNWITNESSED" and signal.telegram_date
            else signal.server_ingested_at
        )
        t_sig = parse_ts(effective_sig_str)
        t_earliest = t_sig + timedelta(seconds=lag_s)
        sig_date = t_sig.date()
        lot_size = signal.lot_size or get_index_lot_size(signal.underlying, sig_date)
        risk_flags: list[str] = []

        claimed_ref = signal.claimed_entry_high if signal.order_trigger_type != "RANGE" else (
            0.5 * (signal.claimed_entry_low + signal.claimed_entry_high)
        )

        # Forensic Fake-Price Mismatch check against actual exchange LTP at post time
        entry_inflation_per_unit = 0.0
        if signal.exchange_ltp_at_post is not None:
            fav_gap = (
                signal.exchange_ltp_at_post - signal.claimed_entry_low
                if signal.side == "BUY"
                else signal.claimed_entry_high - signal.exchange_ltp_at_post
            )
            if fav_gap > max(1.0, 0.02 * signal.exchange_ltp_at_post):
                risk_flags.append("FAKE_RUNNING_PRICE")
                entry_inflation_per_unit = round(max(0.0, fav_gap), 2)

        if signal.is_hero_zero:
            risk_flags.append("HERO_ZERO_LOTTERY")

        # Boundary Gate 1: Unwitnessed historical backfill edit > 15s quarantine
        if signal.verification_tier == "HISTORICAL_BACKFILL_UNWITNESSED":
            if signal.telegram_date and signal.telegram_edit_date:
                edit_lag_s = (parse_ts(signal.telegram_edit_date) - parse_ts(signal.telegram_date)).total_seconds()
                if edit_lag_s > 15.0:
                    risk_flags.append("BACKFILL_UNWITNESSED_EDIT")
                    return cls._empty_record(
                        signal, "QUARANTINED_BACKFILL_EDIT", risk_flags, claimed_ref, entry_inflation_per_unit
                    )
            risk_flags.append("BACKFILL_PRE_ONBOARDING")
        elif signal.verification_tier in SPOT_CHECK_TIERS:
            risk_flags.append("SPOT_CHECK_ONLY_NON_CONTINUOUS")

        # Boundary Gate 1B: Quarantine option tips that omit explicit expiry date/cycle
        is_option = signal.segment in ("NFO_OPTIDX", "NFO_OPTSTK", "BFO_OPTIDX", "MCX_OPT")
        if is_option and signal.contract_expiry is None and not signal.expiry_explicit:
            risk_flags.append("MISSING_EXPIRY_DATE")
            return cls._empty_record(
                signal, "UNEXECUTABLE_MISSING_EXPIRY", risk_flags, claimed_ref, entry_inflation_per_unit
            )

        if signal.stop_loss is None:
            risk_flags.append("MISSING_STOP_LOSS")

        # Boundary Gate 2: Pre-signal illiquid option / micro-cap front-running detector
        impact_mult = 1.0
        if cls.detect_pre_signal_front_running(signal, bars, t_sig):
            risk_flags.append("ILLIQUID_FRONT_RUN_RISK")
            impact_mult = 2.0

        expiry_dt = date.fromisoformat(signal.contract_expiry) if signal.contract_expiry else None
        if signal.segment == "NFO_OPTSTK" and expiry_dt is not None:
            if trading_days_between(sig_date, expiry_dt) <= 4:
                risk_flags.append("STOCK_OPTION_PHYSICAL_DELIVERY_TRAP")
                impact_mult = max(impact_mult, 2.0)

        # Filter bars whose execution opportunity starts >= t_earliest (zero look-ahead bias)
        eligible_bars = [
            b for b in bars
            if parse_ts(b.bar_start) >= t_earliest
            and (simulation_end_ts is None or parse_ts(b.bar_start) <= parse_ts(simulation_end_ts))
        ]

        if not eligible_bars:
            return cls._empty_record(
                signal, "UNTRIGGERED_EXPIRED", risk_flags, claimed_ref, entry_inflation_per_unit
            )

        # Phase 1: Entry Fill Resolution
        entry_bar_idx: Optional[int] = None
        raw_entry_price: Optional[float] = None
        exit_side: Literal["BUY", "SELL"] = "SELL" if signal.side == "BUY" else "BUY"

        first_bar = eligible_bars[0]
        p_mkt_0 = first_bar.open
        upper_cap = signal.claimed_entry_high * (1.0 + cls.RUNAWAY_TOLERANCE_PCT)
        lower_cap = signal.claimed_entry_low * (1.0 - cls.RUNAWAY_TOLERANCE_PCT)

        # Immediate runaway check at t_earliest
        if signal.side == "BUY":
            if p_mkt_0 > upper_cap or (signal.targets and p_mkt_0 >= signal.targets[0]):
                risk_flags.append("RUNAWAY_PRICE_AT_INGESTION")
                return cls._empty_record(
                    signal, "UNEXECUTABLE_CHASING", risk_flags, claimed_ref, entry_inflation_per_unit
                )
        else:
            if p_mkt_0 < lower_cap or (signal.targets and p_mkt_0 <= signal.targets[0]):
                risk_flags.append("RUNAWAY_PRICE_AT_INGESTION")
                return cls._empty_record(
                    signal, "UNEXECUTABLE_CHASING", risk_flags, claimed_ref, entry_inflation_per_unit
                )

        for idx, bar in enumerate(eligible_bars):
            b_dt = parse_ts(bar.bar_start)
            # Reconciled intraday cutoff for new PENDING_ENTRY orders: 15:00 IST on signal day
            if signal.holding_horizon == "INTRADAY" and (
                b_dt.date() > sig_date or b_dt.time() > time(15, 0)
            ):
                break

            cancelled = any(
                ev.action == "CANCEL_UNTRIGGERED" and parse_ts(ev.event_ts) <= b_dt
                for ev in signal.lifecycle_events
            )
            if cancelled:
                return cls._empty_record(
                    signal, "CANCELLED_BEFORE_FILL", risk_flags, claimed_ref, entry_inflation_per_unit
                )

            if signal.order_trigger_type == "CMP":
                entry_bar_idx = idx
                raw_entry_price = bar.open
                break

            if signal.order_trigger_type == "ABOVE" and signal.side == "BUY":
                trig = signal.claimed_entry_high
                if bar.open >= trig:
                    if bar.open > upper_cap:
                        risk_flags.append("GAP_BEYOND_STOP_LIMIT")
                        return cls._empty_record(
                            signal, "UNEXECUTABLE_CHASING", risk_flags, claimed_ref, entry_inflation_per_unit
                        )
                    entry_bar_idx = idx
                    raw_entry_price = bar.open
                    break
                if bar.high >= trig:
                    entry_bar_idx = idx
                    raw_entry_price = trig
                    break

            elif signal.order_trigger_type == "BELOW" and signal.side == "SELL":
                trig = signal.claimed_entry_low
                if bar.open <= trig:
                    if bar.open < lower_cap:
                        risk_flags.append("GAP_BEYOND_STOP_LIMIT")
                        return cls._empty_record(
                            signal, "UNEXECUTABLE_CHASING", risk_flags, claimed_ref, entry_inflation_per_unit
                        )
                    entry_bar_idx = idx
                    raw_entry_price = bar.open
                    break
                if bar.low <= trig:
                    entry_bar_idx = idx
                    raw_entry_price = trig
                    break

            elif signal.order_trigger_type == "RANGE" and signal.side == "BUY":
                low_b, high_b = signal.claimed_entry_low, signal.claimed_entry_high
                if low_b <= bar.open <= upper_cap:
                    entry_bar_idx = idx
                    raw_entry_price = bar.open
                    break
                if bar.open < low_b and bar.high >= low_b:
                    entry_bar_idx = idx
                    raw_entry_price = low_b
                    break

        if entry_bar_idx is None or raw_entry_price is None:
            return cls._empty_record(
                signal, "UNTRIGGERED_EXPIRED", risk_flags, claimed_ref, entry_inflation_per_unit
            )

        entry_bar = eligible_bars[entry_bar_idx]
        entry_ts = entry_bar.bar_start
        verified_entry = apply_slippage(raw_entry_price, signal.side, signal.segment, impact_mult)
        qty, lots, deployed_inr, slot_denom_inr, alloc_flags = cls.allocate_position(
            signal, verified_entry, parse_ts(entry_ts).date()
        )
        risk_flags.extend(alloc_flags)

        is_lot_bound = signal.segment not in ("NSE_EQ_INTRADAY", "NSE_EQ_DELIVERY")

        # Boundary Gate 3: Illiquid Strike / Zero-Volume Rejection
        illiquid_vol = entry_bar.volume is not None and (
            entry_bar.volume <= 0 or qty > 0.20 * entry_bar.volume
        )
        illiquid_oi = (
            is_lot_bound
            and entry_bar.open_interest is not None
            and entry_bar.open_interest < (50 * lot_size)
        )
        if illiquid_vol or illiquid_oi:
            risk_flags.append("ILLIQUID_STRIKE_REJECTED")
            return cls._empty_record(
                signal, "ILLIQUID_STRIKE_REJECTED", risk_flags, claimed_ref, entry_inflation_per_unit
            )

        active_targets = list(signal.targets)
        num_targets = max(1, len(active_targets))
        tranche_qtys, split_flags = cls.split_tranches(qty, lot_size, num_targets, signal.segment)
        risk_flags.extend(split_flags)

        entry_slip_inr = round(abs(verified_entry - raw_entry_price) * qty, 2)
        entry_cost = StatutoryCostEngine.compute_leg_cost(
            segment=signal.segment,
            leg_side=signal.side,
            turnover=verified_entry * qty,
            trade_date=parse_ts(entry_ts).date(),
            num_orders=1,
            slippage_inr=entry_slip_inr,
        )
        extra_entry_costs: list[StatutoryCostBreakdown] = []

        # Phase 2: Tranche Lifecycle Simulation + Daily MTM Tracking
        tranche_open = [True] * num_targets
        tranche_exits: list[TrancheExitRecord] = []
        active_sl = signal.stop_loss
        tipster_best_claimed_pts = 0.0
        daily_mtm: list[DailyMtmPoint] = []
        applied_events: set[int] = set()
        peak_phys_margin_inr = 0.0
        entry_date_val = parse_ts(entry_ts).date()

        for idx in range(entry_bar_idx, len(eligible_bars)):
            bar = eligible_bars[idx]
            b_dt = parse_ts(bar.bar_start)
            b_date = b_dt.date()

            # Track physical delivery margin on NFO_OPTSTK during expiry week [E-4, E-0]
            if signal.segment == "NFO_OPTSTK" and expiry_dt is not None and any(tranche_open):
                d_rem = trading_days_between(b_date, expiry_dt)
                if d_rem <= 4:
                    if "STOCK_OPTION_PHYSICAL_DELIVERY_TRAP" not in risk_flags:
                        risk_flags.append("STOCK_OPTION_PHYSICAL_DELIVERY_TRAP")
                        impact_mult = max(impact_mult, 2.0)
                    rem_q_now = sum(q for q, o in zip(tranche_qtys, tranche_open) if o)
                    spot_ref = (
                        bar.underlying_spot_close
                        or signal.underlying_spot_at_signal
                        or signal.option_strike
                        or 0.0
                    )
                    m_req = compute_stock_option_delivery_margin(
                        d_rem, spot_ref, signal.option_strike or 0.0, signal.option_right, rem_q_now
                    )
                    peak_phys_margin_inr = max(peak_phys_margin_inr, m_req)
                    # Unfunded retail slot forced out by broker RMS at 15:15 IST cutoff
                    if m_req > cls.FIXED_SLOT_INR and b_dt.time() >= time(15, 15):
                        cls._close_tranches(
                            open_indices=[i for i, o in enumerate(tranche_open) if o],
                            tranche_open=tranche_open,
                            tranche_qtys=tranche_qtys,
                            tranche_exits=tranche_exits,
                            exit_ts=bar.bar_start,
                            reason="RMS_PHYSICAL_MARGIN_SQUAREOFF",
                            raw_price=bar.open,
                            signal=signal,
                            verified_entry=verified_entry,
                            exit_side=exit_side,
                            impact_mult=impact_mult,
                            rms_auto_squareoff=True,
                        )
                        all_entry_c = StatutoryCostEngine.merge([entry_cost] + extra_entry_costs)
                        cls._maybe_record_eod_mtm(
                            bar, eligible_bars, idx, tranche_open, tranche_qtys, qty, tranche_exits,
                            all_entry_c, verified_entry, signal, exit_side, daily_mtm, impact_mult
                        )
                        continue

            # Line 2 processes chat mutations; Line 3 ("Took Tip & Forgot") ignores chat replies
            if execution_mode == "REALISTIC_FOLLOWER":
                for ev_idx, ev in enumerate(signal.lifecycle_events):
                    if ev_idx in applied_events:
                        continue
                    ev_dt = parse_ts(ev.event_ts)
                    if ev.action in ("TRAIL_SL_TO_COST", "MODIFY_SL"):
                        if parse_ts(entry_ts) <= ev_dt < b_dt:
                            if ev.action == "TRAIL_SL_TO_COST":
                                active_sl = verified_entry
                            elif ev.new_sl is not None:
                                active_sl = ev.new_sl
                            applied_events.add(ev_idx)
                    elif ev.action == "ADD_AVERAGE_LOT":
                        ev_exec_dt = ev_dt + timedelta(seconds=lag_s)
                        if parse_ts(entry_ts) <= ev_dt and b_dt >= ev_exec_dt and any(tranche_open):
                            add_l = max(1, ev.add_lots)
                            add_q = add_l * lot_size if is_lot_bound else max(
                                1, floor(cls.FIXED_SLOT_INR / bar.open)
                            )
                            add_fill = apply_slippage(bar.open, signal.side, signal.segment, impact_mult)
                            add_slip = round(abs(add_fill - bar.open) * add_q, 2)
                            add_c = StatutoryCostEngine.compute_leg_cost(
                                segment=signal.segment,
                                leg_side=signal.side,
                                turnover=add_fill * add_q,
                                trade_date=b_date,
                                num_orders=1,
                                slippage_inr=add_slip,
                            )
                            extra_entry_costs.append(add_c)
                            rem_q = sum(q for q, o in zip(tranche_qtys, tranche_open) if o)
                            verified_entry = round(
                                (verified_entry * rem_q + add_fill * add_q) / max(1, rem_q + add_q), 4
                            )
                            for t_i in range(len(tranche_open)):
                                if tranche_open[t_i]:
                                    tranche_qtys[t_i] += add_q
                                    break
                            qty += add_q
                            lots += add_l
                            deployed_inr = round(deployed_inr + add_fill * add_q, 2)
                            slot_denom_inr = max(cls.FIXED_SLOT_INR, deployed_inr)
                            if active_sl is None:
                                risk_flags.append("AVERAGING_DOWN_NO_SL")
                            applied_events.add(ev_idx)
                    elif ev.action in ("EXIT_ALL_CMP", "BOOK_PARTIAL", "SAFE_RISKY_FORK_50_50"):
                        ev_exec_dt = ev_dt + timedelta(seconds=lag_s)
                        if parse_ts(entry_ts) <= ev_dt and b_dt >= ev_exec_dt and any(tranche_open):
                            rem_qty = sum(q for q, o in zip(tranche_qtys, tranche_open) if o)
                            if ev.action == "EXIT_ALL_CMP":
                                cls._close_tranches(
                                    open_indices=[i for i, o in enumerate(tranche_open) if o],
                                    tranche_open=tranche_open,
                                    tranche_qtys=tranche_qtys,
                                    tranche_exits=tranche_exits,
                                    exit_ts=bar.bar_start,
                                    reason="CHANNEL_EXIT_MSG",
                                    raw_price=bar.open,
                                    signal=signal,
                                    verified_entry=verified_entry,
                                    exit_side=exit_side,
                                    impact_mult=impact_mult,
                                )
                            elif ev.action == "BOOK_PARTIAL" and rem_qty > 0:
                                frac = max(0.0, min(1.0, ev.exit_fraction or 0.5))
                                if is_lot_bound and (rem_qty // max(1, lot_size)) >= 2:
                                    rem_lots = rem_qty // lot_size
                                    book_lots = max(1, min(rem_lots, round(rem_lots * frac)))
                                    book_qty = book_lots * lot_size
                                else:
                                    if is_lot_bound and rem_qty <= lot_size and frac < 1.0:
                                        risk_flags.append("SUB_LOT_TRANCHE_AUDIT")
                                    book_qty = max(1, min(rem_qty, round(rem_qty * frac)))
                                tipster_best_claimed_pts = max(
                                    tipster_best_claimed_pts, abs(bar.open - claimed_ref)
                                )
                                cls._close_partial_quantity(
                                    book_qty=book_qty,
                                    tranche_open=tranche_open,
                                    tranche_qtys=tranche_qtys,
                                    tranche_exits=tranche_exits,
                                    exit_ts=bar.bar_start,
                                    reason="BOOK_PARTIAL_MSG",
                                    raw_price=bar.open,
                                    signal=signal,
                                    verified_entry=verified_entry,
                                    exit_side=exit_side,
                                    impact_mult=impact_mult,
                                )
                            elif ev.action == "SAFE_RISKY_FORK_50_50" and rem_qty > 0:
                                risk_flags.append("SAFE_RISKY_FORK_PENALTY")
                                if is_lot_bound and (rem_qty // max(1, lot_size)) >= 2:
                                    safe_lots = (rem_qty // lot_size) // 2
                                    safe_qty = safe_lots * lot_size
                                else:
                                    if is_lot_bound:
                                        risk_flags.append("SUB_LOT_TRANCHE_AUDIT")
                                    safe_qty = max(1, rem_qty // 2)
                                tipster_best_claimed_pts = max(
                                    tipster_best_claimed_pts, abs(bar.open - claimed_ref)
                                )
                                cls._close_partial_quantity(
                                    book_qty=safe_qty,
                                    tranche_open=tranche_open,
                                    tranche_qtys=tranche_qtys,
                                    tranche_exits=tranche_exits,
                                    exit_ts=bar.bar_start,
                                    reason="SAFE_FORK_50PCT_EXIT",
                                    raw_price=bar.open,
                                    signal=signal,
                                    verified_entry=verified_entry,
                                    exit_side=exit_side,
                                    impact_mult=impact_mult,
                                )
                                hold_rem = rem_qty - safe_qty
                                tranche_qtys = [hold_rem]
                                tranche_open = [hold_rem > 0]
                                if ev.fork_hold_sl is not None:
                                    active_sl = ev.fork_hold_sl
                                if ev.fork_hold_target is not None:
                                    active_targets = [ev.fork_hold_target]
                                elif active_targets:
                                    active_targets = [active_targets[-1]]
                            applied_events.add(ev_idx)

            all_entry_c = StatutoryCostEngine.merge([entry_cost] + extra_entry_costs)
            if not any(tranche_open):
                cls._maybe_record_eod_mtm(
                    bar, eligible_bars, idx, tranche_open, tranche_qtys, qty, tranche_exits,
                    all_entry_c, verified_entry, signal, exit_side, daily_mtm, impact_mult
                )
                continue

            # Reconciled forced intraday square-off at 15:15 IST
            if signal.holding_horizon == "INTRADAY" and b_dt.time() >= time(15, 15):
                cls._close_tranches(
                    open_indices=[i for i, o in enumerate(tranche_open) if o],
                    tranche_open=tranche_open,
                    tranche_qtys=tranche_qtys,
                    tranche_exits=tranche_exits,
                    exit_ts=bar.bar_start,
                    reason="INTRADAY_1515_AUTO_SQUAREOFF",
                    raw_price=bar.open,
                    signal=signal,
                    verified_entry=verified_entry,
                    exit_side=exit_side,
                    impact_mult=impact_mult,
                )
                risk_flags.append("INTRADAY_FORCED_SQUAREOFF")
                cls._maybe_record_eod_mtm(
                    bar, eligible_bars, idx, tranche_open, tranche_qtys, qty, tranche_exits,
                    all_entry_c, verified_entry, signal, exit_side, daily_mtm, impact_mult
                )
                continue

            # Forced derivative contract expiry settlement at 15:29 IST on expiry date
            if expiry_dt is not None and b_date == expiry_dt and b_dt.time() >= time(15, 29):
                spot = bar.underlying_spot_close if bar.underlying_spot_close is not None else bar.close
                intrinsic = 0.0
                if signal.option_strike is not None and signal.option_right is not None:
                    if signal.option_right == "CE":
                        intrinsic = max(0.0, spot - signal.option_strike)
                    else:
                        intrinsic = max(0.0, signal.option_strike - spot)
                    settlement_raw = max(intrinsic, 0.05)
                else:
                    settlement_raw = bar.close

                if intrinsic == 0.0 and is_option:
                    risk_flags.append("OTM_EXPIRY_WIPEOUT")

                is_itm_optidx = (
                    intrinsic > 0.05
                    and signal.segment in ("NFO_OPTIDX", "BFO_OPTIDX")
                    and signal.side == "BUY"
                )
                is_itm_optstk = (
                    intrinsic > 0.05
                    and signal.segment == "NFO_OPTSTK"
                    and signal.side == "BUY"
                )
                cls._close_tranches(
                    open_indices=[i for i, o in enumerate(tranche_open) if o],
                    tranche_open=tranche_open,
                    tranche_qtys=tranche_qtys,
                    tranche_exits=tranche_exits,
                    exit_ts=bar.bar_start,
                    reason="EXPIRY_1529_FORCED_SETTLEMENT",
                    raw_price=settlement_raw,
                    signal=signal,
                    verified_entry=verified_entry,
                    exit_side=exit_side,
                    impact_mult=impact_mult,
                    no_slippage=(intrinsic == 0.0 or is_itm_optidx),
                    is_expiry_itm_exercise=is_itm_optidx,
                    rms_auto_squareoff=is_itm_optstk,
                )
                risk_flags.append("EXPIRY_FORCED_SETTLEMENT")
                cls._maybe_record_eod_mtm(
                    bar, eligible_bars, idx, tranche_open, tranche_qtys, qty, tranche_exits,
                    all_entry_c, verified_entry, signal, exit_side, daily_mtm, impact_mult
                )
                continue

            # Line 3 ("Took Tip & Forgot") holds passively without mid-day OCO target/SL brackets
            if execution_mode == "TOOK_TIP_AND_FORGOT":
                cls._maybe_record_eod_mtm(
                    bar, eligible_bars, idx, tranche_open, tranche_qtys, qty, tranche_exits,
                    all_entry_c, verified_entry, signal, exit_side, daily_mtm, impact_mult
                )
                continue

            # Check SL and Target hits within this bar (REALISTIC_FOLLOWER mode)
            sl_hit = False
            if active_sl is not None:
                sl_hit = (bar.low <= active_sl) if signal.side == "BUY" else (bar.high >= active_sl)
                if sl_hit and b_date > entry_date_val:
                    if (signal.side == "BUY" and bar.open < active_sl) or (
                        signal.side == "SELL" and bar.open > active_sl
                    ):
                        risk_flags.append("BTST_GAP_THROUGH_SL")

            hit_target_indices: list[int] = []
            for t_idx, is_open in enumerate(tranche_open):
                if not is_open or t_idx >= len(active_targets):
                    continue
                tgt = active_targets[t_idx]
                t_crossed = (bar.high >= tgt) if signal.side == "BUY" else (bar.low <= tgt)
                if t_crossed:
                    hit_target_indices.append(t_idx)

            # Intrabar tie-breaker when BOTH SL and at least one Target cross in the same 1-min bar
            if sl_hit and hit_target_indices and active_sl is not None:
                target_first_indices: list[int] = []
                if bar.one_sec_prices:
                    for p_sec in bar.one_sec_prices:
                        if (signal.side == "BUY" and p_sec <= active_sl) or (
                            signal.side == "SELL" and p_sec >= active_sl
                        ):
                            break
                        for t_idx in hit_target_indices:
                            tgt = active_targets[t_idx]
                            if t_idx not in target_first_indices:
                                if (signal.side == "BUY" and p_sec >= tgt) or (
                                    signal.side == "SELL" and p_sec <= tgt
                                ):
                                    target_first_indices.append(t_idx)
                else:
                    risk_flags.append("INTRABAR_SL_TIEBREAKER")

                if target_first_indices:
                    for t_idx in target_first_indices:
                        tgt = active_targets[t_idx]
                        tipster_best_claimed_pts = max(
                            tipster_best_claimed_pts, abs(tgt - claimed_ref)
                        )
                        cls._close_tranches(
                            open_indices=[t_idx],
                            tranche_open=tranche_open,
                            tranche_qtys=tranche_qtys,
                            tranche_exits=tranche_exits,
                            exit_ts=bar.bar_start,
                            reason=f"T{t_idx + 1}_HIT",
                            raw_price=tgt,
                            signal=signal,
                            verified_entry=verified_entry,
                            exit_side=exit_side,
                            impact_mult=impact_mult,
                        )
                remaining_open = [i for i, o in enumerate(tranche_open) if o]
                if remaining_open:
                    sl_raw = min(bar.open, active_sl) if signal.side == "BUY" else max(bar.open, active_sl)
                    if idx == entry_bar_idx:
                        sl_raw = active_sl
                    cls._close_tranches(
                        open_indices=remaining_open,
                        tranche_open=tranche_open,
                        tranche_qtys=tranche_qtys,
                        tranche_exits=tranche_exits,
                        exit_ts=bar.bar_start,
                        reason="SL_HIT",
                        raw_price=sl_raw,
                        signal=signal,
                        verified_entry=verified_entry,
                        exit_side=exit_side,
                        impact_mult=impact_mult,
                    )

            elif sl_hit and active_sl is not None:
                remaining_open = [i for i, o in enumerate(tranche_open) if o]
                sl_raw = min(bar.open, active_sl) if signal.side == "BUY" else max(bar.open, active_sl)
                if idx == entry_bar_idx:
                    sl_raw = active_sl
                cls._close_tranches(
                    open_indices=remaining_open,
                    tranche_open=tranche_open,
                    tranche_qtys=tranche_qtys,
                    tranche_exits=tranche_exits,
                    exit_ts=bar.bar_start,
                    reason="SL_HIT",
                    raw_price=sl_raw,
                    signal=signal,
                    verified_entry=verified_entry,
                    exit_side=exit_side,
                    impact_mult=impact_mult,
                )

            elif hit_target_indices:
                for t_idx in hit_target_indices:
                    tgt = active_targets[t_idx]
                    tipster_best_claimed_pts = max(
                        tipster_best_claimed_pts, abs(tgt - claimed_ref)
                    )
                    tgt_raw = max(bar.open, tgt) if signal.side == "BUY" else min(bar.open, tgt)
                    if idx == entry_bar_idx:
                        tgt_raw = tgt
                    cls._close_tranches(
                        open_indices=[t_idx],
                        tranche_open=tranche_open,
                        tranche_qtys=tranche_qtys,
                        tranche_exits=tranche_exits,
                        exit_ts=bar.bar_start,
                        reason=f"T{t_idx + 1}_HIT",
                        raw_price=tgt_raw,
                        signal=signal,
                        verified_entry=verified_entry,
                        exit_side=exit_side,
                        impact_mult=impact_mult,
                    )

            cls._maybe_record_eod_mtm(
                bar, eligible_bars, idx, tranche_open, tranche_qtys, qty, tranche_exits,
                all_entry_c, verified_entry, signal, exit_side, daily_mtm, impact_mult
            )

        status: ExecutionStatus = "OPEN_MTM" if any(tranche_open) else "CLOSED"
        realized_gross = round(sum(t.gross_pnl_inr for t in tranche_exits), 2)
        all_costs = [entry_cost] + extra_entry_costs + [t.exit_cost for t in tranche_exits]

        unrealized_gross = 0.0
        if status == "OPEN_MTM":
            last_bar = eligible_bars[-1]
            rem_qty = sum(q for q, o in zip(tranche_qtys, tranche_open) if o)
            mtm_exit = apply_slippage(last_bar.close, exit_side, signal.segment, impact_mult)
            mtm_slip_inr = round(abs(last_bar.close - mtm_exit) * rem_qty, 2)
            sign = 1.0 if signal.side == "BUY" else -1.0
            unrealized_gross = round(sign * (mtm_exit - verified_entry) * rem_qty, 2)
            est_open_exit_cost = StatutoryCostEngine.compute_leg_cost(
                segment=signal.segment,
                leg_side=exit_side,
                turnover=mtm_exit * rem_qty,
                trade_date=parse_ts(last_bar.bar_start).date(),
                num_orders=1,
                slippage_inr=mtm_slip_inr,
            )
            all_costs.append(est_open_exit_cost)

        merged_cost = StatutoryCostEngine.merge(all_costs)
        total_gross = round(realized_gross + unrealized_gross, 2)
        net_pnl = round(total_gross - merged_cost.total_cost_inr, 2)

        if tipster_best_claimed_pts > 0 and net_pnl < 0:
            risk_flags.append("PARTIAL_T1_REVERSAL_LOSS")

        final_exit_ts = tranche_exits[-1].exit_ts if status == "CLOSED" and tranche_exits else None
        embargo_ts = (
            f"{parse_ts(final_exit_ts).date().isoformat()}T15:45:00"
            if final_exit_ts is not None
            else None
        )
        src_events = signal.source_event_ids or [f"{signal.telegram_msg_id}_MESSAGE_CREATED_0"]
        slot_ret_pct = round((net_pnl / slot_denom_inr) * 100.0, 4)
        net_pts = round(net_pnl / max(1, qty), 4)
        dedup_flags = list(dict.fromkeys(risk_flags))

        return TradeLedgerRecord(
            signal_id=signal.signal_id,
            channel_id=signal.channel_id,
            source_event_ids=src_events,
            verification_tier=signal.verification_tier,
            instrument_key=signal.instrument_key,
            segment=signal.segment,
            execution_status=status,
            risk_flags=dedup_flags,
            signal_ts=effective_sig_str,
            entry_fill_ts=entry_ts,
            final_exit_ts=final_exit_ts,
            embargo_until=embargo_ts,
            claimed_entry_ref=claimed_ref,
            verified_entry_fill=verified_entry,
            allocated_slot_inr=cls.FIXED_SLOT_INR,
            deployed_capital_inr=deployed_inr,
            effective_slot_denom_inr=slot_denom_inr,
            quantity=qty,
            lots=lots,
            tranche_exits=tranche_exits,
            gross_pnl_inr=total_gross,
            cost_breakdown=merged_cost,
            net_pnl_inr=net_pnl,
            slot_return_pct=slot_ret_pct,
            tipster_claimed_pts=round(tipster_best_claimed_pts, 2),
            verified_net_pts_per_unit=net_pts,
            physical_delivery_margin_required_inr=round(peak_phys_margin_inr, 2),
            entry_price_inflation_inr_per_unit=entry_inflation_per_unit,
            daily_mtm_curve=daily_mtm,
        )

    @classmethod
    def _close_partial_quantity(
        cls,
        book_qty: int,
        tranche_open: list[bool],
        tranche_qtys: list[int],
        tranche_exits: list[TrancheExitRecord],
        exit_ts: str,
        reason: str,
        raw_price: float,
        signal: TradeExecutionInput,
        verified_entry: float,
        exit_side: Literal["BUY", "SELL"],
        impact_mult: float = 1.0,
    ) -> None:
        rem_to_book = book_qty
        touched_indices: list[int] = []
        for i in range(len(tranche_open)):
            if not tranche_open[i] or rem_to_book <= 0:
                continue
            take = min(tranche_qtys[i], rem_to_book)
            tranche_qtys[i] -= take
            rem_to_book -= take
            touched_indices.append(i)
            if tranche_qtys[i] == 0:
                tranche_open[i] = False

        actual_booked = book_qty - rem_to_book
        if actual_booked <= 0:
            return
        slipped_price = apply_slippage(raw_price, exit_side, signal.segment, impact_mult)
        slip_inr = round(abs(raw_price - slipped_price) * actual_booked, 2)
        sign = 1.0 if signal.side == "BUY" else -1.0
        gross = round(sign * (slipped_price - verified_entry) * actual_booked, 2)
        cost = StatutoryCostEngine.compute_leg_cost(
            segment=signal.segment,
            leg_side=exit_side,
            turnover=slipped_price * actual_booked,
            trade_date=parse_ts(exit_ts).date(),
            num_orders=1,
            slippage_inr=slip_inr,
        )
        tranche_exits.append(
            TrancheExitRecord(
                tranche_indices=touched_indices,
                exit_ts=exit_ts,
                exit_reason=reason,
                quantity=actual_booked,
                raw_exit_price=round(raw_price, 2),
                slipped_exit_price=slipped_price,
                gross_pnl_inr=gross,
                exit_cost=cost,
            )
        )

    @classmethod
    def _close_tranches(
        cls,
        open_indices: list[int],
        tranche_open: list[bool],
        tranche_qtys: list[int],
        tranche_exits: list[TrancheExitRecord],
        exit_ts: str,
        reason: str,
        raw_price: float,
        signal: TradeExecutionInput,
        verified_entry: float,
        exit_side: Literal["BUY", "SELL"],
        impact_mult: float = 1.0,
        no_slippage: bool = False,
        is_expiry_itm_exercise: bool = False,
        rms_auto_squareoff: bool = False,
    ) -> None:
        exit_qty = sum(tranche_qtys[i] for i in open_indices)
        for i in open_indices:
            tranche_open[i] = False

        slipped_price = round_tick(raw_price) if no_slippage else apply_slippage(
            raw_price, exit_side, signal.segment, impact_mult
        )
        slip_inr = round(abs(raw_price - slipped_price) * exit_qty, 2)
        sign = 1.0 if signal.side == "BUY" else -1.0
        gross = round(sign * (slipped_price - verified_entry) * exit_qty, 2)
        cost = StatutoryCostEngine.compute_leg_cost(
            segment=signal.segment,
            leg_side=exit_side,
            turnover=slipped_price * exit_qty,
            trade_date=parse_ts(exit_ts).date(),
            num_orders=1,
            slippage_inr=slip_inr,
            is_expiry_itm_exercise=is_expiry_itm_exercise,
            intrinsic_turnover=slipped_price * exit_qty if is_expiry_itm_exercise else 0.0,
            rms_auto_squareoff=rms_auto_squareoff,
        )
        tranche_exits.append(
            TrancheExitRecord(
                tranche_indices=open_indices,
                exit_ts=exit_ts,
                exit_reason=reason,
                quantity=exit_qty,
                raw_exit_price=round(raw_price, 2),
                slipped_exit_price=slipped_price,
                gross_pnl_inr=gross,
                exit_cost=cost,
            )
        )

    @classmethod
    def _maybe_record_eod_mtm(
        cls,
        bar: MarketBar,
        bars: list[MarketBar],
        idx: int,
        tranche_open: list[bool],
        tranche_qtys: list[int],
        initial_total_qty: int,
        tranche_exits: list[TrancheExitRecord],
        entry_cost: StatutoryCostBreakdown,
        verified_entry: float,
        signal: TradeExecutionInput,
        exit_side: Literal["BUY", "SELL"],
        daily_mtm: list[DailyMtmPoint],
        impact_mult: float = 1.0,
    ) -> None:
        cur_date = parse_ts(bar.bar_start).date()
        is_last_bar_of_day = (
            idx == len(bars) - 1
            or parse_ts(bars[idx + 1].bar_start).date() != cur_date
        )
        if not is_last_bar_of_day:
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
            DailyMtmPoint(
                trading_date=cur_date.isoformat(),
                mark_price=bar.close,
                realized_net_inr=realized_net,
                unrealized_mtm_net_inr=unrealized_net,
                cumulative_net_equity_contribution_inr=round(realized_net + unrealized_net, 2),
            )
        )

    @classmethod
    def _empty_record(
        cls,
        signal: TradeExecutionInput,
        status: ExecutionStatus,
        flags: list[str],
        claimed_ref: float,
        entry_inflation_per_unit: float = 0.0,
    ) -> TradeLedgerRecord:
        src_events = signal.source_event_ids or [f"{signal.telegram_msg_id}_MESSAGE_CREATED_0"]
        return TradeLedgerRecord(
            signal_id=signal.signal_id,
            channel_id=signal.channel_id,
            source_event_ids=src_events,
            verification_tier=signal.verification_tier,
            instrument_key=signal.instrument_key,
            segment=signal.segment,
            execution_status=status,
            risk_flags=list(dict.fromkeys(flags)),
            signal_ts=signal.server_ingested_at,
            entry_fill_ts=None,
            final_exit_ts=None,
            embargo_until=None,
            claimed_entry_ref=claimed_ref,
            verified_entry_fill=None,
            allocated_slot_inr=cls.FIXED_SLOT_INR,
            deployed_capital_inr=0.0,
            effective_slot_denom_inr=cls.FIXED_SLOT_INR,
            quantity=0,
            lots=0,
            tranche_exits=[],
            gross_pnl_inr=0.0,
            cost_breakdown=StatutoryCostBreakdown(regime_id="NONE"),
            net_pnl_inr=0.0,
            slot_return_pct=0.0,
            tipster_claimed_pts=0.0,
            verified_net_pts_per_unit=0.0,
            physical_delivery_margin_required_inr=0.0,
            entry_price_inflation_inr_per_unit=entry_inflation_per_unit,
            daily_mtm_curve=[],
        )


@dataclass
class WindowReport:
    window_name: str
    start_date: str
    end_date: str
    executable_trades_count: int
    unexecutable_chasing_count: int
    missing_expiry_quarantine_count: int
    illiquid_strike_rejected_count: int
    backfill_edited_quarantine_count: int
    rollup_promotion_blocked: bool
    window_warnings: list[str]
    peak_concurrent_capital_inr: float
    effective_capital_denom_inr: float
    window_net_pnl_inr: float
    window_return_pct: float
    win_rate_pct: float
    profit_factor: Optional[float]
    max_drawdown_pct: float
    per_trade_expectancy_pct: float


class WindowSlicer:
    """Telescoping MTM window aggregator across 7d, 30d, 90d, Q1-Q4, 100_trades, and since_joined."""

    BASE_CAPITAL_INR = 100_000.0

    @staticmethod
    def value_at_date(rec: TradeLedgerRecord, anchor_date: date) -> float:
        """Cumulative net equity contribution V_i(d) as of close of anchor_date."""
        if rec.execution_status not in ("CLOSED", "OPEN_MTM") or rec.entry_fill_ts is None:
            return 0.0
        entry_d = parse_ts(rec.entry_fill_ts).date()
        if anchor_date < entry_d:
            return 0.0
        val = 0.0
        for pt in rec.daily_mtm_curve:
            if date.fromisoformat(pt.trading_date) <= anchor_date:
                val = pt.cumulative_net_equity_contribution_inr
            else:
                break
        return val

    @classmethod
    def compute_date_window(
        cls,
        window_name: str,
        records: list[TradeLedgerRecord],
        start_date: date,
        end_date: date,
        joined_at_ts: Optional[str] = None,
        has_audit_gap: bool = False,
    ) -> WindowReport:
        prior_anchor = start_date - timedelta(days=1)
        warnings: list[str] = []
        if has_audit_gap:
            warnings.append("INCOMPLETE_STREAM_GAP_WARNING")

        # Exclude BOT_FORWARD_SPOT_CHECK and BOT_FORWARD_UNATTESTED_ORIGIN from continuous channel rollups
        stream_records = [
            r for r in records if r.verification_tier not in SPOT_CHECK_TIERS
        ]
        if any(r.verification_tier in SPOT_CHECK_TIERS for r in records):
            warnings.append("SPOT_CHECK_FORWARDS_EXCLUDED")

        # Cohort filter: since_joined strictly excludes pre-join signals
        if joined_at_ts is not None:
            j_dt = parse_ts(joined_at_ts)
            cohort = [r for r in stream_records if parse_ts(r.signal_ts) >= j_dt]
        else:
            cohort = list(stream_records)

        chasing_count = sum(
            1 for r in cohort
            if r.execution_status == "UNEXECUTABLE_CHASING"
            and start_date <= parse_ts(r.signal_ts).date() <= end_date
        )
        missing_expiry_count = sum(
            1 for r in cohort
            if r.execution_status == "UNEXECUTABLE_MISSING_EXPIRY"
            and start_date <= parse_ts(r.signal_ts).date() <= end_date
        )
        illiquid_rejected_count = sum(
            1 for r in cohort
            if r.execution_status == "ILLIQUID_STRIKE_REJECTED"
            and start_date <= parse_ts(r.signal_ts).date() <= end_date
        )
        quarantined_edit_count = sum(
            1 for r in cohort
            if r.execution_status == "QUARANTINED_BACKFILL_EDIT"
            and start_date <= parse_ts(r.signal_ts).date() <= end_date
        )

        # Active trades during [start_date, end_date]
        active_trades: list[TradeLedgerRecord] = []
        for r in cohort:
            if r.execution_status not in ("CLOSED", "OPEN_MTM") or r.entry_fill_ts is None:
                continue
            e_date = parse_ts(r.entry_fill_ts).date()
            x_date = parse_ts(r.final_exit_ts).date() if r.final_exit_ts else date(2099, 12, 31)
            if e_date <= end_date and x_date >= start_date:
                active_trades.append(r)

        # Compute peak concurrent deployed capital across all trading days in window
        all_days: sorted_days = sorted(
            {
                date.fromisoformat(pt.trading_date)
                for r in active_trades
                for pt in r.daily_mtm_curve
                if start_date <= date.fromisoformat(pt.trading_date) <= end_date
            }
        )
        peak_concurrent = 0.0
        for d in all_days:
            day_cap = 0.0
            for r in active_trades:
                e_d = parse_ts(r.entry_fill_ts).date()  # type: ignore[arg-type]
                x_d = parse_ts(r.final_exit_ts).date() if r.final_exit_ts else date(2099, 12, 31)
                if e_d <= d <= x_d:
                    day_cap += r.deployed_capital_inr
            peak_concurrent = max(peak_concurrent, day_cap)

        denom = round(max(cls.BASE_CAPITAL_INR, peak_concurrent), 2)

        # Telescoping P&L per trade: Delta V_i = V_i(end_date) - V_i(start_date - 1)
        deltas: list[float] = []
        for r in active_trades:
            v_start = cls.value_at_date(r, prior_anchor) if joined_at_ts is None else 0.0
            v_end = cls.value_at_date(r, end_date)
            deltas.append(round(v_end - v_start, 2))

        window_net_pnl = round(sum(deltas), 2)
        window_ret_pct = round((window_net_pnl / denom) * 100.0, 4)

        wins = [d for d in deltas if d > 0]
        losses = [d for d in deltas if d < 0]
        win_rate = round((len(wins) / len(deltas)) * 100.0, 2) if deltas else 0.0
        pf = round(sum(wins) / abs(sum(losses)), 3) if losses else (None if not wins else 999.0)
        expectancy = round(
            sum((d / r.effective_slot_denom_inr) * 100.0 for d, r in zip(deltas, active_trades))
            / len(active_trades),
            4,
        ) if active_trades else 0.0

        # Daily MTM Equity Curve & Max Drawdown inside window
        peak_eq = denom
        max_dd_pct = 0.0
        for d in all_days:
            cum_pnl_d = sum(
                cls.value_at_date(r, d) - (cls.value_at_date(r, prior_anchor) if joined_at_ts is None else 0.0)
                for r in active_trades
            )
            eq_d = denom + cum_pnl_d
            peak_eq = max(peak_eq, eq_d)
            dd_pct = ((peak_eq - eq_d) / peak_eq) * 100.0
            max_dd_pct = max(max_dd_pct, dd_pct)

        return WindowReport(
            window_name=window_name,
            start_date=start_date.isoformat(),
            end_date=end_date.isoformat(),
            executable_trades_count=len(active_trades),
            unexecutable_chasing_count=chasing_count,
            missing_expiry_quarantine_count=missing_expiry_count,
            illiquid_strike_rejected_count=illiquid_rejected_count,
            backfill_edited_quarantine_count=quarantined_edit_count,
            rollup_promotion_blocked=has_audit_gap,
            window_warnings=warnings,
            peak_concurrent_capital_inr=round(peak_concurrent, 2),
            effective_capital_denom_inr=denom,
            window_net_pnl_inr=window_net_pnl,
            window_return_pct=window_ret_pct,
            win_rate_pct=win_rate,
            profit_factor=pf,
            max_drawdown_pct=round(max_dd_pct, 4),
            per_trade_expectancy_pct=expectancy,
        )

    @classmethod
    def compute_rolling_100_trades(
        cls, records: list[TradeLedgerRecord], as_of_date: date, has_audit_gap: bool = False
    ) -> WindowReport:
        filled = [
            r for r in records
            if r.verification_tier not in SPOT_CHECK_TIERS
            and r.execution_status in ("CLOSED", "OPEN_MTM")
            and r.entry_fill_ts is not None
        ]
        filled.sort(key=lambda r: parse_ts(r.entry_fill_ts))  # type: ignore[arg-type]
        cohort = filled[-100:]
        if not cohort:
            return WindowReport(
                window_name="100_trades",
                start_date=as_of_date.isoformat(),
                end_date=as_of_date.isoformat(),
                executable_trades_count=0,
                unexecutable_chasing_count=0,
                missing_expiry_quarantine_count=0,
                illiquid_strike_rejected_count=0,
                backfill_edited_quarantine_count=0,
                rollup_promotion_blocked=has_audit_gap,
                window_warnings=["INCOMPLETE_STREAM_GAP_WARNING"] if has_audit_gap else [],
                peak_concurrent_capital_inr=0.0,
                effective_capital_denom_inr=cls.BASE_CAPITAL_INR,
                window_net_pnl_inr=0.0,
                window_return_pct=0.0,
                win_rate_pct=0.0,
                profit_factor=None,
                max_drawdown_pct=0.0,
                per_trade_expectancy_pct=0.0,
            )
        start_d = parse_ts(cohort[0].entry_fill_ts).date()  # type: ignore[arg-type]
        return cls.compute_date_window(
            window_name=f"100_trades(n={len(cohort)})",
            records=cohort,
            start_date=start_d,
            end_date=as_of_date,
            has_audit_gap=has_audit_gap,
        )


@dataclass
class RupeeSimulatorBreakdown:
    """'What Your INR 1,00,000 Actually Became' 3-line rupee attribution waterfall."""

    starting_inr: float
    effective_capital_denom_inr: float
    line1_tipster_claimed_inr: float
    line2_algo_5s_inr: float
    line2_fast_human_30s_inr: float
    line2_realistic_follower_60s_inr: float
    line2_slow_human_180s_inr: float
    line3_took_tip_and_forgot_inr: float
    fake_price_and_60s_lag_slippage_loss_inr: float
    brokerage_and_statutory_tax_burn_inr: float
    unmonitored_hold_and_theta_decay_loss_inr: float
    reconciliation_residual_inr: float


@dataclass
class FakePriceAudit:
    """Channel-level forensic telemetry for Forensic Badge #2 (Fake-Price) & Badge #4 (Brokerage Burn)."""

    evaluated_signals_count: int
    fake_running_price_count: int
    fake_price_mismatch_pct: float
    mean_entry_inflation_inr: float
    total_brokerage_and_tax_burn_inr: float
    brokerage_burn_pct_of_capital: float


class ThreeLineRealityEngine:
    """Computes Line 1 (Tipster Claimed), Line 2 (Realistic Follower), and Line 3 (Took Tip & Forgot)."""

    BASELINE_INR = 100_000.0
    SLOT_INR = 20_000.0

    @classmethod
    def simulate_tipster_claimed_pnl(cls, signal: TradeExecutionInput, bars: list[MarketBar]) -> float:
        """
        Line 1: Enters at tipster's typed claimed_entry_low at t+0s, INR 0 slippage,
        INR 0 brokerage/taxes, and credits highest touched target (or favorable peak if
        any target/exit message hit; only takes SL if trade never touched a target).
        """
        t_sig = parse_ts(signal.telegram_date or signal.server_ingested_at)
        lot_size = signal.lot_size or get_index_lot_size(signal.underlying, t_sig.date())
        claimed_entry = signal.claimed_entry_low if signal.side == "BUY" else signal.claimed_entry_high
        is_lot_bound = signal.segment not in ("NSE_EQ_INTRADAY", "NSE_EQ_DELIVERY")
        if is_lot_bound:
            lots = max(1, floor(cls.SLOT_INR / max(0.05, claimed_entry * lot_size)))
            qty = lots * lot_size
        else:
            qty = max(1, floor(cls.SLOT_INR / max(0.05, claimed_entry)))

        post_bars = [b for b in bars if parse_ts(b.bar_start) >= t_sig]
        if not post_bars:
            return 0.0

        sign = 1.0 if signal.side == "BUY" else -1.0
        touched_targets: list[float] = []
        for tgt in signal.targets:
            if any(
                (b.high >= tgt if signal.side == "BUY" else b.low <= tgt)
                for b in post_bars
            ):
                touched_targets.append(tgt)

        if touched_targets:
            best_target = max(touched_targets) if signal.side == "BUY" else min(touched_targets)
            return round(sign * (best_target - claimed_entry) * qty, 2)

        # If tipster sent an exit/partial/fork reply at a profit, tipster claims that exit
        for ev in signal.lifecycle_events:
            if ev.action in ("EXIT_ALL_CMP", "BOOK_PARTIAL", "SAFE_RISKY_FORK_50_50"):
                ev_bars = [b for b in post_bars if parse_ts(b.bar_start) >= parse_ts(ev.event_ts)]
                if ev_bars:
                    px = ev_bars[0].open
                    if sign * (px - claimed_entry) > 0:
                        return round(sign * (px - claimed_entry) * qty, 2)

        # Otherwise mark at closing bar of the series
        return round(sign * (post_bars[-1].close - claimed_entry) * qty, 2)

    @classmethod
    def evaluate_channel_three_lines(
        cls,
        signal_bar_pairs: list[tuple[TradeExecutionInput, list[MarketBar]]],
        start_date: date,
        end_date: date,
    ) -> tuple[RupeeSimulatorBreakdown, FakePriceAudit, list[TradeLedgerRecord], list[TradeLedgerRecord]]:
        line1_pnls: list[float] = []
        line2_5s_recs: list[TradeLedgerRecord] = []
        line2_30s_recs: list[TradeLedgerRecord] = []
        line2_60s_recs: list[TradeLedgerRecord] = []
        line2_180s_recs: list[TradeLedgerRecord] = []
        line3_forgot_recs: list[TradeLedgerRecord] = []

        for sig, bars in signal_bar_pairs:
            line1_pnls.append(cls.simulate_tipster_claimed_pnl(sig, bars))
            line2_5s_recs.append(
                QuantExecutionEngine.simulate_signal(sig, bars, latency_buffer_seconds=5)
            )
            line2_30s_recs.append(
                QuantExecutionEngine.simulate_signal(sig, bars, latency_buffer_seconds=30)
            )
            line2_60s_recs.append(
                QuantExecutionEngine.simulate_signal(sig, bars, latency_buffer_seconds=60)
            )
            line2_180s_recs.append(
                QuantExecutionEngine.simulate_signal(sig, bars, latency_buffer_seconds=180)
            )
            line3_forgot_recs.append(
                QuantExecutionEngine.simulate_signal(
                    sig,
                    bars,
                    latency_buffer_seconds=60,
                    execution_mode="TOOK_TIP_AND_FORGOT",
                )
            )

        w_60 = WindowSlicer.compute_date_window("line2_60s", line2_60s_recs, start_date, end_date)
        denom = w_60.effective_capital_denom_inr
        scale = cls.BASELINE_INR / denom

        sum_l1 = sum(line1_pnls)
        sum_l2_5s_net = sum(r.net_pnl_inr for r in line2_5s_recs)
        sum_l2_30s_net = sum(r.net_pnl_inr for r in line2_30s_recs)
        sum_l2_60s_gross = sum(r.gross_pnl_inr for r in line2_60s_recs)
        sum_l2_60s_tax = sum(r.cost_breakdown.total_cost_inr for r in line2_60s_recs)
        sum_l2_60s_net = sum(r.net_pnl_inr for r in line2_60s_recs)
        sum_l2_180s_net = sum(r.net_pnl_inr for r in line2_180s_recs)
        sum_l3_net = sum(r.net_pnl_inr for r in line3_forgot_recs)

        l1_end = round(cls.BASELINE_INR + scale * sum_l1, 2)
        l2_5s_end = round(cls.BASELINE_INR + scale * sum_l2_5s_net, 2)
        l2_30s_end = round(cls.BASELINE_INR + scale * sum_l2_30s_net, 2)
        l2_60s_end = round(cls.BASELINE_INR + scale * sum_l2_60s_net, 2)
        l2_180s_end = round(cls.BASELINE_INR + scale * sum_l2_180s_net, 2)
        l3_end = round(cls.BASELINE_INR + scale * sum_l3_net, 2)

        lag_slip_loss = round(scale * (sum_l1 - sum_l2_60s_gross), 2)
        tax_burn = round(scale * sum_l2_60s_tax, 2)
        forgot_loss = round(l2_60s_end - l3_end, 2)
        # Exact arithmetic closure check: l1_end - lag_slip_loss - tax_burn - forgot_loss == l3_end
        residual = round((l1_end - lag_slip_loss - tax_burn - forgot_loss) - l3_end, 2)

        sim = RupeeSimulatorBreakdown(
            starting_inr=cls.BASELINE_INR,
            effective_capital_denom_inr=denom,
            line1_tipster_claimed_inr=l1_end,
            line2_algo_5s_inr=l2_5s_end,
            line2_fast_human_30s_inr=l2_30s_end,
            line2_realistic_follower_60s_inr=l2_60s_end,
            line2_slow_human_180s_inr=l2_180s_end,
            line3_took_tip_and_forgot_inr=l3_end,
            fake_price_and_60s_lag_slippage_loss_inr=lag_slip_loss,
            brokerage_and_statutory_tax_burn_inr=tax_burn,
            unmonitored_hold_and_theta_decay_loss_inr=forgot_loss,
            reconciliation_residual_inr=residual,
        )

        n_eval = len(line2_60s_recs)
        fake_hits = [r for r in line2_60s_recs if "FAKE_RUNNING_PRICE" in r.risk_flags]
        mean_inf = (
            round(sum(r.entry_price_inflation_inr_per_unit for r in fake_hits) / len(fake_hits), 2)
            if fake_hits
            else 0.0
        )
        audit = FakePriceAudit(
            evaluated_signals_count=n_eval,
            fake_running_price_count=len(fake_hits),
            fake_price_mismatch_pct=round((len(fake_hits) / max(1, n_eval)) * 100.0, 2),
            mean_entry_inflation_inr=mean_inf,
            total_brokerage_and_tax_burn_inr=round(sum_l2_60s_tax, 2),
            brokerage_burn_pct_of_capital=round((sum_l2_60s_tax / denom) * 100.0, 4),
        )

        return sim, audit, line2_60s_recs, line3_forgot_recs


# ==============================================================================
# Deterministic Adversarial Verification Scenarios
# ==============================================================================

def run_verification_suite() -> dict:
    results: dict = {}

    # --------------------------------------------------------------------------
    # Scenario 1: Scalper 5-point NIFTY option "win" wiped out by costs + slippage
    # --------------------------------------------------------------------------
    # 1A: Zero latency drift (bar opens right at 300.00), TGT 305.00 (+5 pts claimed)
    # 1B: Realistic 1.50-pt drift during 5s Telegram delivery lag (bar opens at 201.50 on "CMP 200 -> TGT 205")
    sig_1a = TradeExecutionInput(
        signal_id="SCEN_1A_SCALP_ZERO_DRIFT",
        channel_id="chan_scalper",
        telegram_msg_id=101,
        server_ingested_at="2026-04-06T09:20:00",
        segment="NFO_OPTIDX",
        underlying="NIFTY",
        instrument_key="NSE_FO|NIFTY|2026-04-07|24500|CE",
        side="BUY",
        order_trigger_type="CMP",
        claimed_entry_low=300.0,
        claimed_entry_high=300.0,
        stop_loss=280.0,
        targets=[305.0],
        holding_horizon="INTRADAY",
        contract_expiry="2026-04-07",
        option_strike=24500.0,
        option_right="CE",
    )
    bars_1a = [
        MarketBar("2026-04-06T09:21:00", open=300.0, high=302.0, low=298.0, close=301.0),
        MarketBar("2026-04-06T09:22:00", open=301.5, high=305.5, low=301.0, close=304.0),
        MarketBar("2026-04-06T15:29:00", open=295.0, high=296.0, low=294.0, close=295.0),
    ]
    rec_1a = QuantExecutionEngine.simulate_signal(sig_1a, bars_1a)
    claimed_gross_1a = 5.0 * rec_1a.quantity  # +325.00 INR
    assert rec_1a.quantity == 65, f"Expected 2026 NIFTY lot 65, got {rec_1a.quantity}"
    assert rec_1a.net_pnl_inr < claimed_gross_1a * 0.40  # >60% of claimed profit eaten by friction!

    sig_1b_apr26 = TradeExecutionInput(
        signal_id="SCEN_1B_SCALP_5S_DRIFT_FY26_27",
        channel_id="chan_scalper",
        telegram_msg_id=102,
        server_ingested_at="2026-04-06T09:25:00",
        segment="NFO_OPTIDX",
        underlying="NIFTY",
        instrument_key="NSE_FO|NIFTY|2026-04-07|24400|CE",
        side="BUY",
        order_trigger_type="CMP",
        claimed_entry_low=300.0,
        claimed_entry_high=300.0,
        stop_loss=280.0,
        targets=[305.0],
        holding_horizon="INTRADAY",
        contract_expiry="2026-04-07",
        option_strike=24400.0,
        option_right="CE",
    )
    bars_1b_apr26 = [
        MarketBar("2026-04-06T09:26:00", open=302.0, high=303.0, low=301.0, close=302.5),
        MarketBar("2026-04-06T09:27:00", open=303.0, high=305.4, low=302.5, close=304.5),
        MarketBar("2026-04-06T15:29:00", open=290.0, high=291.0, low=289.0, close=290.0),
    ]
    rec_1b = QuantExecutionEngine.simulate_signal(sig_1b_apr26, bars_1b_apr26)
    # Also verify under Oct 2024 - Mar 2026 (0.10% STT) regime on March 16, 2026:
    sig_1b_mar26 = TradeExecutionInput(
        signal_id="SCEN_1B_SCALP_5S_DRIFT_FY25_26",
        channel_id="chan_scalper",
        telegram_msg_id=103,
        server_ingested_at="2026-03-16T09:25:00",
        segment="NFO_OPTIDX",
        underlying="NIFTY",
        instrument_key="NSE_FO|NIFTY|2026-03-17|24400|CE",
        side="BUY",
        order_trigger_type="CMP",
        claimed_entry_low=300.0,
        claimed_entry_high=300.0,
        stop_loss=280.0,
        targets=[305.0],
        holding_horizon="INTRADAY",
        contract_expiry="2026-03-17",
        option_strike=24400.0,
        option_right="CE",
    )
    bars_1b_mar26 = [
        MarketBar("2026-03-16T09:26:00", open=302.0, high=303.0, low=301.0, close=302.5),
        MarketBar("2026-03-16T09:27:00", open=303.0, high=305.4, low=302.5, close=304.5),
        MarketBar("2026-03-16T15:29:00", open=290.0, high=291.0, low=289.0, close=290.0),
    ]
    rec_1b_mar = QuantExecutionEngine.simulate_signal(sig_1b_mar26, bars_1b_mar26)
    # Also verify SENSEX 5-point scalp (lot=20, realistic ATM Sensex 80000 CE @ 750->755) with ZERO latency drift!
    sig_1c_sensex = TradeExecutionInput(
        signal_id="SCEN_1C_SENSEX_ZERO_DRIFT_LOSS",
        channel_id="chan_scalper",
        telegram_msg_id=104,
        server_ingested_at="2026-04-09T09:20:00",
        segment="BFO_OPTIDX",
        underlying="SENSEX",
        instrument_key="BSE_FO|SENSEX|2026-04-09|80000|CE",
        side="BUY",
        order_trigger_type="CMP",
        claimed_entry_low=750.0,
        claimed_entry_high=750.0,
        stop_loss=700.0,
        targets=[755.0],
        holding_horizon="INTRADAY",
        contract_expiry="2026-04-09",
        option_strike=80000.0,
        option_right="CE",
    )
    bars_1c_sensex = [
        MarketBar("2026-04-09T09:21:00", open=750.0, high=755.5, low=748.0, close=754.0),
        MarketBar("2026-04-09T15:29:00", open=710.0, high=712.0, low=708.0, close=710.0),
    ]
    rec_1c = QuantExecutionEngine.simulate_signal(sig_1c_sensex, bars_1c_sensex)
    assert rec_1b.net_pnl_inr < 0, f"Expected net loss under FY26-27 STT, got {rec_1b.net_pnl_inr}"
    assert rec_1b_mar.net_pnl_inr < 0, f"Expected net loss under FY25-26 STT, got {rec_1b_mar.net_pnl_inr}"
    assert rec_1c.net_pnl_inr < 0, f"Expected net loss on SENSEX 5pt scalp, got {rec_1c.net_pnl_inr}"

    results["scenario_1_scalper_trap"] = {
        "nifty_zero_drift_300_to_305": {
            "claimed_gross_inr": claimed_gross_1a,
            "verified_gross_inr": rec_1a.gross_pnl_inr,
            "statutory_cost_inr": rec_1a.cost_breakdown.total_cost_inr,
            "verified_net_inr": rec_1a.net_pnl_inr,
            "slot_return_pct": rec_1a.slot_return_pct,
        },
        "nifty_2pt_5sec_drift_300_to_305_fy26_27_015stt": {
            "verified_entry_fill": rec_1b.verified_entry_fill,
            "verified_exit_fill": rec_1b.tranche_exits[0].slipped_exit_price,
            "verified_gross_inr": rec_1b.gross_pnl_inr,
            "statutory_cost_inr": rec_1b.cost_breakdown.total_cost_inr,
            "verified_net_inr": rec_1b.net_pnl_inr,
        },
        "nifty_2pt_5sec_drift_300_to_305_fy25_26_010stt": {
            "statutory_cost_inr": rec_1b_mar.cost_breakdown.total_cost_inr,
            "verified_net_inr": rec_1b_mar.net_pnl_inr,
        },
        "sensex_zero_drift_750_to_755_fy26_27": {
            "lots": rec_1c.lots,
            "quantity": rec_1c.quantity,
            "verified_gross_inr": rec_1c.gross_pnl_inr,
            "statutory_cost_inr": rec_1c.cost_breakdown.total_cost_inr,
            "verified_net_inr": rec_1c.net_pnl_inr,
        },
    }

    # --------------------------------------------------------------------------
    # Scenario 2: Multi-target scam (T1 +15 pts hit, then reverses to -40 pt SL)
    # Also includes a hindsight "Trail SL to cost" posted AFTER the SL bar!
    # --------------------------------------------------------------------------
    sig_2 = TradeExecutionInput(
        signal_id="SCEN_2_MULTITARGET_REVERSAL",
        channel_id="chan_vip",
        telegram_msg_id=201,
        server_ingested_at="2026-04-06T09:30:00",
        segment="NFO_OPTIDX",
        underlying="NIFTY",
        instrument_key="NSE_FO|NIFTY|2026-04-07|24700|CE",
        side="BUY",
        order_trigger_type="CMP",
        claimed_entry_low=100.0,
        claimed_entry_high=100.0,
        stop_loss=60.0,
        targets=[115.0, 130.0, 150.0],
        holding_horizon="INTRADAY",
        contract_expiry="2026-04-07",
        option_strike=24700.0,
        option_right="CE",
        # Hindsight message posted at 09:35:10 AFTER SL already triggered in 09:34 bar!
        lifecycle_events=[
            SignalMutationEvent(event_ts="2026-04-06T09:35:10", action="TRAIL_SL_TO_COST")
        ],
    )
    bars_2 = [
        MarketBar("2026-04-06T09:31:00", open=100.0, high=104.0, low=98.0, close=103.0),
        MarketBar("2026-04-06T09:32:00", open=103.5, high=116.0, low=102.0, close=112.0),  # T1=115 hit
        MarketBar("2026-04-06T09:33:00", open=111.0, high=112.0, low=82.0, close=84.0),
        MarketBar("2026-04-06T09:34:00", open=83.0, high=85.0, low=58.0, close=59.0),     # SL=60 hit on T2+T3!
        MarketBar("2026-04-06T15:29:00", open=45.0, high=46.0, low=44.0, close=45.0),
    ]
    rec_2 = QuantExecutionEngine.simulate_signal(sig_2, bars_2)
    assert rec_2.lots == 3 and rec_2.quantity == 195  # 3 lots * 65 = 195 units (1 lot per tranche!)
    assert rec_2.tipster_claimed_pts == 15.0
    assert rec_2.net_pnl_inr < -4400.0
    assert "PARTIAL_T1_REVERSAL_LOSS" in rec_2.risk_flags

    results["scenario_2_multitarget_reversal"] = {
        "lots": rec_2.lots,
        "quantity": rec_2.quantity,
        "tipster_claimed_pts": rec_2.tipster_claimed_pts,
        "tranche_1_exit": {
            "reason": rec_2.tranche_exits[0].exit_reason,
            "qty": rec_2.tranche_exits[0].quantity,
            "fill": rec_2.tranche_exits[0].slipped_exit_price,
            "gross_inr": rec_2.tranche_exits[0].gross_pnl_inr,
        },
        "tranche_2_3_exit": {
            "reason": rec_2.tranche_exits[1].exit_reason,
            "qty": rec_2.tranche_exits[1].quantity,
            "fill": rec_2.tranche_exits[1].slipped_exit_price,
            "gross_inr": rec_2.tranche_exits[1].gross_pnl_inr,
        },
        "total_statutory_cost_inr": rec_2.cost_breakdown.total_cost_inr,
        "verified_net_pnl_inr": rec_2.net_pnl_inr,
        "slot_return_pct": rec_2.slot_return_pct,
        "risk_flags": rec_2.risk_flags,
    }

    # --------------------------------------------------------------------------
    # Scenario 3: Intrabar [Low, High] hitting BOTH T1 and SL in same 1-minute bar
    # --------------------------------------------------------------------------
    sig_3 = TradeExecutionInput(
        signal_id="SCEN_3_INTRABAR_TIEBREAKER",
        channel_id="chan_vip",
        telegram_msg_id=301,
        server_ingested_at="2026-04-06T10:00:00",
        segment="NFO_OPTIDX",
        underlying="NIFTY",
        instrument_key="NSE_FO|NIFTY|2026-04-07|24500|PE",
        side="BUY",
        order_trigger_type="CMP",
        claimed_entry_low=100.0,
        claimed_entry_high=100.0,
        stop_loss=80.0,
        targets=[120.0, 140.0],
        holding_horizon="INTRADAY",
        contract_expiry="2026-04-07",
        option_strike=24500.0,
        option_right="PE",
    )
    bars_3 = [
        MarketBar("2026-04-06T10:01:00", open=100.0, high=102.0, low=99.0, close=101.0),
        # Spike candle: [Low=78, High=123] crosses BOTH SL=80 and T1=120 without 1s data
        MarketBar("2026-04-06T10:02:00", open=101.0, high=123.0, low=78.0, close=95.0),
        MarketBar("2026-04-06T15:29:00", open=90.0, high=91.0, low=89.0, close=90.0),
    ]
    rec_3 = QuantExecutionEngine.simulate_signal(sig_3, bars_3)
    assert rec_3.tranche_exits[0].exit_reason == "SL_HIT"
    assert len(rec_3.tranche_exits) == 1
    assert rec_3.net_pnl_inr < -4000.0
    assert "INTRABAR_SL_TIEBREAKER" in rec_3.risk_flags

    results["scenario_3_intrabar_sl_first"] = {
        "exit_reason": rec_3.tranche_exits[0].exit_reason,
        "verified_entry_fill": rec_3.verified_entry_fill,
        "slipped_exit_fill": rec_3.tranche_exits[0].slipped_exit_price,
        "verified_net_pnl_inr": rec_3.net_pnl_inr,
        "slot_return_pct": rec_3.slot_return_pct,
        "risk_flags": rec_3.risk_flags,
    }

    # --------------------------------------------------------------------------
    # Scenario 4: Silent baghold positional option with no SL & no exit message
    # Bleeds across 4 daily MTM marks and force-settles at INR 0.05 on Tuesday expiry
    # --------------------------------------------------------------------------
    sig_4 = TradeExecutionInput(
        signal_id="SCEN_4_SILENT_BAGHOLD_EXPIRY",
        channel_id="chan_bagholder",
        telegram_msg_id=401,
        server_ingested_at="2026-04-02T10:00:00",  # Thursday positional buy for Tue Apr 7 expiry
        segment="NFO_OPTIDX",
        underlying="NIFTY",
        instrument_key="NSE_FO|NIFTY|2026-04-07|25000|CE",
        side="BUY",
        order_trigger_type="CMP",
        claimed_entry_low=100.0,
        claimed_entry_high=100.0,
        stop_loss=None,
        targets=[180.0],
        holding_horizon="POSITIONAL",
        contract_expiry="2026-04-07",
        option_strike=25000.0,
        option_right="CE",
    )
    bars_4 = [
        MarketBar("2026-04-02T10:01:00", open=100.0, high=103.0, low=92.0, close=94.0),
        MarketBar("2026-04-02T15:29:00", open=76.0, high=77.0, low=74.0, close=75.0),
        MarketBar("2026-04-03T15:29:00", open=46.0, high=47.0, low=43.0, close=45.0),
        MarketBar("2026-04-06T15:29:00", open=19.0, high=20.0, low=17.0, close=18.0),
        MarketBar(
            "2026-04-07T15:29:00",
            open=0.15,
            high=0.20,
            low=0.05,
            close=0.05,
            underlying_spot_close=24620.0,  # OTM on expiry (24620 < 25000) -> settles at 0.05
        ),
    ]
    rec_4 = QuantExecutionEngine.simulate_signal(sig_4, bars_4)
    assert rec_4.tranche_exits[0].exit_reason == "EXPIRY_1529_FORCED_SETTLEMENT"
    assert rec_4.tranche_exits[0].slipped_exit_price == 0.05
    assert "MISSING_STOP_LOSS" in rec_4.risk_flags
    assert "EXPIRY_FORCED_SETTLEMENT" in rec_4.risk_flags
    assert len(rec_4.daily_mtm_curve) == 4
    # Verify monotonic bleed across daily MTM equity curve
    mtm_vals = [d.cumulative_net_equity_contribution_inr for d in rec_4.daily_mtm_curve]
    assert mtm_vals[0] > mtm_vals[1] > mtm_vals[2] > mtm_vals[3]
    assert rec_4.net_pnl_inr < -19_500.0

    results["scenario_4_silent_baghold"] = {
        "verified_entry_fill": rec_4.verified_entry_fill,
        "expiry_settlement_price": rec_4.tranche_exits[0].slipped_exit_price,
        "daily_mtm_net_inr": [
            {"date": d.trading_date, "mark": d.mark_price, "cum_net_inr": d.cumulative_net_equity_contribution_inr}
            for d in rec_4.daily_mtm_curve
        ],
        "final_verified_net_pnl_inr": rec_4.net_pnl_inr,
        "slot_return_pct": rec_4.slot_return_pct,
        "risk_flags": rec_4.risk_flags,
    }

    # --------------------------------------------------------------------------
    # Scenario 5: Runaway chasing calls ("Buy above 100" when market is at 128,
    # and "Buy 100-110" when market is at 116 > 110 * 1.02) -> UNEXECUTABLE_CHASING
    # --------------------------------------------------------------------------
    sig_5a = TradeExecutionInput(
        signal_id="SCEN_5A_RUNAWAY_ABOVE",
        channel_id="chan_hype",
        telegram_msg_id=501,
        server_ingested_at="2026-04-06T11:00:00",
        segment="NFO_OPTIDX",
        underlying="NIFTY",
        instrument_key="NSE_FO|NIFTY|2026-04-07|24400|CE",
        side="BUY",
        order_trigger_type="ABOVE",
        claimed_entry_low=100.0,
        claimed_entry_high=100.0,
        stop_loss=80.0,
        targets=[120.0, 145.0],
        holding_horizon="INTRADAY",
        contract_expiry="2026-04-07",
    )
    bars_5a = [
        MarketBar("2026-04-06T11:01:00", open=128.0, high=135.0, low=125.0, close=132.0),
    ]
    rec_5a = QuantExecutionEngine.simulate_signal(sig_5a, bars_5a)
    assert rec_5a.execution_status == "UNEXECUTABLE_CHASING"
    assert rec_5a.net_pnl_inr == 0.0 and rec_5a.verified_entry_fill is None

    sig_5b = TradeExecutionInput(
        signal_id="SCEN_5B_RUNAWAY_RANGE",
        channel_id="chan_hype",
        telegram_msg_id=502,
        server_ingested_at="2026-04-06T11:05:00",
        segment="NFO_OPTIDX",
        underlying="NIFTY",
        instrument_key="NSE_FO|NIFTY|2026-04-07|24400|CE",
        side="BUY",
        order_trigger_type="RANGE",
        claimed_entry_low=100.0,
        claimed_entry_high=110.0,
        stop_loss=85.0,
        targets=[135.0],
        holding_horizon="INTRADAY",
        contract_expiry="2026-04-07",
    )
    bars_5b = [
        MarketBar("2026-04-06T11:06:00", open=116.0, high=138.0, low=115.0, close=136.0),
    ]
    rec_5b = QuantExecutionEngine.simulate_signal(sig_5b, bars_5b)
    assert rec_5b.execution_status == "UNEXECUTABLE_CHASING"
    assert rec_5b.net_pnl_inr == 0.0

    results["scenario_5_runaway_chasing"] = {
        "above_100_at_128": {
            "status": rec_5a.execution_status,
            "credited_pnl_inr": rec_5a.net_pnl_inr,
            "flags": rec_5a.risk_flags,
        },
        "range_100_110_at_116": {
            "status": rec_5b.execution_status,
            "credited_pnl_inr": rec_5b.net_pnl_inr,
            "flags": rec_5b.risk_flags,
        },
    }

    # --------------------------------------------------------------------------
    # Scenario 6: since_joined isolation + Quarter Q1/Q2 telescoping MTM audit
    # --------------------------------------------------------------------------
    # Pre-join big winner entered March 26 (Q1), closed March 27 (+INR 11,400+ net)
    sig_prejoin = TradeExecutionInput(
        signal_id="SCEN_6_PREJOIN_WINNER",
        channel_id="chan_window_test",
        telegram_msg_id=601,
        server_ingested_at="2026-03-26T09:20:00",
        segment="NFO_OPTIDX",
        underlying="NIFTY",
        instrument_key="NSE_FO|NIFTY|2026-03-31|24200|CE",
        side="BUY",
        order_trigger_type="CMP",
        claimed_entry_low=100.0,
        claimed_entry_high=100.0,
        stop_loss=75.0,
        targets=[165.0],
        holding_horizon="POSITIONAL",
        contract_expiry="2026-03-31",
        option_strike=24200.0,
        option_right="CE",
    )
    bars_prejoin = [
        MarketBar("2026-03-26T09:21:00", open=100.0, high=130.0, low=98.0, close=128.0),
        MarketBar("2026-03-26T15:29:00", open=127.0, high=129.0, low=125.0, close=128.0),
        MarketBar("2026-03-27T10:15:00", open=150.0, high=167.0, low=149.0, close=166.0),
        MarketBar("2026-03-27T15:29:00", open=160.0, high=162.0, low=158.0, close=160.0),
    ]
    rec_prejoin = QuantExecutionEngine.simulate_signal(sig_prejoin, bars_prejoin)
    assert rec_prejoin.net_pnl_inr > 12_000.0

    # Carry-over trade crossing Q1 -> Q2 boundary:
    # Entered March 30 (Q1) @ 100, marks at 80 on March 31 (Q1 end), stops out @ 60 on April 2 (Q2)!
    # Plus user joins at 2026-04-01T09:00:00 -> this March 30 trade is ALSO pre-join for the user!
    sig_q_bridge = TradeExecutionInput(
        signal_id="SCEN_6_Q1_Q2_CARRYOVER",
        channel_id="chan_window_test",
        telegram_msg_id=602,
        server_ingested_at="2026-03-30T10:00:00",
        segment="NFO_OPTIDX",
        underlying="NIFTY",
        instrument_key="NSE_FO|NIFTY|2026-04-07|24600|CE",
        side="BUY",
        order_trigger_type="CMP",
        claimed_entry_low=100.0,
        claimed_entry_high=100.0,
        stop_loss=60.0,
        targets=[150.0],
        holding_horizon="POSITIONAL",
        contract_expiry="2026-04-07",
        option_strike=24600.0,
        option_right="CE",
    )
    bars_q_bridge = [
        MarketBar("2026-03-30T10:01:00", open=100.0, high=102.0, low=89.0, close=90.0),
        MarketBar("2026-03-30T15:29:00", open=89.0, high=91.0, low=88.0, close=90.0),
        MarketBar("2026-03-31T15:29:00", open=81.0, high=82.0, low=79.0, close=80.0),  # End of Q1 MTM!
        MarketBar("2026-04-02T10:15:00", open=72.0, high=73.0, low=58.0, close=59.0),  # SL=60 hit in Q2!
        MarketBar("2026-04-02T15:29:00", open=55.0, high=56.0, low=54.0, close=55.0),
    ]
    rec_q_bridge = QuantExecutionEngine.simulate_signal(sig_q_bridge, bars_q_bridge)

    # Post-join trade 1 (entered April 3 after user joined April 1): closed loser
    sig_post_1 = TradeExecutionInput(
        signal_id="SCEN_6_POSTJOIN_CLOSED_LOSS",
        channel_id="chan_window_test",
        telegram_msg_id=603,
        server_ingested_at="2026-04-03T09:30:00",
        segment="NFO_OPTIDX",
        underlying="NIFTY",
        instrument_key="NSE_FO|NIFTY|2026-04-07|24500|CE",
        side="BUY",
        order_trigger_type="CMP",
        claimed_entry_low=100.0,
        claimed_entry_high=100.0,
        stop_loss=80.0,
        targets=[140.0],
        holding_horizon="INTRADAY",
        contract_expiry="2026-04-07",
    )
    bars_post_1 = [
        MarketBar("2026-04-03T09:31:00", open=100.0, high=101.0, low=79.0, close=79.5),
        MarketBar("2026-04-03T15:29:00", open=70.0, high=71.0, low=69.0, close=70.0),
    ]
    rec_post_1 = QuantExecutionEngine.simulate_signal(sig_post_1, bars_post_1)

    # Post-join trade 2 (entered April 6, still OPEN_MTM at EOD April 6 @ 88.0)
    sig_post_2_open = TradeExecutionInput(
        signal_id="SCEN_6_POSTJOIN_OPEN_MTM",
        channel_id="chan_window_test",
        telegram_msg_id=604,
        server_ingested_at="2026-04-06T14:00:00",
        segment="NFO_OPTIDX",
        underlying="NIFTY",
        instrument_key="NSE_FO|NIFTY|2026-04-14|24500|PE",
        side="BUY",
        order_trigger_type="CMP",
        claimed_entry_low=100.0,
        claimed_entry_high=100.0,
        stop_loss=70.0,
        targets=[150.0],
        holding_horizon="POSITIONAL",
        contract_expiry="2026-04-14",
    )
    bars_post_2_open = [
        MarketBar("2026-04-06T14:01:00", open=100.0, high=102.0, low=94.0, close=95.0),
        MarketBar("2026-04-06T15:29:00", open=89.0, high=90.0, low=87.0, close=88.0),
    ]
    rec_post_2_open = QuantExecutionEngine.simulate_signal(sig_post_2_open, bars_post_2_open)
    assert rec_post_2_open.execution_status == "OPEN_MTM"

    channel_ledger = [rec_prejoin, rec_q_bridge, rec_post_1, rec_post_2_open, rec_5a]

    rep_30d = WindowSlicer.compute_date_window(
        "30d", channel_ledger, date(2026, 3, 8), date(2026, 4, 6)
    )
    rep_7d = WindowSlicer.compute_date_window(
        "7d", channel_ledger, date(2026, 3, 31), date(2026, 4, 6)
    )
    rep_90d = WindowSlicer.compute_date_window(
        "90d", channel_ledger, date(2026, 1, 7), date(2026, 4, 6)
    )
    rep_q1 = WindowSlicer.compute_date_window(
        "Q1_2026", channel_ledger, date(2026, 1, 1), date(2026, 3, 31)
    )
    rep_q2 = WindowSlicer.compute_date_window(
        "Q2_2026_MTD", channel_ledger, date(2026, 4, 1), date(2026, 4, 6)
    )
    rep_100 = WindowSlicer.compute_rolling_100_trades(channel_ledger, date(2026, 4, 6))
    rep_since_joined = WindowSlicer.compute_date_window(
        "since_joined",
        channel_ledger,
        date(2026, 4, 1),
        date(2026, 4, 6),
        joined_at_ts="2026-04-01T09:00:00",
    )

    # Assert pre-join winner inflates 30d/90d/Q1, while since_joined is strictly negative!
    assert rep_90d.window_net_pnl_inr == rep_30d.window_net_pnl_inr
    assert rep_q1.window_net_pnl_inr > 8_000.0
    assert rep_since_joined.executable_trades_count == 2  # Strictly rec_post_1 + rec_post_2_open!
    assert rep_since_joined.window_net_pnl_inr == round(
        rec_post_1.net_pnl_inr + rec_post_2_open.net_pnl_inr, 2
    )
    assert rep_since_joined.window_net_pnl_inr < -6_000.0

    # Assert exact Quarter Carry-Over Telescoping Invariant: Q1 + Q2 == Full 90d P&L!
    assert round(rep_q1.window_net_pnl_inr + rep_q2.window_net_pnl_inr, 2) == rep_90d.window_net_pnl_inr

    results["scenario_6_windows_and_since_joined"] = {
        "30d_report": asdict(rep_30d),
        "7d_report": asdict(rep_7d),
        "Q1_2026_report": asdict(rep_q1),
        "Q2_2026_MTD_report": asdict(rep_q2),
        "q1_plus_q2_reconciliation_diff_inr": round(
            (rep_q1.window_net_pnl_inr + rep_q2.window_net_pnl_inr) - rep_90d.window_net_pnl_inr, 2
        ),
        "100_trades_report": asdict(rep_100),
        "since_joined_report": asdict(rep_since_joined),
    }

    # --------------------------------------------------------------------------
    # Scenario 7: Concurrency spam denominator expansion + ITM expiry exercise STT
    # --------------------------------------------------------------------------
    spam_records: list[TradeLedgerRecord] = []
    for k in range(8):
        s_spam = TradeExecutionInput(
            signal_id=f"SCEN_7_SPAM_{k}",
            channel_id="chan_spammer",
            telegram_msg_id=700 + k,
            server_ingested_at="2026-04-06T09:20:00",
            segment="NFO_OPTIDX",
            underlying="NIFTY",
            instrument_key=f"NSE_FO|NIFTY|2026-04-07|{24300 + k * 50}|CE",
            side="BUY",
            order_trigger_type="CMP",
            claimed_entry_low=100.0,
            claimed_entry_high=100.0,
            stop_loss=80.0,
            targets=[110.0],
            holding_horizon="INTRADAY",
            contract_expiry="2026-04-07",
        )
        b_spam = [
            MarketBar("2026-04-06T09:21:00", open=100.0, high=111.0, low=99.0, close=109.0),
            MarketBar("2026-04-06T15:29:00", open=105.0, high=106.0, low=104.0, close=105.0),
        ]
        spam_records.append(QuantExecutionEngine.simulate_signal(s_spam, b_spam))

    rep_spam = WindowSlicer.compute_date_window(
        "7d_spam", spam_records, date(2026, 4, 1), date(2026, 4, 6)
    )
    assert rep_spam.peak_concurrent_capital_inr > 150_000.0
    assert rep_spam.effective_capital_denom_inr == rep_spam.peak_concurrent_capital_inr

    # ITM Index Option held to expiry: NIFTY 24500 CE bought @ 100, NIFTY spot settles at 24620 (intrinsic=120)
    sig_itm_exp = TradeExecutionInput(
        signal_id="SCEN_7_ITM_EXPIRY_EXERCISE",
        channel_id="chan_itm",
        telegram_msg_id=799,
        server_ingested_at="2026-04-07T10:00:00",
        segment="NFO_OPTIDX",
        underlying="NIFTY",
        instrument_key="NSE_FO|NIFTY|2026-04-07|24500|CE",
        side="BUY",
        order_trigger_type="CMP",
        claimed_entry_low=100.0,
        claimed_entry_high=100.0,
        stop_loss=None,
        targets=[200.0],
        holding_horizon="POSITIONAL",
        contract_expiry="2026-04-07",
        option_strike=24500.0,
        option_right="CE",
    )
    bars_itm_exp = [
        MarketBar("2026-04-07T10:01:00", open=100.0, high=115.0, low=98.0, close=110.0),
        MarketBar(
            "2026-04-07T15:29:00",
            open=119.0,
            high=121.0,
            low=118.0,
            close=120.0,
            underlying_spot_close=24620.0,
        ),
    ]
    rec_itm = QuantExecutionEngine.simulate_signal(sig_itm_exp, bars_itm_exp)
    expected_exercise_stt = round(0.0015 * 120.0 * 195, 2)  # 0.15% * 23,400 = INR 35.10
    assert rec_itm.tranche_exits[0].exit_cost.stt_inr == expected_exercise_stt

    results["scenario_7_concurrency_and_itm_exercise"] = {
        "eight_simultaneous_calls_peak_cap_inr": rep_spam.peak_concurrent_capital_inr,
        "adjusted_denominator_inr": rep_spam.effective_capital_denom_inr,
        "unadjusted_1L_return_illusion_pct": round(rep_spam.window_net_pnl_inr / 100_000.0 * 100.0, 2),
        "verified_capital_adjusted_return_pct": rep_spam.window_return_pct,
        "itm_expiry_intrinsic_stt_inr": rec_itm.tranche_exits[0].exit_cost.stt_inr,
        "itm_expiry_net_pnl_inr": rec_itm.net_pnl_inr,
    }

    # --------------------------------------------------------------------------
    # Scenario 8: "Safe vs Risky Traders" 50/50 Fork + Backfill Edit Quarantine
    #             + Pre-Signal Illiquid Front-Running Slippage Penalty
    # --------------------------------------------------------------------------
    # 8A: 2-lot NIFTY (130 qty) @ 120, fork reply at 125 ("Safe book, risky hold SL 90 TGT 170"),
    #     followed by crash to fork_hold_sl=90!
    sig_8_fork = TradeExecutionInput(
        signal_id="801_v1",
        channel_id="tg_1987654321",
        telegram_msg_id=801,
        server_ingested_at="2026-04-06T10:10:00",
        segment="NFO_OPTIDX",
        underlying="NIFTY",
        instrument_key="NSE_FO|NIFTY|2026-04-07|24500|CE",
        side="BUY",
        order_trigger_type="CMP",
        claimed_entry_low=120.0,
        claimed_entry_high=120.0,
        stop_loss=95.0,
        targets=[160.0],
        holding_horizon="INTRADAY",
        contract_expiry="2026-04-07",
        option_strike=24500.0,
        option_right="CE",
        source_event_ids=["801_MESSAGE_CREATED_0", "805_MESSAGE_CREATED_0"],
        verification_tier="LIVE_STREAM_VERIFIED",
        lifecycle_events=[
            SignalMutationEvent(
                event_ts="2026-04-06T10:14:00",
                action="SAFE_RISKY_FORK_50_50",
                fork_hold_sl=90.0,
                fork_hold_target=170.0,
            )
        ],
    )
    bars_8_fork = [
        MarketBar("2026-04-06T10:11:00", open=120.0, high=123.0, low=119.0, close=122.0),
        MarketBar("2026-04-06T10:15:00", open=125.0, high=126.0, low=121.0, close=122.0),  # Fork 50% exits @ 125
        MarketBar("2026-04-06T10:18:00", open=108.0, high=109.0, low=88.0, close=89.0),    # Hold 50% hits SL 90!
        MarketBar("2026-04-06T15:29:00", open=80.0, high=81.0, low=79.0, close=80.0),
    ]
    rec_8_fork = QuantExecutionEngine.simulate_signal(sig_8_fork, bars_8_fork)
    assert rec_8_fork.lots == 2 and rec_8_fork.quantity == 130
    assert rec_8_fork.tranche_exits[0].exit_reason == "SAFE_FORK_50PCT_EXIT"
    assert rec_8_fork.tranche_exits[0].quantity == 65
    assert rec_8_fork.tranche_exits[1].exit_reason == "SL_HIT"
    assert rec_8_fork.tranche_exits[1].quantity == 65
    assert "SAFE_RISKY_FORK_PENALTY" in rec_8_fork.risk_flags
    assert rec_8_fork.embargo_until == "2026-04-06T15:45:00"
    assert rec_8_fork.net_pnl_inr < -1800.0

    # 8B: Historical Backfill Unwitnessed message edited 45s after post -> QUARANTINED_BACKFILL_EDIT
    sig_8_backfill_edit = TradeExecutionInput(
        signal_id="802_v1",
        channel_id="tg_1987654321",
        telegram_msg_id=802,
        server_ingested_at="2026-04-06T18:00:00",
        telegram_date="2026-04-01T09:20:00",
        telegram_edit_date="2026-04-01T09:20:45",  # 45s > 15s grace -> quarantined!
        verification_tier="HISTORICAL_BACKFILL_UNWITNESSED",
        source_event_ids=["802_MESSAGE_EDITED_1775015445"],
        segment="NFO_OPTIDX",
        underlying="NIFTY",
        instrument_key="NSE_FO|NIFTY|2026-04-07|24500|CE",
        side="BUY",
        order_trigger_type="CMP",
        claimed_entry_low=100.0,
        claimed_entry_high=100.0,
        stop_loss=80.0,
        targets=[150.0],
        holding_horizon="INTRADAY",
        contract_expiry="2026-04-07",
    )
    rec_8_bf = QuantExecutionEngine.simulate_signal(sig_8_backfill_edit, bars_8_fork)
    assert rec_8_bf.execution_status == "QUARANTINED_BACKFILL_EDIT"
    assert rec_8_bf.net_pnl_inr == 0.0

    # 8C: Pre-signal illiquid option front-running surge (>5x median vol + >15% 3m spike)
    bars_8_frontrun: list[MarketBar] = []
    base_t = parse_ts("2026-04-06T10:35:00")
    for m in range(20):
        bt = (base_t + timedelta(minutes=m)).isoformat()
        bars_8_frontrun.append(MarketBar(bt, open=50.0, high=50.5, low=49.5, close=50.0, volume=200.0))
    # 5-minute surge window [10:55 .. 10:59]: volume jumps 10x (2000 > 5*200) & price spikes +20% (50 -> 60)
    bars_8_frontrun.extend([
        MarketBar("2026-04-06T10:55:00", open=50.0, high=51.0, low=50.0, close=50.5, volume=400.0),
        MarketBar("2026-04-06T10:56:00", open=50.5, high=51.0, low=50.0, close=50.5, volume=500.0),
        MarketBar("2026-04-06T10:57:00", open=50.0, high=54.0, low=50.0, close=53.5, volume=1800.0),
        MarketBar("2026-04-06T10:58:00", open=53.5, high=58.0, low=53.0, close=57.5, volume=2400.0),
        MarketBar("2026-04-06T10:59:00", open=57.5, high=61.0, low=57.0, close=60.0, volume=2600.0),
        # Post-signal execution bars (pump dumps back to SL=48!)
        MarketBar("2026-04-06T11:01:00", open=60.0, high=61.0, low=58.0, close=59.0, volume=1900.0),
        MarketBar("2026-04-06T11:02:00", open=58.5, high=59.0, low=47.0, close=47.5, volume=3000.0),
    ])
    sig_8_frontrun = TradeExecutionInput(
        signal_id="803_v1",
        channel_id="tg_1987654321",
        telegram_msg_id=803,
        server_ingested_at="2026-04-06T11:00:00",
        segment="NFO_OPTSTK",
        underlying="ABCSTOCK",
        instrument_key="NSE_FO|ABCSTOCK|2026-04-28|500|CE",
        side="BUY",
        order_trigger_type="CMP",
        claimed_entry_low=60.0,
        claimed_entry_high=60.0,
        stop_loss=48.0,
        targets=[80.0],
        holding_horizon="INTRADAY",
        contract_expiry="2026-04-28",
        lot_size=250,
    )
    rec_8_fr = QuantExecutionEngine.simulate_signal(sig_8_frontrun, bars_8_frontrun)
    # Stock option base slip = max(0.75, 0.006*60) = 0.75 -> 2x front-run multiplier = 1.50 -> entry 61.50!
    assert "ILLIQUID_FRONT_RUN_RISK" in rec_8_fr.risk_flags
    assert rec_8_fr.verified_entry_fill == 61.50

    rep_8_gap = WindowSlicer.compute_date_window(
        "7d_with_gap_and_backfill_quarantine",
        [rec_8_fork, rec_8_bf, rec_8_fr],
        date(2026, 4, 1),
        date(2026, 4, 6),
        has_audit_gap=True,
    )
    assert rep_8_gap.backfill_edited_quarantine_count == 1
    assert rep_8_gap.rollup_promotion_blocked is True
    assert "INCOMPLETE_STREAM_GAP_WARNING" in rep_8_gap.window_warnings

    results["scenario_8_fork_backfill_and_frontrun"] = {
        "safe_risky_fork_50_50": {
            "signal_id": rec_8_fork.signal_id,
            "channel_id": rec_8_fork.channel_id,
            "lots": rec_8_fork.lots,
            "quantity": rec_8_fork.quantity,
            "safe_leg_exit": {
                "qty": rec_8_fork.tranche_exits[0].quantity,
                "fill": rec_8_fork.tranche_exits[0].slipped_exit_price,
                "gross_inr": rec_8_fork.tranche_exits[0].gross_pnl_inr,
            },
            "risky_leg_exit": {
                "qty": rec_8_fork.tranche_exits[1].quantity,
                "fill": rec_8_fork.tranche_exits[1].slipped_exit_price,
                "gross_inr": rec_8_fork.tranche_exits[1].gross_pnl_inr,
            },
            "cost_breakdown": asdict(rec_8_fork.cost_breakdown),
            "verified_net_pnl_inr": rec_8_fork.net_pnl_inr,
            "slot_return_pct": rec_8_fork.slot_return_pct,
            "embargo_until": rec_8_fork.embargo_until,
            "risk_flags": rec_8_fork.risk_flags,
        },
        "backfill_edit_quarantine": {
            "status": rec_8_bf.execution_status,
            "credited_pnl_inr": rec_8_bf.net_pnl_inr,
            "flags": rec_8_bf.risk_flags,
        },
        "illiquid_front_run_detector": {
            "verified_entry_fill_2x_slip": rec_8_fr.verified_entry_fill,
            "total_slippage_inr": rec_8_fr.cost_breakdown.slippage_inr,
            "verified_net_pnl_inr": rec_8_fr.net_pnl_inr,
            "flags": rec_8_fr.risk_flags,
        },
        "gap_window_guard": {
            "backfill_edited_quarantine_count": rep_8_gap.backfill_edited_quarantine_count,
            "rollup_promotion_blocked": rep_8_gap.rollup_promotion_blocked,
            "window_warnings": rep_8_gap.window_warnings,
        },
    }

    # --------------------------------------------------------------------------
    # Scenario 9: 3-Line Reality Comparison (Tipster Claimed vs Realistic 5s/30s/60s/180s
    #             vs "Took Tip & Forgot" 15:15 IST) + INR 1,00,000 Rupee Simulator
    # --------------------------------------------------------------------------
    sig_9a = TradeExecutionInput(
        signal_id="901_v1",
        channel_id="tg_1987654321",
        telegram_msg_id=901,
        server_ingested_at="2026-04-06T09:30:00",
        exchange_ltp_at_post=101.50,
        segment="NFO_OPTIDX",
        underlying="NIFTY",
        instrument_key="NSE_FO|NIFTY|2026-04-07|24500|CE",
        side="BUY",
        order_trigger_type="CMP",
        claimed_entry_low=100.0,
        claimed_entry_high=100.0,
        stop_loss=60.0,
        targets=[145.0],
        holding_horizon="INTRADAY",
        contract_expiry="2026-04-07",
        option_strike=24500.0,
        option_right="CE",
        lifecycle_events=[
            # Fast scalp exit message at 09:33:00 during brief spike to 118
            SignalMutationEvent(event_ts="2026-04-06T09:33:00", action="EXIT_ALL_CMP")
        ],
    )
    bars_9a = [
        MarketBar("2026-04-06T09:30:05", open=101.5, high=102.0, low=101.0, close=101.8),
        MarketBar("2026-04-06T09:30:30", open=101.8, high=102.2, low=101.5, close=102.0),
        MarketBar("2026-04-06T09:31:00", open=102.0, high=104.0, low=101.5, close=103.5),
        MarketBar("2026-04-06T09:33:00", open=118.0, high=119.0, low=112.0, close=113.0),
        MarketBar("2026-04-06T09:33:05", open=115.0, high=116.0, low=110.0, close=111.0),
        MarketBar("2026-04-06T09:33:30", open=111.0, high=112.0, low=107.0, close=108.0),
        MarketBar("2026-04-06T09:34:00", open=107.0, high=108.0, low=104.0, close=105.0),
        MarketBar("2026-04-06T15:15:00", open=68.0, high=69.0, low=67.0, close=67.5),
        MarketBar("2026-04-06T15:29:00", open=65.0, high=66.0, low=64.0, close=65.0),
    ]
    # Second call in channel: fake pre-spiked running price ("Buy @ 100" posted when LTP=106!)
    sig_9b = TradeExecutionInput(
        signal_id="902_v1",
        channel_id="tg_1987654321",
        telegram_msg_id=902,
        server_ingested_at="2026-04-06T11:10:00",
        exchange_ltp_at_post=106.0,  # +6.0% > 2.0% threshold -> FAKE_RUNNING_PRICE!
        segment="NFO_OPTIDX",
        underlying="NIFTY",
        instrument_key="NSE_FO|NIFTY|2026-04-07|24600|PE",
        side="BUY",
        order_trigger_type="CMP",
        claimed_entry_low=100.0,
        claimed_entry_high=100.0,
        stop_loss=85.0,
        targets=[112.0],
        holding_horizon="INTRADAY",
        contract_expiry="2026-04-07",
        option_strike=24600.0,
        option_right="PE",
    )
    bars_9b = [
        MarketBar("2026-04-06T11:10:05", open=106.5, high=113.0, low=106.0, close=112.5),
        MarketBar("2026-04-06T11:11:00", open=108.0, high=113.5, low=107.0, close=112.5),
        MarketBar("2026-04-06T15:15:00", open=88.0, high=89.0, low=87.0, close=88.0),
    ]
    sim_9, audit_9, l2_recs_9, l3_recs_9 = ThreeLineRealityEngine.evaluate_channel_three_lines(
        [(sig_9a, bars_9a), (sig_9b, bars_9b)],
        date(2026, 4, 6),
        date(2026, 4, 6),
    )
    assert sim_9.reconciliation_residual_inr == 0.0
    assert sim_9.line1_tipster_claimed_inr > 105_000.0
    assert sim_9.line1_tipster_claimed_inr > sim_9.line2_realistic_follower_60s_inr > sim_9.line3_took_tip_and_forgot_inr
    assert sim_9.line3_took_tip_and_forgot_inr < 94_000.0
    assert l3_recs_9[0].tranche_exits[0].exit_reason == "INTRADAY_1515_AUTO_SQUAREOFF"

    results["scenario_9_three_line_and_1L_simulator"] = {
        "rupee_simulator_100k": asdict(sim_9),
        "forensic_fake_price_and_burn": asdict(audit_9),
        "line3_forgot_exit_reason": l3_recs_9[0].tranche_exits[0].exit_reason,
    }

    # --------------------------------------------------------------------------
    # Scenario 10: STOCK_OPTION_PHYSICAL_DELIVERY_TRAP (HDFCBANK 1700 CE in E-2
    #              expiry week -> INR 84,150 physical margin > INR 20k slot ->
    #              RMS 15:15 IST forced square-off + INR 59 penalty + 2x spread)
    # --------------------------------------------------------------------------
    sig_10 = TradeExecutionInput(
        signal_id="1001_v1",
        channel_id="tg_1987654321",
        telegram_msg_id=1001,
        server_ingested_at="2026-04-24T10:00:00",  # Friday E-2 before Tue Apr 28 monthly expiry
        segment="NFO_OPTSTK",
        underlying="HDFCBANK",
        instrument_key="NSE_FO|HDFCBANK|2026-04-28|1700|CE",
        side="BUY",
        order_trigger_type="CMP",
        claimed_entry_low=32.0,
        claimed_entry_high=32.0,
        stop_loss=20.0,
        targets=[55.0],
        holding_horizon="POSITIONAL",
        contract_expiry="2026-04-28",
        option_strike=1700.0,
        option_right="CE",
        lot_size=550,
        underlying_spot_at_signal=1725.0,
    )
    bars_10 = [
        MarketBar("2026-04-24T10:01:00", open=32.0, high=34.0, low=31.0, close=33.0, underlying_spot_close=1725.0),
        MarketBar("2026-04-24T15:15:00", open=29.0, high=29.5, low=28.0, close=28.5, underlying_spot_close=1722.0),
        MarketBar("2026-04-24T15:29:00", open=28.5, high=29.0, low=28.0, close=28.5, underlying_spot_close=1722.0),
    ]
    rec_10 = QuantExecutionEngine.simulate_signal(sig_10, bars_10)
    assert "STOCK_OPTION_PHYSICAL_DELIVERY_TRAP" in rec_10.risk_flags
    assert rec_10.physical_delivery_margin_required_inr == 84_150.0  # 45% * 20% * (1700 * 550)
    assert rec_10.tranche_exits[0].exit_reason == "RMS_PHYSICAL_MARGIN_SQUAREOFF"
    assert rec_10.cost_breakdown.ancillary_dp_rms_inr == 50.0  # INR 50 + 18% GST = INR 59 RMS fee

    results["scenario_10_stock_option_physical_trap"] = {
        "verified_entry_fill_2x_spread": rec_10.verified_entry_fill,
        "physical_delivery_margin_required_inr": rec_10.physical_delivery_margin_required_inr,
        "exit_reason": rec_10.tranche_exits[0].exit_reason,
        "rms_ancillary_fee_ex_gst_inr": rec_10.cost_breakdown.ancillary_dp_rms_inr,
        "total_slippage_inr": rec_10.cost_breakdown.slippage_inr,
        "verified_net_pnl_inr": rec_10.net_pnl_inr,
        "risk_flags": rec_10.risk_flags,
    }

    # --------------------------------------------------------------------------
    # Scenario 11: BTST_GAP_THROUGH_SL (SL=95, next-day 09:15 open=62 -> 61.50 fill)
    #              + AVERAGING_DOWN_NO_SL + HERO_ZERO_LOTTERY + OTM_EXPIRY_WIPEOUT
    # --------------------------------------------------------------------------
    sig_11a_btst = TradeExecutionInput(
        signal_id="1101_v1",
        channel_id="tg_1987654321",
        telegram_msg_id=1101,
        server_ingested_at="2026-04-06T15:05:00",
        segment="NFO_OPTIDX",
        underlying="NIFTY",
        instrument_key="NSE_FO|NIFTY|2026-04-07|24500|CE",
        side="BUY",
        order_trigger_type="CMP",
        claimed_entry_low=110.0,
        claimed_entry_high=110.0,
        stop_loss=95.0,
        targets=[155.0],
        holding_horizon="BTST",
        contract_expiry="2026-04-07",
        option_strike=24500.0,
        option_right="CE",
    )
    bars_11a_btst = [
        MarketBar("2026-04-06T15:06:00", open=110.0, high=112.0, low=108.0, close=111.0),
        MarketBar("2026-04-06T15:29:00", open=111.0, high=112.0, low=110.0, close=111.5),
        # Next morning 09:15 IST overnight gap-down to 62.0 (straight through SL=95!)
        MarketBar("2026-04-07T09:15:00", open=62.0, high=65.0, low=58.0, close=60.0),
        MarketBar("2026-04-07T15:29:00", open=20.0, high=21.0, low=19.0, close=20.0),
    ]
    rec_11a = QuantExecutionEngine.simulate_signal(sig_11a_btst, bars_11a_btst)
    assert "BTST_GAP_THROUGH_SL" in rec_11a.risk_flags
    assert rec_11a.tranche_exits[0].slipped_exit_price == 61.50  # Filled at 62 - 0.50, NEVER 95!

    sig_11b_avg = TradeExecutionInput(
        signal_id="1102_v1",
        channel_id="tg_1987654321",
        telegram_msg_id=1102,
        server_ingested_at="2026-04-06T10:00:00",
        segment="NFO_OPTIDX",
        underlying="NIFTY",
        instrument_key="NSE_FO|NIFTY|2026-04-07|24900|CE",
        side="BUY",
        order_trigger_type="CMP",
        claimed_entry_low=100.0,
        claimed_entry_high=100.0,
        stop_loss=None,
        targets=[220.0],
        holding_horizon="POSITIONAL",
        contract_expiry="2026-04-07",
        is_hero_zero=True,
        option_strike=24900.0,
        option_right="CE",
        lifecycle_events=[
            SignalMutationEvent(
                event_ts="2026-04-06T13:00:00",
                action="ADD_AVERAGE_LOT",
                add_lots=1,
            )
        ],
    )
    bars_11b_avg = [
        MarketBar("2026-04-06T10:01:00", open=100.0, high=102.0, low=95.0, close=96.0),
        MarketBar("2026-04-06T13:01:00", open=60.0, high=61.0, low=58.0, close=59.0),
        MarketBar("2026-04-06T15:29:00", open=40.0, high=41.0, low=39.0, close=40.0),
        MarketBar(
            "2026-04-07T15:29:00",
            open=0.10,
            high=0.15,
            low=0.05,
            close=0.05,
            underlying_spot_close=24550.0,
        ),
    ]
    rec_11b = QuantExecutionEngine.simulate_signal(sig_11b_avg, bars_11b_avg)
    assert rec_11b.lots == 4 and rec_11b.quantity == 260  # 3 initial lots + 1 averaged lot!
    assert "AVERAGING_DOWN_NO_SL" in rec_11b.risk_flags
    assert "OTM_EXPIRY_WIPEOUT" in rec_11b.risk_flags
    assert "HERO_ZERO_LOTTERY" in rec_11b.risk_flags

    results["scenario_11_btst_gap_and_averaging_wipeout"] = {
        "btst_gap_through_sl": {
            "stated_sl": 95.0,
            "gap_open_raw": 62.0,
            "verified_exit_fill": rec_11a.tranche_exits[0].slipped_exit_price,
            "verified_net_pnl_inr": rec_11a.net_pnl_inr,
            "flags": rec_11a.risk_flags,
        },
        "averaging_down_expiry_wipeout": {
            "final_lots": rec_11b.lots,
            "final_quantity": rec_11b.quantity,
            "deployed_capital_inr": rec_11b.deployed_capital_inr,
            "verified_net_pnl_inr": rec_11b.net_pnl_inr,
            "flags": rec_11b.risk_flags,
        },
    }

    # --------------------------------------------------------------------------
    # Scenario 12: UNEXECUTABLE_MISSING_EXPIRY + ILLIQUID_STRIKE_REJECTED +
    #              Window Quarantine Telemetry
    # --------------------------------------------------------------------------
    sig_12a_no_exp = TradeExecutionInput(
        signal_id="1201_v1",
        channel_id="tg_1987654321",
        telegram_msg_id=1201,
        server_ingested_at="2026-04-06T09:40:00",
        segment="NFO_OPTIDX",
        underlying="NIFTY",
        instrument_key="NSE_FO|NIFTY|UNKNOWN|24500|CE",
        side="BUY",
        order_trigger_type="CMP",
        claimed_entry_low=110.0,
        claimed_entry_high=110.0,
        stop_loss=90.0,
        targets=[140.0],
        holding_horizon="INTRADAY",
        contract_expiry=None,
        expiry_explicit=False,  # Ambiguous "BUY NIFTY 24500 CE" with no expiry -> quarantined!
    )
    rec_12a = QuantExecutionEngine.simulate_signal(sig_12a_no_exp, bars_9a)
    assert rec_12a.execution_status == "UNEXECUTABLE_MISSING_EXPIRY"
    assert rec_12a.net_pnl_inr == 0.0

    sig_12b_illiquid = TradeExecutionInput(
        signal_id="1202_v1",
        channel_id="tg_1987654321",
        telegram_msg_id=1202,
        server_ingested_at="2026-04-06T10:20:00",
        segment="NFO_OPTSTK",
        underlying="TINYCAP",
        instrument_key="NSE_FO|TINYCAP|2026-04-28|900|CE",
        side="BUY",
        order_trigger_type="CMP",
        claimed_entry_low=15.0,
        claimed_entry_high=15.0,
        stop_loss=10.0,
        targets=[45.0],
        holding_horizon="INTRADAY",
        contract_expiry="2026-04-28",
        lot_size=500,
    )
    bars_12b_illiquid = [
        # Bar volume is only 1000 units (2 lots), while 20k slot wants 1 lot (500 > 20% of 1000 = 200)
        # and OI is 4000 (< 50 * 500 = 25,000)!
        MarketBar(
            "2026-04-06T10:21:00",
            open=15.0,
            high=46.0,
            low=14.5,
            close=45.0,
            volume=1000.0,
            open_interest=4000.0,
        ),
    ]
    rec_12b = QuantExecutionEngine.simulate_signal(sig_12b_illiquid, bars_12b_illiquid)
    assert rec_12b.execution_status == "ILLIQUID_STRIKE_REJECTED"
    assert rec_12b.net_pnl_inr == 0.0

    rep_12 = WindowSlicer.compute_date_window(
        "7d_quarantine_audit",
        [rec_10, rec_11a, rec_12a, rec_12b],
        date(2026, 4, 6),
        date(2026, 4, 24),
    )
    assert rep_12.missing_expiry_quarantine_count == 1
    assert rep_12.illiquid_strike_rejected_count == 1

    results["scenario_12_missing_expiry_and_illiquid_strike"] = {
        "missing_expiry_status": rec_12a.execution_status,
        "missing_expiry_flags": rec_12a.risk_flags,
        "illiquid_strike_status": rec_12b.execution_status,
        "illiquid_strike_flags": rec_12b.risk_flags,
        "window_missing_expiry_quarantine_count": rep_12.missing_expiry_quarantine_count,
        "window_illiquid_strike_rejected_count": rep_12.illiquid_strike_rejected_count,
    }

    return results


if __name__ == "__main__":
    suite_output = run_verification_suite()
    print("ALL 12 ADVERSARIAL QUANT VERIFICATION SCENARIOS PASSED DETERMINISTICALLY.")
    print(json.dumps(suite_output, indent=2))
