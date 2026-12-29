"""Fixed-Slot INR 1,00,000 WindowSlicer and formal rupee conservation verifiers."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, timedelta

import truepnl_contracts as c

from .cost_engine import StatutoryCostEngine, apply_slippage, trading_days_between
from .execution_core import SPOT_CHECK_TIERS
from .market_provider import format_ist_iso, parse_ist_datetime


class ConservationInvariantError(ValueError):
    """Raised when Formal Invariant 1 (rupee conservation) or Invariant 2 (since_joined) fails."""


class WindowAuditSlice(c.StrictContractModel):
    """Pre-reconciled window audit slice consumed by services/api and formal verifiers."""

    window: c.WindowKey
    start_date_ist: str
    end_date_ist: str
    effective_joined_at_ist: str | None
    selected_lag_sec: c.ReactionLagSec
    exclude_no_sl: bool
    has_stream_gap_warning: bool
    rupee_simulator_100k: c.RupeeSimulator100k
    series: list[c.ThreeLineSeriesPoint]
    max_drawdown_realistic_pct: float
    max_drawdown_forgot_pct: float
    filtered_trades: list[c.TradeLedgerRecord]
    danger_counts: dict[c.DangerBadgeCode, int]
    forensic_2_fake_price: c.Badge2FakePrice
    forensic_4_brokerage_burn: c.Badge4BrokerageBurn
    win_rate_pct: float
    profit_factor: float | None
    per_trade_expectancy_pct: float


def _curve_val_at_date(
    curve: Sequence[c.DailyMtmPoint],
    entry_ts_ist: str | None,
    status: c.ExecutionStatus,
    anchor_date: date,
    *,
    allow_unfilled_claimed: bool = False,
) -> float:
    if not allow_unfilled_claimed:
        if status not in ("CLOSED", "OPEN_MTM") or entry_ts_ist is None:
            return 0.0
        if anchor_date < parse_ist_datetime(entry_ts_ist).date():
            return 0.0
    if not curve:
        return 0.0
    first_d = date.fromisoformat(curve[0].trading_date)
    if anchor_date < first_d:
        return 0.0
    val = 0.0
    for pt in curve:
        if date.fromisoformat(pt.trading_date) <= anchor_date:
            val = pt.cumulative_net_equity_contribution_inr
        else:
            break
    return val


def _outcome_cost_at_date(
    rec: c.TradeLedgerRecord, out: c.LagExecutionOutcome, anchor_date: date
) -> float:
    if out.execution_status not in ("CLOSED", "OPEN_MTM") or out.entry_fill_ts_ist is None:
        return 0.0
    entry_d = parse_ist_datetime(out.entry_fill_ts_ist).date()
    if anchor_date < entry_d:
        return 0.0
    if not out.daily_mtm_curve:
        return out.cost_breakdown.total_cost_inr
    last_d = date.fromisoformat(out.daily_mtm_curve[-1].trading_date)
    if anchor_date >= last_d:
        return out.cost_breakdown.total_cost_inr

    ex_up_to = [
        t for t in out.tranche_exits if parse_ist_datetime(t.exit_ts_ist).date() <= anchor_date
    ]
    rem_qty = max(0, out.quantity - sum(t.quantity for t in ex_up_to))
    closed_exit_sum = sum(t.exit_cost.total_cost_inr for t in out.tranche_exits)
    entry_cost_total = max(0.0, round(out.cost_breakdown.total_cost_inr - closed_exit_sum, 2))

    mark_px = out.daily_mtm_curve[0].mark_price
    for pt in out.daily_mtm_curve:
        if date.fromisoformat(pt.trading_date) <= anchor_date:
            mark_px = pt.mark_price
        else:
            break

    est_open_exit = 0.0
    if rem_qty > 0:
        exit_side: c.Literal["BUY", "SELL"] = "SELL"
        if out.tranche_exits:
            first_ex = out.tranche_exits[0]
            if first_ex.slipped_exit_price > first_ex.raw_exit_price:
                exit_side = "BUY"
        elif out.cost_breakdown.stamp_duty_inr == 0.0 and out.cost_breakdown.stt_inr > 0.0:
            exit_side = "BUY"
        mtm_px = apply_slippage(mark_px, exit_side, rec.segment)
        est_open_exit = StatutoryCostEngine.compute_leg_cost(
            segment=rec.segment,
            leg_side=exit_side,
            turnover=mtm_px * rem_qty,
            trade_date=anchor_date,
            num_orders=1,
        ).total_cost_inr
    realized_ex_cost = sum(t.exit_cost.total_cost_inr for t in ex_up_to)
    return round(entry_cost_total + realized_ex_cost + est_open_exit, 2)


def _resolve_window_bounds(
    window: c.WindowKey,
    eval_date: date,
    cohort: Sequence[c.TradeLedgerRecord],
    joined_dt_date: date | None,
) -> tuple[date, date]:
    if window == "7d":
        return eval_date - timedelta(days=6), eval_date
    if window == "30d":
        return eval_date - timedelta(days=29), eval_date
    if window == "90d":
        return eval_date - timedelta(days=89), eval_date
    if window == "Q1":
        return date(eval_date.year, 1, 1), min(eval_date, date(eval_date.year, 3, 31))
    if window == "Q2":
        q2_start = date(eval_date.year, 4, 1)
        return q2_start, (min(eval_date, date(eval_date.year, 6, 30)) if eval_date >= q2_start else date(eval_date.year, 3, 31))
    if window == "since_joined":
        start_d = joined_dt_date if joined_dt_date is not None else eval_date
        return start_d, eval_date
    # last_100_trades
    if not cohort:
        return eval_date, eval_date
    earliest_sig = min(parse_ist_datetime(r.signal_ts_ist).date() for r in cohort)
    return earliest_sig, eval_date


def _trade_active_in_bounds(rec: c.TradeLedgerRecord, start_d: date, end_d: date) -> bool:
    if end_d < start_d:
        return False
    sig_d = parse_ist_datetime(rec.signal_ts_ist).date()
    if start_d <= sig_d <= end_d:
        return True
    for lag in (30, 60, 180):
        out = rec.realistic_by_lag_sec.get(lag)
        if out and out.execution_status in ("CLOSED", "OPEN_MTM") and out.entry_fill_ts_ist:
            e_d = parse_ist_datetime(out.entry_fill_ts_ist).date()
            x_d = (
                parse_ist_datetime(out.final_exit_ts_ist).date()
                if out.final_exit_ts_ist
                else date(2099, 12, 31)
            )
            if e_d <= end_d and x_d >= start_d:
                return True
    for curve in (rec.forgot_1515_daily_mtm_curve, rec.claimed_daily_mtm_curve):
        if any(start_d <= date.fromisoformat(pt.trading_date) <= end_d for pt in curve):
            return True
    return False


class WindowSlicer:
    """Fixed-Slot INR 1,00,000 multi-lag window slicer across all 7 canonical windows."""

    BASE_CAPITAL_INR: float = 100_000.0

    @classmethod
    def slice_window(
        cls,
        records: Sequence[c.TradeLedgerRecord],
        *,
        window: c.WindowKey = "90d",
        eval_clock_ist: str = c.DEFAULT_LOCAL_REF_CLOCK_IST,
        selected_lag_sec: c.ReactionLagSec = 60,
        exclude_no_sl: bool = False,
        joined_at_ist: str | None = None,
        has_affiliate_demat_link: bool = False,
        has_stream_gap_warning: bool = False,
    ) -> WindowAuditSlice:
        eval_dt = parse_ist_datetime(eval_clock_ist)
        eval_date = eval_dt.date()

        stream_all = [
            r
            for r in records
            if r.verification_tier not in SPOT_CHECK_TIERS
            and parse_ist_datetime(r.signal_ts_ist) <= eval_dt
        ]
        stream_all.sort(key=lambda r: parse_ist_datetime(r.signal_ts_ist))

        effective_joined_ist: str | None = None
        is_since_joined = window == "since_joined"
        join_date_val: date | None = None
        if is_since_joined:
            raw_join = joined_at_ist or c.DEFAULT_DEMO_JOINED_AT_IST
            join_dt = parse_ist_datetime(raw_join)
            effective_joined_ist = format_ist_iso(join_dt)
            join_date_val = join_dt.date()
            unfiltered_cohort = [
                r for r in stream_all if parse_ist_datetime(r.signal_ts_ist) >= join_dt
            ]
        else:
            unfiltered_cohort = list(stream_all)

        if window == "last_100_trades":
            unfiltered_cohort = unfiltered_cohort[-100:]

        start_d, end_d = _resolve_window_bounds(
            window, eval_date, unfiltered_cohort, join_date_val
        )
        prior_anchor = start_d - timedelta(days=1)

        unfiltered_window_trades = [
            r for r in unfiltered_cohort if _trade_active_in_bounds(r, start_d, end_d)
        ]
        window_trades = (
            [r for r in unfiltered_window_trades if r.stop_loss_defined]
            if exclude_no_sl
            else list(unfiltered_window_trades)
        )

        # Unfiltered Forensic Badge #2 & #4 per DEC-05
        n_unfiltered = len(unfiltered_window_trades)
        fake_hits = [r for r in unfiltered_window_trades if "FAKE_RUNNING_PRICE" in r.danger_badges]
        mean_inf = (
            round(sum(r.entry_price_inflation_inr for r in fake_hits) / len(fake_hits), 2)
            if fake_hits
            else 0.0
        )
        badge_2 = c.Badge2FakePrice(
            fake_price_mismatch_pct=round((len(fake_hits) / max(1, n_unfiltered)) * 100.0, 2)
            if n_unfiltered > 0
            else 0.0,
            fake_price_count=len(fake_hits),
            mean_entry_inflation_inr=mean_inf,
        )

        unfiltered_tax_sum = round(
            sum(
                _outcome_cost_at_date(r, r.realistic_by_lag_sec[60], end_d)
                - (
                    0.0
                    if is_since_joined
                    else _outcome_cost_at_date(r, r.realistic_by_lag_sec[60], prior_anchor)
                )
                for r in unfiltered_window_trades
            ),
            2,
        )
        t_days = max(1, trading_days_between(start_d - timedelta(days=1), end_d))
        badge_4 = c.Badge4BrokerageBurn(
            tax_and_brokerage_burn_pct_of_100k=round(
                (unfiltered_tax_sum / cls.BASE_CAPITAL_INR) * 100.0, 2
            ),
            tax_and_brokerage_burn_inr=unfiltered_tax_sum,
            calls_per_trading_day=round(n_unfiltered / t_days, 2) if end_d >= start_d else 0.0,
            has_affiliate_demat_link=has_affiliate_demat_link,
        )

        danger_counts: dict[c.DangerBadgeCode, int] = {code: 0 for code in c.DANGER_BADGE_CODES}
        for r in unfiltered_window_trades:
            for b_code in r.danger_badges:
                danger_counts[b_code] = danger_counts.get(b_code, 0) + 1

        # Collect all active MTM dates inside [start_d, end_d]
        all_days_set: set[date] = set()
        for r in window_trades:
            for curve in (
                r.claimed_daily_mtm_curve,
                r.realistic_by_lag_sec[30].daily_mtm_curve,
                r.realistic_by_lag_sec[60].daily_mtm_curve,
                r.realistic_by_lag_sec[180].daily_mtm_curve,
                r.forgot_1515_daily_mtm_curve,
            ):
                for pt in curve:
                    pt_d = date.fromisoformat(pt.trading_date)
                    if start_d <= pt_d <= end_d:
                        all_days_set.add(pt_d)
        all_days = sorted(all_days_set)

        day_open_cap: dict[date, float] = {}
        peak_concurrent = 0.0
        for d in all_days:
            cap_d = 0.0
            for r in window_trades:
                out60 = r.realistic_by_lag_sec[60]
                if out60.execution_status in ("CLOSED", "OPEN_MTM") and out60.entry_fill_ts_ist:
                    e_d = parse_ist_datetime(out60.entry_fill_ts_ist).date()
                    x_d = (
                        parse_ist_datetime(out60.final_exit_ts_ist).date()
                        if out60.final_exit_ts_ist
                        else date(2099, 12, 31)
                    )
                    if e_d <= d <= x_d:
                        cap_d += out60.deployed_capital_inr
            day_open_cap[d] = round(cap_d, 2)
            peak_concurrent = max(peak_concurrent, cap_d)

        denom = round(max(cls.BASE_CAPITAL_INR, peak_concurrent), 2)
        scale = cls.BASE_CAPITAL_INR / denom

        # Window deltas across Claimed, Realistic {30, 60, 180}, and Forgot 15:15
        sum_claimed = 0.0
        sum_real_net: dict[int, float] = {30: 0.0, 60: 0.0, 180: 0.0}
        sum_real_tax: dict[int, float] = {30: 0.0, 60: 0.0, 180: 0.0}
        sum_real_gross: dict[int, float] = {30: 0.0, 60: 0.0, 180: 0.0}
        sum_forgot_net = 0.0
        sel_trade_deltas: list[tuple[float, float]] = []

        for r in window_trades:
            c_end = _curve_val_at_date(
                r.claimed_daily_mtm_curve, None, r.execution_status, end_d, allow_unfilled_claimed=True
            )
            c_start = (
                0.0
                if is_since_joined
                else _curve_val_at_date(
                    r.claimed_daily_mtm_curve, None, r.execution_status, prior_anchor, allow_unfilled_claimed=True
                )
            )
            sum_claimed = round(sum_claimed + (c_end - c_start), 2)

            for lag in (30, 60, 180):
                out = r.realistic_by_lag_sec[lag]
                n_end = _curve_val_at_date(
                    out.daily_mtm_curve, out.entry_fill_ts_ist, out.execution_status, end_d
                )
                n_start = (
                    0.0
                    if is_since_joined
                    else _curve_val_at_date(
                        out.daily_mtm_curve, out.entry_fill_ts_ist, out.execution_status, prior_anchor
                    )
                )
                t_end = _outcome_cost_at_date(r, out, end_d)
                t_start = 0.0 if is_since_joined else _outcome_cost_at_date(r, out, prior_anchor)
                d_net = round(n_end - n_start, 2)
                d_tax = round(t_end - t_start, 2)
                d_gross = round(d_net + d_tax, 2)
                sum_real_net[lag] = round(sum_real_net[lag] + d_net, 2)
                sum_real_tax[lag] = round(sum_real_tax[lag] + d_tax, 2)
                sum_real_gross[lag] = round(sum_real_gross[lag] + d_gross, 2)
                if lag == selected_lag_sec and out.execution_status in ("CLOSED", "OPEN_MTM") and out.entry_fill_ts_ist:
                    sel_trade_deltas.append((d_net, out.effective_slot_denom_inr))

            f_entry = r.realistic_by_lag_sec[60].entry_fill_ts_ist
            f_stat: c.ExecutionStatus = (
                "CLOSED" if f_entry is not None and r.forgot_1515_exit_inr is not None
                else ("OPEN_MTM" if f_entry is not None else r.execution_status)
            )
            f_end = _curve_val_at_date(r.forgot_1515_daily_mtm_curve, f_entry, f_stat, end_d)
            f_start = (
                0.0
                if is_since_joined
                else _curve_val_at_date(r.forgot_1515_daily_mtm_curve, f_entry, f_stat, prior_anchor)
            )
            sum_forgot_net = round(sum_forgot_net + (f_end - f_start), 2)

        claimed_end_inr = round(cls.BASE_CAPITAL_INR + scale * sum_claimed, 2)
        real_30_end = round(cls.BASE_CAPITAL_INR + scale * sum_real_net[30], 2)
        real_60_end = round(cls.BASE_CAPITAL_INR + scale * sum_real_net[60], 2)
        real_180_end = round(cls.BASE_CAPITAL_INR + scale * sum_real_net[180], 2)
        real_map = {30: real_30_end, 60: real_60_end, 180: real_180_end}
        sel_real_end = real_map[selected_lag_sec]
        forgot_end_inr = round(cls.BASE_CAPITAL_INR + scale * sum_forgot_net, 2)

        lag_slip_loss = round(
            scale * (sum_claimed - sum_real_gross[selected_lag_sec]), 2
        )
        tax_burn = round(scale * sum_real_tax[selected_lag_sec], 2)
        missed_exit_loss = round(sel_real_end - forgot_end_inr, 2)
        residual = round(
            (claimed_end_inr - lag_slip_loss - tax_burn - missed_exit_loss) - forgot_end_inr,
            2,
        )

        sim_100k = c.RupeeSimulator100k(
            starting_inr=100000,
            effective_capital_denom_inr=denom,
            selected_lag_sec=selected_lag_sec,
            claimed_ending_inr=claimed_end_inr,
            selected_realistic_ending_inr=sel_real_end,
            realistic_30s_ending_inr=real_30_end,
            realistic_60s_ending_inr=real_60_end,
            realistic_180s_ending_inr=real_180_end,
            took_and_forgot_1515_ending_inr=forgot_end_inr,
            lag_and_slippage_loss_inr=lag_slip_loss,
            brokerage_and_statutory_tax_burn_inr=tax_burn,
            missed_chat_exit_and_theta_loss_inr=missed_exit_loss,
            reconciliation_residual_inr=residual,
        )

        # Daily 3-line balance series and peak-relative Max Drawdowns
        series: list[c.ThreeLineSeriesPoint] = []
        peak_real = cls.BASE_CAPITAL_INR
        peak_forgot = cls.BASE_CAPITAL_INR
        mdd_real = 0.0
        mdd_forgot = 0.0

        for d in all_days:
            cum_c = 0.0
            cum_r = 0.0
            cum_f = 0.0
            for r in window_trades:
                c_d = _curve_val_at_date(
                    r.claimed_daily_mtm_curve, None, r.execution_status, d, allow_unfilled_claimed=True
                )
                c_0 = (
                    0.0
                    if is_since_joined
                    else _curve_val_at_date(
                        r.claimed_daily_mtm_curve, None, r.execution_status, prior_anchor, allow_unfilled_claimed=True
                    )
                )
                cum_c += c_d - c_0

                out_sel = r.realistic_by_lag_sec[selected_lag_sec]
                r_d = _curve_val_at_date(
                    out_sel.daily_mtm_curve, out_sel.entry_fill_ts_ist, out_sel.execution_status, d
                )
                r_0 = (
                    0.0
                    if is_since_joined
                    else _curve_val_at_date(
                        out_sel.daily_mtm_curve, out_sel.entry_fill_ts_ist, out_sel.execution_status, prior_anchor
                    )
                )
                cum_r += r_d - r_0

                f_entry = r.realistic_by_lag_sec[60].entry_fill_ts_ist
                f_stat = (
                    "CLOSED" if f_entry is not None and r.forgot_1515_exit_inr is not None
                    else ("OPEN_MTM" if f_entry is not None else r.execution_status)
                )
                f_d = _curve_val_at_date(r.forgot_1515_daily_mtm_curve, f_entry, f_stat, d)
                f_0 = (
                    0.0
                    if is_since_joined
                    else _curve_val_at_date(r.forgot_1515_daily_mtm_curve, f_entry, f_stat, prior_anchor)
                )
                cum_f += f_d - f_0

            bal_c = round(cls.BASE_CAPITAL_INR + scale * cum_c, 2)
            bal_r = round(cls.BASE_CAPITAL_INR + scale * cum_r, 2)
            bal_f = round(cls.BASE_CAPITAL_INR + scale * cum_f, 2)
            peak_real = max(peak_real, bal_r)
            peak_forgot = max(peak_forgot, bal_f)
            if peak_real > 0:
                mdd_real = max(mdd_real, ((peak_real - bal_r) / peak_real) * 100.0)
            if peak_forgot > 0:
                mdd_forgot = max(mdd_forgot, ((peak_forgot - bal_f) / peak_forgot) * 100.0)

            series.append(
                c.ThreeLineSeriesPoint(
                    date_ist=d.isoformat(),
                    claimed_balance_inr=bal_c,
                    realistic_balance_inr=bal_r,
                    forgot_1515_balance_inr=bal_f,
                    peak_open_capital_inr=day_open_cap.get(d, 0.0),
                )
            )

        wins = [d for d, _ in sel_trade_deltas if d > 0]
        losses = [d for d, _ in sel_trade_deltas if d < 0]
        win_rate = round((len(wins) / len(sel_trade_deltas)) * 100.0, 2) if sel_trade_deltas else 0.0
        pf = round(sum(wins) / abs(sum(losses)), 3) if losses else (None if not wins else 999.0)
        expectancy = (
            round(
                sum((d / s_denom) * 100.0 for d, s_denom in sel_trade_deltas) / len(sel_trade_deltas),
                4,
            )
            if sel_trade_deltas
            else 0.0
        )

        return WindowAuditSlice(
            window=window,
            start_date_ist=start_d.isoformat(),
            end_date_ist=end_d.isoformat(),
            effective_joined_at_ist=effective_joined_ist,
            selected_lag_sec=selected_lag_sec,
            exclude_no_sl=exclude_no_sl,
            has_stream_gap_warning=has_stream_gap_warning,
            rupee_simulator_100k=sim_100k,
            series=series,
            max_drawdown_realistic_pct=round(mdd_real, 2),
            max_drawdown_forgot_pct=round(mdd_forgot, 2),
            filtered_trades=window_trades,
            danger_counts=danger_counts,
            forensic_2_fake_price=badge_2,
            forensic_4_brokerage_burn=badge_4,
            win_rate_pct=win_rate,
            profit_factor=pf,
            per_trade_expectancy_pct=expectancy,
        )


def verify_rupee_conservation_invariant(sim: c.RupeeSimulator100k) -> None:
    """Assert Formal Invariant 1: zero-residual rupee conservation (<= INR 0.02)."""
    lag_map: dict[int, float] = {
        30: sim.realistic_30s_ending_inr,
        60: sim.realistic_60s_ending_inr,
        180: sim.realistic_180s_ending_inr,
    }
    expected_sel = lag_map[sim.selected_lag_sec]
    if abs(sim.selected_realistic_ending_inr - expected_sel) > 0.01:
        raise ConservationInvariantError(
            f"Selected lag mismatch: {sim.selected_realistic_ending_inr} != {expected_sel}"
        )

    eq1_diff = abs(
        (
            sim.claimed_ending_inr
            - sim.lag_and_slippage_loss_inr
            - sim.brokerage_and_statutory_tax_burn_inr
        )
        - sim.selected_realistic_ending_inr
    )
    if eq1_diff > 0.02:
        raise ConservationInvariantError(
            f"Invariant 1 (Claimed -> Realistic) residual {eq1_diff:.4f} > 0.02"
        )

    eq2_diff = abs(
        (sim.selected_realistic_ending_inr - sim.missed_chat_exit_and_theta_loss_inr)
        - sim.took_and_forgot_1515_ending_inr
    )
    if eq2_diff > 0.02:
        raise ConservationInvariantError(
            f"Invariant 1 (Realistic -> Forgot) residual {eq2_diff:.4f} > 0.02"
        )

    if abs(sim.reconciliation_residual_inr) > 0.02:
        raise ConservationInvariantError(
            f"reconciliation_residual_inr {sim.reconciliation_residual_inr:.4f} > 0.02"
        )


def verify_since_joined_isolation_invariant(
    full_ledger: Sequence[c.TradeLedgerRecord],
    slice_result: WindowAuditSlice,
    *,
    joined_at_ist: str,
    eval_clock_ist: str,
    selected_lag_sec: c.ReactionLagSec = 60,
    exclude_no_sl: bool = False,
) -> None:
    """Assert Formal Invariant 2: 0.00 rupee contamination from signals posted before joined_at_ist."""
    join_dt = parse_ist_datetime(joined_at_ist)
    for rec in slice_result.filtered_trades:
        if parse_ist_datetime(rec.signal_ts_ist) < join_dt:
            raise ConservationInvariantError(
                f"Pre-join signal {rec.trade_id} ({rec.signal_ts_ist}) leaked into since_joined"
            )

    post_only = [r for r in full_ledger if parse_ist_datetime(r.signal_ts_ist) >= join_dt]
    clean = WindowSlicer.slice_window(
        post_only,
        window="since_joined",
        eval_clock_ist=eval_clock_ist,
        selected_lag_sec=selected_lag_sec,
        exclude_no_sl=exclude_no_sl,
        joined_at_ist=joined_at_ist,
    )
    a = slice_result.rupee_simulator_100k
    b = clean.rupee_simulator_100k
    for field_name in (
        "claimed_ending_inr",
        "selected_realistic_ending_inr",
        "realistic_30s_ending_inr",
        "realistic_60s_ending_inr",
        "realistic_180s_ending_inr",
        "took_and_forgot_1515_ending_inr",
    ):
        diff = abs(getattr(a, field_name) - getattr(b, field_name))
        if diff > 0.001:
            raise ConservationInvariantError(
                f"Pre-join carry contaminated {field_name}: {getattr(a, field_name)} vs {getattr(b, field_name)}"
            )


def build_audited_trade_row(
    rec: c.TradeLedgerRecord,
    *,
    eval_clock_ist: str,
    selected_lag_sec: c.ReactionLagSec = 60,
) -> c.AuditedTradeRow:
    """Project TradeLedgerRecord into SEBI 15:45 IST embargo-safe AuditedTradeRow."""
    eval_dt = parse_ist_datetime(eval_clock_ist)
    emb_dt = parse_ist_datetime(rec.embargo_until_ist)
    if rec.execution_status == "OPEN_MTM" or eval_dt < emb_dt:
        return c.EmbargoedIntradayTradeRow(
            trade_id=rec.trade_id,
            signal_ts_ist=rec.signal_ts_ist,
            embargo_until_ist=rec.embargo_until_ist,
            segment=rec.segment,
            danger_badges=[
                b for b in rec.danger_badges if b != "FAKE_RUNNING_PRICE"
            ],
        )

    out = rec.realistic_by_lag_sec[selected_lag_sec]
    settled_status: c.SettledExecutionStatus = (
        rec.execution_status  # type: ignore[assignment]
        if rec.execution_status != "OPEN_MTM"
        else "CLOSED"
    )
    return c.SettledInspectableTradeRow(
        trade_id=rec.trade_id,
        signal_id=rec.signal_id,
        signal_ts_ist=rec.signal_ts_ist,
        closed_ts_ist=out.final_exit_ts_ist if out.final_exit_ts_ist else rec.closed_ts_ist,
        instrument_display=rec.instrument_display,
        segment=rec.segment,
        execution_status=settled_status,
        claimed_entry_inr=rec.claimed_entry_inr,
        realistic_fill_inr=out.verified_entry_fill_inr,
        realistic_exit_inr=out.verified_exit_fill_inr,
        forgot_1515_exit_inr=rec.forgot_1515_exit_inr,
        lots=out.lots,
        quantity=out.quantity,
        claimed_pnl_inr=rec.claimed_pnl_inr,
        realistic_net_pnl_inr=out.net_pnl_inr,
        forgot_1515_net_pnl_inr=rec.forgot_1515_net_pnl_inr,
        total_statutory_and_brokerage_inr=out.cost_breakdown.total_cost_inr,
        total_slippage_inr=out.cost_breakdown.slippage_inr,
        is_edited_after_post=rec.is_edited_after_post,
        is_deleted_by_admin=rec.is_deleted_by_admin,
        is_disputed_parse=rec.is_disputed_parse,
        danger_badges=list(rec.danger_badges),
    )
