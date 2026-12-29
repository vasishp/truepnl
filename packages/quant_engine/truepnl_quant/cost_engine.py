"""Date-versioned Indian statutory transaction cost, lot-size, and NCL margin engine."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

from truepnl_contracts import Segment, StatutoryCostBreakdown


@dataclass(frozen=True)
class TaxRegime:
    """Statutory Indian transaction charge rates effective for a calendar date range."""

    regime_id: str
    effective_from: date
    effective_to: date
    stt_opt_sell_pct: float
    stt_opt_exercise_pct: float
    stt_fut_sell_pct: float
    stt_eq_intraday_sell_pct: float
    stt_eq_delivery_both_pct: float
    ctt_mcx_opt_sell_pct: float
    ctt_mcx_fut_sell_pct: float
    nse_txn_opt_pct: float
    nse_ipft_opt_pct: float
    nse_txn_fut_pct: float
    nse_ipft_fut_pct: float
    nse_txn_eq_pct: float
    nse_ipft_eq_pct: float
    bse_txn_opt_pct: float
    mcx_txn_opt_pct: float
    mcx_txn_fut_pct: float
    sebi_turnover_pct: float
    stamp_opt_buy_pct: float
    stamp_fut_buy_pct: float
    stamp_eq_intraday_buy_pct: float
    stamp_eq_delivery_buy_pct: float
    gst_rate: float


REGIME_FY25_26 = TaxRegime(
    regime_id="FY25_26_OCT2024_TO_MAR2026",
    effective_from=date(2024, 10, 1),
    effective_to=date(2026, 3, 31),
    stt_opt_sell_pct=0.0010,
    stt_opt_exercise_pct=0.00125,
    stt_fut_sell_pct=0.0002,
    stt_eq_intraday_sell_pct=0.00025,
    stt_eq_delivery_both_pct=0.0010,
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

REGIME_FY26_27 = TaxRegime(
    regime_id="FY26_27_BUDGET2026_APR2026_PLUS",
    effective_from=date(2026, 4, 1),
    effective_to=date(2099, 12, 31),
    stt_opt_sell_pct=0.0015,
    stt_opt_exercise_pct=0.0015,
    stt_fut_sell_pct=0.0005,
    stt_eq_intraday_sell_pct=0.00025,
    stt_eq_delivery_both_pct=0.0010,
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

TAX_REGIMES: tuple[TaxRegime, ...] = (REGIME_FY25_26, REGIME_FY26_27)


def get_tax_regime(trade_date: date) -> TaxRegime:
    """Resolve statutory tax schedule effective on trade_date."""
    for regime in TAX_REGIMES:
        if regime.effective_from <= trade_date <= regime.effective_to:
            return regime
    return REGIME_FY26_27 if trade_date >= date(2026, 4, 1) else REGIME_FY25_26


def get_index_lot_size(underlying: str, trade_date: date) -> int:
    """Resolve exchange-mandated index lot sizes across 2025-2026 SEBI/NSE circulars."""
    u = underlying.strip().upper()
    if u == "NIFTY":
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
    if u == "BANKEX":
        return 30
    return 1


def round_tick(price: float, tick: float = 0.05) -> float:
    """Round market price to nearest NSE/BSE tick increment (INR 0.05)."""
    return round(round(price / tick) * tick, 2)


def compute_half_spread_slippage(
    price: float, segment: Segment, impact_multiplier: float = 1.0
) -> float:
    """Compute retail half-spread plus liquidity impact slippage per unit."""
    if segment in ("NSE_EQ_INTRADAY", "NSE_EQ_DELIVERY", "NFO_FUT", "MCX_FUT"):
        base = 0.0005 * price
    elif segment in ("NFO_OPTIDX", "BFO_OPTIDX"):
        base = max(0.50, 0.0030 * price)
    else:
        base = max(0.75, 0.0060 * price)
    return base * impact_multiplier


def apply_slippage(
    raw_price: float,
    exec_side: Literal["BUY", "SELL"],
    segment: Segment,
    impact_multiplier: float = 1.0,
) -> float:
    """Apply half-spread slippage and tick-rounding in adverse execution direction."""
    slip = compute_half_spread_slippage(raw_price, segment, impact_multiplier)
    if exec_side == "BUY":
        return round_tick(raw_price + slip)
    return max(0.05, round_tick(raw_price - slip))


def trading_days_between(start_d: date, end_d: date) -> int:
    """Count weekday sessions from start_d (exclusive) to end_d (inclusive)."""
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
    option_right: Literal["CE", "PE"] | None,
    quantity: int,
    var_elm_pct: float = 0.20,
) -> float:
    """Compute NCL / retail broker physical delivery margin on NFO_OPTSTK during E-4..E-0."""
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
    return round((0.50 if is_itm else 0.25) * contract_notional, 2)


class StatutoryCostEngine:
    """Pure deterministic Indian statutory charge calculator returning StatutoryCostBreakdown."""

    @staticmethod
    def order_brokerage(segment: Segment, order_turnover: float) -> float:
        if segment == "NSE_EQ_DELIVERY":
            return 0.0
        if segment in ("NFO_OPTIDX", "NFO_OPTSTK", "BFO_OPTIDX", "MCX_OPT"):
            return 20.0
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
    def merge(costs: Sequence[StatutoryCostBreakdown]) -> StatutoryCostBreakdown:
        if not costs:
            return StatutoryCostBreakdown(regime_id="NONE")
        regime_id = next((c.regime_id for c in costs if c.regime_id != "NONE"), costs[0].regime_id)
        brokerage = 0.0
        stt = 0.0
        exch = 0.0
        sebi = 0.0
        gst = 0.0
        stamp = 0.0
        anc = 0.0
        slip = 0.0
        total = 0.0
        for item in costs:
            brokerage = round(brokerage + item.brokerage_inr, 2)
            stt = round(stt + item.stt_inr, 2)
            exch = round(exch + item.exchange_txn_inr, 2)
            sebi = round(sebi + item.sebi_turnover_inr, 2)
            gst = round(gst + item.gst_inr, 2)
            stamp = round(stamp + item.stamp_duty_inr, 2)
            anc = round(anc + item.ancillary_dp_rms_inr, 2)
            slip = round(slip + item.slippage_inr, 2)
            total = round(total + item.total_cost_inr, 2)
        return StatutoryCostBreakdown(
            regime_id=regime_id,
            brokerage_inr=brokerage,
            stt_inr=stt,
            exchange_txn_inr=exch,
            sebi_turnover_inr=sebi,
            gst_inr=gst,
            stamp_duty_inr=stamp,
            ancillary_dp_rms_inr=anc,
            slippage_inr=slip,
            total_cost_inr=total,
        )
