"""Single-lag bar-by-bar simulator and Line 1 Tipster Claimed curve evaluator."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from math import floor
from typing import Literal

import truepnl_contracts as c

from .cost_engine import (
    StatutoryCostEngine,
    apply_slippage,
    compute_stock_option_delivery_margin,
    get_index_lot_size,
    trading_days_between,
)
from .execution_core import (
    FIXED_SLOT_INR,
    RUNAWAY_TOLERANCE_PCT,
    SingleRunResult,
    _close_partial_qty,
    _close_tranches,
    _record_eod_mtm,
    allocate_position,
    detect_pre_signal_front_running,
    format_bar_ist,
    split_tranches,
)
from .market_provider import parse_ist_datetime


def _empty_single_run(
    status: c.ExecutionStatus,
    badges: list[c.DangerBadgeCode],
    entry_inflation: float = 0.0,
) -> SingleRunResult:
    return SingleRunResult(
        execution_status=status,
        entry_fill_ts_ist=None,
        final_exit_ts_ist=None,
        verified_entry_fill_inr=None,
        verified_exit_fill_inr=None,
        quantity=0,
        lots=0,
        deployed_capital_inr=0.0,
        effective_slot_denom_inr=FIXED_SLOT_INR,
        gross_pnl_inr=0.0,
        cost_breakdown=c.StatutoryCostBreakdown(regime_id="NONE"),
        net_pnl_inr=0.0,
        tranche_exits=[],
        daily_mtm_curve=[],
        danger_badges=list(dict.fromkeys(badges)),
        physical_delivery_margin_required_inr=0.0,
        entry_price_inflation_inr=entry_inflation,
    )


def simulate_single_mode(
    signal: c.TradeExecutionInput,
    bars: list[c.MarketBar],
    *,
    lag_sec: int,
    execution_mode: Literal["REALISTIC_FOLLOWER", "TOOK_TIP_AND_FORGOT"],
    eval_dt: datetime | None = None,
    forced_status: c.ExecutionStatus | None = None,
) -> SingleRunResult:
    eff_sig_str = (
        signal.telegram_date_ist
        if signal.verification_tier == "HISTORICAL_BACKFILL_UNWITNESSED"
        and signal.telegram_date_ist
        else signal.server_ingested_at_ist
    )
    t_sig = parse_ist_datetime(eff_sig_str)
    t_earliest = t_sig + timedelta(seconds=lag_sec)
    sig_date = t_sig.date()
    lot_size = signal.lot_size or get_index_lot_size(signal.underlying, sig_date)
    badges: list[c.DangerBadgeCode] = []

    entry_inf = 0.0
    if signal.exchange_ltp_at_post is not None:
        fav_gap = (
            signal.exchange_ltp_at_post - signal.claimed_entry_low
            if signal.side == "BUY"
            else signal.claimed_entry_high - signal.exchange_ltp_at_post
        )
        if fav_gap > max(1.0, 0.02 * signal.exchange_ltp_at_post):
            badges.append("FAKE_RUNNING_PRICE")
            entry_inf = round(max(0.0, fav_gap), 2)

    if signal.is_hero_zero:
        badges.append("HERO_ZERO_LOTTERY")
    if signal.stop_loss is None:
        badges.append("MISSING_STOP_LOSS")

    if forced_status is not None:
        return _empty_single_run(forced_status, badges, entry_inf)

    if signal.verification_tier == "HISTORICAL_BACKFILL_UNWITNESSED":
        if signal.telegram_date_ist and signal.telegram_edit_date_ist:
            edit_lag = (
                parse_ist_datetime(signal.telegram_edit_date_ist)
                - parse_ist_datetime(signal.telegram_date_ist)
            ).total_seconds()
            if edit_lag > 15.0:
                return _empty_single_run("QUARANTINED_BACKFILL_EDIT", badges, entry_inf)

    is_option = signal.segment in ("NFO_OPTIDX", "NFO_OPTSTK", "BFO_OPTIDX", "MCX_OPT")
    if is_option and signal.contract_expiry is None and not signal.expiry_explicit:
        badges.append("MISSING_EXPIRY_DATE")
        return _empty_single_run("UNEXECUTABLE_MISSING_EXPIRY", badges, entry_inf)

    impact_mult = 1.0
    if detect_pre_signal_front_running(signal, bars, t_sig):
        badges.append("ILLIQUID_FRONT_RUN_RISK")
        impact_mult = 2.0

    expiry_dt = date.fromisoformat(signal.contract_expiry) if signal.contract_expiry else None
    if signal.segment == "NFO_OPTSTK" and expiry_dt is not None:
        if trading_days_between(sig_date, expiry_dt) <= 4:
            badges.append("STOCK_OPTION_PHYSICAL_DELIVERY_TRAP")
            impact_mult = max(impact_mult, 2.0)

    eligible = [
        b
        for b in bars
        if parse_ist_datetime(b.bar_ts_ist) >= t_earliest
        and (eval_dt is None or parse_ist_datetime(b.bar_ts_ist) <= eval_dt)
    ]
    if not eligible:
        return _empty_single_run("UNTRIGGERED_EXPIRED", badges, entry_inf)

    p_mkt_0 = eligible[0].open
    upper_cap = signal.claimed_entry_high * (1.0 + RUNAWAY_TOLERANCE_PCT)
    lower_cap = signal.claimed_entry_low * (1.0 - RUNAWAY_TOLERANCE_PCT)
    if signal.side == "BUY":
        if p_mkt_0 > upper_cap or (signal.targets and p_mkt_0 >= signal.targets[0]):
            return _empty_single_run("UNEXECUTABLE_CHASING", badges, entry_inf)
    else:
        if p_mkt_0 < lower_cap or (signal.targets and p_mkt_0 <= signal.targets[0]):
            return _empty_single_run("UNEXECUTABLE_CHASING", badges, entry_inf)

    entry_bar_idx: int | None = None
    raw_entry_price: float | None = None
    for idx, bar in enumerate(eligible):
        b_dt = parse_ist_datetime(bar.bar_ts_ist)
        if signal.holding_horizon == "INTRADAY" and (
            b_dt.date() > sig_date or b_dt.time() > time(15, 0)
        ):
            break
        cancelled = any(
            ev.action == "CANCEL_UNTRIGGERED" and parse_ist_datetime(ev.event_ts_ist) <= b_dt
            for ev in signal.lifecycle_events
        )
        if cancelled:
            return _empty_single_run("CANCELLED_BEFORE_FILL", badges, entry_inf)

        if signal.order_trigger_type == "CMP":
            entry_bar_idx, raw_entry_price = idx, bar.open
            break
        if signal.order_trigger_type == "ABOVE" and signal.side == "BUY":
            trig = signal.claimed_entry_high
            if bar.open >= trig:
                if bar.open > upper_cap:
                    return _empty_single_run("UNEXECUTABLE_CHASING", badges, entry_inf)
                entry_bar_idx, raw_entry_price = idx, bar.open
                break
            if bar.high >= trig:
                entry_bar_idx, raw_entry_price = idx, trig
                break
        elif signal.order_trigger_type == "BELOW" and signal.side == "SELL":
            trig = signal.claimed_entry_low
            if bar.open <= trig:
                if bar.open < lower_cap:
                    return _empty_single_run("UNEXECUTABLE_CHASING", badges, entry_inf)
                entry_bar_idx, raw_entry_price = idx, bar.open
                break
            if bar.low <= trig:
                entry_bar_idx, raw_entry_price = idx, trig
                break
        elif signal.order_trigger_type == "RANGE" and signal.side == "BUY":
            low_b = signal.claimed_entry_low
            if low_b <= bar.open <= upper_cap:
                entry_bar_idx, raw_entry_price = idx, bar.open
                break
            if bar.open < low_b and bar.high >= low_b:
                entry_bar_idx, raw_entry_price = idx, low_b
                break

    if entry_bar_idx is None or raw_entry_price is None:
        return _empty_single_run("UNTRIGGERED_EXPIRED", badges, entry_inf)

    entry_bar = eligible[entry_bar_idx]
    entry_ts_ist = format_bar_ist(entry_bar)
    entry_dt = parse_ist_datetime(entry_ts_ist)
    verified_entry = apply_slippage(raw_entry_price, signal.side, signal.segment, impact_mult)
    qty, lots, deployed_inr, slot_denom_inr = allocate_position(
        signal, verified_entry, entry_dt.date()
    )
    is_lot_bound = signal.segment not in ("NSE_EQ_INTRADAY", "NSE_EQ_DELIVERY")

    illiquid_vol = entry_bar.volume is not None and (
        entry_bar.volume <= 0 or qty > 0.20 * entry_bar.volume
    )
    illiquid_oi = (
        is_lot_bound
        and entry_bar.open_interest is not None
        and entry_bar.open_interest < (50 * lot_size)
    )
    if illiquid_vol or illiquid_oi:
        badges.append("ILLIQUID_STRIKE_REJECTED")
        return _empty_single_run("ILLIQUID_STRIKE_REJECTED", badges, entry_inf)

    active_targets = list(signal.targets)
    num_targets = max(1, len(active_targets))
    tranche_qtys = split_tranches(qty, lot_size, num_targets, signal.segment)
    entry_slip = round(abs(verified_entry - raw_entry_price) * qty, 2)
    entry_cost = StatutoryCostEngine.compute_leg_cost(
        segment=signal.segment,
        leg_side=signal.side,
        turnover=verified_entry * qty,
        trade_date=entry_dt.date(),
        num_orders=1,
        slippage_inr=entry_slip,
    )
    extra_entry_costs: list[c.StatutoryCostBreakdown] = []
    tranche_open = [True] * num_targets
    tranche_exits: list[c.TrancheExitRecord] = []
    active_sl = signal.stop_loss
    daily_mtm: list[c.DailyMtmPoint] = []
    applied_events: set[int] = set()
    peak_phys_margin = 0.0
    exit_side: Literal["BUY", "SELL"] = "SELL" if signal.side == "BUY" else "BUY"

    for idx in range(entry_bar_idx, len(eligible)):
        bar = eligible[idx]
        b_ist = format_bar_ist(bar)
        b_dt = parse_ist_datetime(b_ist)
        b_date = b_dt.date()

        if signal.segment == "NFO_OPTSTK" and expiry_dt is not None and any(tranche_open):
            d_rem = trading_days_between(b_date, expiry_dt)
            if d_rem <= 4:
                if "STOCK_OPTION_PHYSICAL_DELIVERY_TRAP" not in badges:
                    badges.append("STOCK_OPTION_PHYSICAL_DELIVERY_TRAP")
                    impact_mult = max(impact_mult, 2.0)
                rem_q_now = sum(q for q, o in zip(tranche_qtys, tranche_open) if o)
                spot_ref = (
                    bar.spot_close
                    or signal.underlying_spot_at_signal
                    or signal.option_strike
                    or 0.0
                )
                m_req = compute_stock_option_delivery_margin(
                    d_rem, spot_ref, signal.option_strike or 0.0, signal.option_right, rem_q_now
                )
                peak_phys_margin = max(peak_phys_margin, m_req)
                if m_req > FIXED_SLOT_INR and b_dt.time() >= time(15, 15):
                    _close_tranches(
                        [i for i, o in enumerate(tranche_open) if o],
                        tranche_open, tranche_qtys, tranche_exits, b_ist,
                        "RMS_PHYSICAL_MARGIN_SQUAREOFF", bar.open, signal, verified_entry,
                        exit_side, impact_mult, rms_auto_squareoff=True,
                    )
                    all_ec = StatutoryCostEngine.merge([entry_cost] + extra_entry_costs)
                    _record_eod_mtm(
                        bar, eligible, idx, tranche_open, tranche_qtys, qty, tranche_exits,
                        all_ec, verified_entry, signal, exit_side, daily_mtm, impact_mult,
                    )
                    continue

        if execution_mode == "REALISTIC_FOLLOWER":
            for ev_idx, ev in enumerate(signal.lifecycle_events):
                if ev_idx in applied_events:
                    continue
                ev_dt = parse_ist_datetime(ev.event_ts_ist)
                if ev.action in ("TRAIL_SL_TO_COST", "MODIFY_SL"):
                    if entry_dt <= ev_dt < b_dt:
                        active_sl = verified_entry if ev.action == "TRAIL_SL_TO_COST" else ev.new_sl
                        applied_events.add(ev_idx)
                elif ev.action == "ADD_AVERAGE_LOT":
                    if entry_dt <= ev_dt and b_dt >= ev_dt + timedelta(seconds=lag_sec) and any(tranche_open):
                        add_l = max(1, ev.add_lots)
                        add_q = add_l * lot_size if is_lot_bound else max(1, floor(FIXED_SLOT_INR / bar.open))
                        add_fill = apply_slippage(bar.open, signal.side, signal.segment, impact_mult)
                        add_c = StatutoryCostEngine.compute_leg_cost(
                            segment=signal.segment, leg_side=signal.side, turnover=add_fill * add_q,
                            trade_date=b_date, num_orders=1, slippage_inr=round(abs(add_fill - bar.open) * add_q, 2),
                        )
                        extra_entry_costs.append(add_c)
                        rem_q = sum(q for q, o in zip(tranche_qtys, tranche_open) if o)
                        verified_entry = round((verified_entry * rem_q + add_fill * add_q) / max(1, rem_q + add_q), 4)
                        for t_i, is_o in enumerate(tranche_open):
                            if is_o:
                                tranche_qtys[t_i] += add_q
                                break
                        qty += add_q
                        lots += add_l
                        deployed_inr = round(deployed_inr + add_fill * add_q, 2)
                        slot_denom_inr = max(FIXED_SLOT_INR, deployed_inr)
                        if active_sl is None:
                            badges.append("AVERAGING_DOWN_NO_SL")
                        applied_events.add(ev_idx)
                elif ev.action in ("EXIT_ALL_CMP", "BOOK_PARTIAL", "SAFE_RISKY_FORK_50_50"):
                    if entry_dt <= ev_dt and b_dt >= ev_dt + timedelta(seconds=lag_sec) and any(tranche_open):
                        rem_qty = sum(q for q, o in zip(tranche_qtys, tranche_open) if o)
                        if ev.action == "EXIT_ALL_CMP":
                            _close_tranches(
                                [i for i, o in enumerate(tranche_open) if o],
                                tranche_open, tranche_qtys, tranche_exits, b_ist,
                                "CHANNEL_EXIT_MSG", bar.open, signal, verified_entry, exit_side, impact_mult,
                            )
                        elif ev.action == "BOOK_PARTIAL" and rem_qty > 0:
                            frac = max(0.0, min(1.0, ev.exit_fraction or 0.5))
                            if is_lot_bound and (rem_qty // max(1, lot_size)) >= 2:
                                rem_l = rem_qty // lot_size
                                book_qty = max(1, min(rem_l, round(rem_l * frac))) * lot_size
                            else:
                                book_qty = max(1, min(rem_qty, round(rem_qty * frac)))
                            _close_partial_qty(
                                book_qty, tranche_open, tranche_qtys, tranche_exits, b_ist,
                                "BOOK_PARTIAL_MSG", bar.open, signal, verified_entry, exit_side, impact_mult,
                            )
                        elif ev.action == "SAFE_RISKY_FORK_50_50" and rem_qty > 0:
                            badges.append("SAFE_RISKY_FORK_PENALTY")
                            safe_qty = (
                                ((rem_qty // lot_size) // 2) * lot_size
                                if is_lot_bound and (rem_qty // max(1, lot_size)) >= 2
                                else max(1, rem_qty // 2)
                            )
                            _close_partial_qty(
                                safe_qty, tranche_open, tranche_qtys, tranche_exits, b_ist,
                                "SAFE_FORK_50PCT_EXIT", bar.open, signal, verified_entry, exit_side, impact_mult,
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

        all_ec = StatutoryCostEngine.merge([entry_cost] + extra_entry_costs)
        if not any(tranche_open):
            _record_eod_mtm(
                bar, eligible, idx, tranche_open, tranche_qtys, qty, tranche_exits,
                all_ec, verified_entry, signal, exit_side, daily_mtm, impact_mult,
            )
            continue

        if signal.holding_horizon == "INTRADAY" and b_dt.time() >= time(15, 15):
            _close_tranches(
                [i for i, o in enumerate(tranche_open) if o],
                tranche_open, tranche_qtys, tranche_exits, b_ist,
                "INTRADAY_1515_AUTO_SQUAREOFF", bar.open, signal, verified_entry, exit_side, impact_mult,
            )
            _record_eod_mtm(
                bar, eligible, idx, tranche_open, tranche_qtys, qty, tranche_exits,
                all_ec, verified_entry, signal, exit_side, daily_mtm, impact_mult,
            )
            continue

        if expiry_dt is not None and b_date == expiry_dt and b_dt.time() >= time(15, 29):
            spot = bar.spot_close if bar.spot_close is not None else bar.close
            intrinsic = 0.0
            if signal.option_strike is not None and signal.option_right is not None:
                intrinsic = (
                    max(0.0, spot - signal.option_strike)
                    if signal.option_right == "CE"
                    else max(0.0, signal.option_strike - spot)
                )
                settle_raw = max(intrinsic, 0.05)
            else:
                settle_raw = bar.close
            if intrinsic == 0.0 and is_option:
                badges.append("OTM_EXPIRY_WIPEOUT")
            is_itm_idx = intrinsic > 0.05 and signal.segment in ("NFO_OPTIDX", "BFO_OPTIDX") and signal.side == "BUY"
            is_itm_stk = intrinsic > 0.05 and signal.segment == "NFO_OPTSTK" and signal.side == "BUY"
            _close_tranches(
                [i for i, o in enumerate(tranche_open) if o],
                tranche_open, tranche_qtys, tranche_exits, b_ist,
                "EXPIRY_1529_FORCED_SETTLEMENT", settle_raw, signal, verified_entry, exit_side, impact_mult,
                no_slippage=(intrinsic == 0.0 or is_itm_idx),
                is_expiry_itm_exercise=is_itm_idx,
                rms_auto_squareoff=is_itm_stk,
            )
            _record_eod_mtm(
                bar, eligible, idx, tranche_open, tranche_qtys, qty, tranche_exits,
                all_ec, verified_entry, signal, exit_side, daily_mtm, impact_mult,
            )
            continue

        if execution_mode == "TOOK_TIP_AND_FORGOT":
            _record_eod_mtm(
                bar, eligible, idx, tranche_open, tranche_qtys, qty, tranche_exits,
                all_ec, verified_entry, signal, exit_side, daily_mtm, impact_mult,
            )
            continue

        sl_hit = False
        if active_sl is not None:
            sl_hit = (bar.low <= active_sl) if signal.side == "BUY" else (bar.high >= active_sl)
            if sl_hit and b_date > entry_dt.date():
                if (signal.side == "BUY" and bar.open < active_sl) or (
                    signal.side == "SELL" and bar.open > active_sl
                ):
                    badges.append("BTST_GAP_THROUGH_SL")

        hit_targets = [
            t_idx
            for t_idx, is_o in enumerate(tranche_open)
            if is_o
            and t_idx < len(active_targets)
            and ((bar.high >= active_targets[t_idx]) if signal.side == "BUY" else (bar.low <= active_targets[t_idx]))
        ]

        if sl_hit and hit_targets and active_sl is not None:
            t_first: list[int] = []
            if bar.one_sec_prices:
                for p_sec in bar.one_sec_prices:
                    if (signal.side == "BUY" and p_sec <= active_sl) or (
                        signal.side == "SELL" and p_sec >= active_sl
                    ):
                        break
                    for t_idx in hit_targets:
                        tgt = active_targets[t_idx]
                        if t_idx not in t_first and (
                            (signal.side == "BUY" and p_sec >= tgt) or (signal.side == "SELL" and p_sec <= tgt)
                        ):
                            t_first.append(t_idx)
            for t_idx in t_first:
                _close_tranches(
                    [t_idx], tranche_open, tranche_qtys, tranche_exits, b_ist,
                    f"T{t_idx + 1}_HIT", active_targets[t_idx], signal, verified_entry, exit_side, impact_mult,
                )
            rem_o = [i for i, o in enumerate(tranche_open) if o]
            if rem_o:
                sl_raw = (
                    active_sl if idx == entry_bar_idx
                    else (min(bar.open, active_sl) if signal.side == "BUY" else max(bar.open, active_sl))
                )
                _close_tranches(
                    rem_o, tranche_open, tranche_qtys, tranche_exits, b_ist,
                    "SL_HIT", sl_raw, signal, verified_entry, exit_side, impact_mult,
                )
        elif sl_hit and active_sl is not None:
            rem_o = [i for i, o in enumerate(tranche_open) if o]
            sl_raw = (
                active_sl if idx == entry_bar_idx
                else (min(bar.open, active_sl) if signal.side == "BUY" else max(bar.open, active_sl))
            )
            _close_tranches(
                rem_o, tranche_open, tranche_qtys, tranche_exits, b_ist,
                "SL_HIT", sl_raw, signal, verified_entry, exit_side, impact_mult,
            )
        elif hit_targets:
            for t_idx in hit_targets:
                tgt = active_targets[t_idx]
                tgt_raw = (
                    tgt if idx == entry_bar_idx
                    else (max(bar.open, tgt) if signal.side == "BUY" else min(bar.open, tgt))
                )
                _close_tranches(
                    [t_idx], tranche_open, tranche_qtys, tranche_exits, b_ist,
                    f"T{t_idx + 1}_HIT", tgt_raw, signal, verified_entry, exit_side, impact_mult,
                )

        _record_eod_mtm(
            bar, eligible, idx, tranche_open, tranche_qtys, qty, tranche_exits,
            all_ec, verified_entry, signal, exit_side, daily_mtm, impact_mult,
        )

    status: c.ExecutionStatus = "OPEN_MTM" if any(tranche_open) else "CLOSED"
    realized_gross = round(sum(t.gross_pnl_inr for t in tranche_exits), 2)
    all_costs = [entry_cost] + extra_entry_costs + [t.exit_cost for t in tranche_exits]
    unrealized_gross = 0.0
    if status == "OPEN_MTM":
        last_bar = eligible[-1]
        rem_qty = sum(q for q, o in zip(tranche_qtys, tranche_open) if o)
        mtm_exit = apply_slippage(last_bar.close, exit_side, signal.segment, impact_mult)
        mtm_slip = round(abs(last_bar.close - mtm_exit) * rem_qty, 2)
        sign = 1.0 if signal.side == "BUY" else -1.0
        unrealized_gross = round(sign * (mtm_exit - verified_entry) * rem_qty, 2)
        all_costs.append(
            StatutoryCostEngine.compute_leg_cost(
                segment=signal.segment,
                leg_side=exit_side,
                turnover=mtm_exit * rem_qty,
                trade_date=parse_ist_datetime(last_bar.bar_ts_ist).date(),
                num_orders=1,
                slippage_inr=mtm_slip,
            )
        )

    merged_cost = StatutoryCostEngine.merge(all_costs)
    total_gross = round(realized_gross + unrealized_gross, 2)
    net_pnl = round(total_gross - merged_cost.total_cost_inr, 2)
    if daily_mtm:
        daily_mtm[-1] = daily_mtm[-1].model_copy(
            update={"cumulative_net_equity_contribution_inr": net_pnl}
        )

    final_exit_ts = tranche_exits[-1].exit_ts_ist if status == "CLOSED" and tranche_exits else None
    exit_fill_inr: float | None = None
    if status == "CLOSED" and tranche_exits:
        tot_ex_q = sum(t.quantity for t in tranche_exits)
        if tot_ex_q > 0:
            exit_fill_inr = round(
                sum(t.slipped_exit_price * t.quantity for t in tranche_exits) / tot_ex_q, 2
            )

    return SingleRunResult(
        execution_status=status,
        entry_fill_ts_ist=entry_ts_ist,
        final_exit_ts_ist=final_exit_ts,
        verified_entry_fill_inr=verified_entry,
        verified_exit_fill_inr=exit_fill_inr,
        quantity=qty,
        lots=lots,
        deployed_capital_inr=deployed_inr,
        effective_slot_denom_inr=slot_denom_inr,
        gross_pnl_inr=total_gross,
        cost_breakdown=merged_cost,
        net_pnl_inr=net_pnl,
        tranche_exits=tranche_exits,
        daily_mtm_curve=daily_mtm,
        danger_badges=list(dict.fromkeys(badges)),
        physical_delivery_margin_required_inr=round(peak_phys_margin, 2),
        entry_price_inflation_inr=entry_inf,
    )
