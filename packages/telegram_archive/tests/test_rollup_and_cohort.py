"""TDD & formal verification tests for <= 12 KiB rollups, segment tree, DISPUTED_PARSE, and O(K) 3-line carry."""

from __future__ import annotations

import pytest

from truepnl_contracts import StatutoryCostBreakdown, TradeLedgerRecord, LagExecutionOutcome
from truepnl_telegram import (
    DailyLedgerDelta,
    MAX_ROLLUP_BYTES,
    MaterializedEquityIndex,
    SimulatedThreeLineTrade,
    SqliteAppendOnlyStore,
    capture_3line_cohort_snapshot,
    evaluate_since_joined_3line_o_k,
    serialize_rollup_compact,
)


def _brute_force_window_oracle(
    base_capital_inr: float,
    daily_deltas: list[DailyLedgerDelta],
    start_day_idx: int,
    end_day_idx: int,
) -> dict[str, float | int]:
    sub = daily_deltas[start_day_idx - 1 : end_day_idx]
    c_denom = max(
        base_capital_inr,
        max((d.daily_peak_open_cap_inr for d in sub), default=base_capital_inr),
    )
    curve = [c_denom]
    gross = 0.0
    costs = 0.0
    trades = 0
    wins = 0
    for d in sub:
        net = d.gross_pnl_inr - d.costs_inr
        gross += d.gross_pnl_inr
        costs += d.costs_inr
        trades += d.trades_closed
        wins += d.winning_trades
        curve.append(curve[-1] + net)

    mdd_inr = 0.0
    mdd_pct = 0.0
    for i in range(len(curve)):
        for j in range(i, len(curve)):
            drop = curve[i] - curve[j]
            if drop > mdd_inr:
                mdd_inr = drop
            if curve[i] > 0.0:
                pct = (drop / curve[i]) * 100.0
                if pct > mdd_pct:
                    mdd_pct = pct

    net_pnl = gross - costs
    return {
        "c_denom_inr": round(c_denom, 4),
        "gross_pnl_inr": round(gross, 4),
        "costs_inr": round(costs, 4),
        "net_pnl_inr": round(net_pnl, 4),
        "simple_return_pct": round((net_pnl / c_denom) * 100.0, 4),
        "trades_closed": trades,
        "win_rate_pct": round((wins / trades) * 100.0, 4) if trades > 0 else 0.0,
        "max_drawdown_inr": round(mdd_inr, 4),
        "max_drawdown_pct": round(mdd_pct, 4),
    }


def test_4095_windows_segment_tree_and_12kib_compact_rollup_budget() -> None:
    base_capital = 100_000.0
    deltas: list[DailyLedgerDelta] = []
    for day in range(1, 91):
        peak_cap = 156_780.0 if day in (42, 43) else 80_000.0
        if day == 2:
            deltas.append(
                DailyLedgerDelta(f"2026-D{day:03d}", -17_500.0, 500.0, 5, 0, peak_cap)
            )
        elif day in (3, 4, 5):
            deltas.append(
                DailyLedgerDelta(f"2026-D{day:03d}", 22_400.0, 400.0, 4, 4, peak_cap)
            )
        elif day == 6:
            deltas.append(
                DailyLedgerDelta(f"2026-D{day:03d}", -19_500.0, 500.0, 4, 0, peak_cap)
            )
        elif day % 7 in (0, 6):
            deltas.append(DailyLedgerDelta(f"2026-D{day:03d}", 0.0, 0.0, 0, 0, 0.0))
        elif day % 5 == 0:
            deltas.append(
                DailyLedgerDelta(f"2026-D{day:03d}", -4200.0, 480.0, 4, 0, peak_cap)
            )
        elif day % 3 == 0:
            deltas.append(
                DailyLedgerDelta(f"2026-D{day:03d}", -1500.0, 320.0, 3, 1, peak_cap)
            )
        else:
            deltas.append(
                DailyLedgerDelta(f"2026-D{day:03d}", 2650.0, 290.0, 3, 2, peak_cap)
            )

    eq_index = MaterializedEquityIndex(base_capital, deltas)

    windows_checked = 0
    for start_d in range(1, 91):
        for end_d in range(start_d, 91):
            assert eq_index.query_window_metrics(
                start_d, end_d
            ) == _brute_force_window_oracle(base_capital, deltas, start_d, end_d)
            windows_checked += 1
    assert windows_checked == 4095

    # Build 90-day 3-line + ₹1,00,000 Simulator + 5-Badge Scorecard rollup
    cum_claimed = [0.0]
    cum_realistic_gross = [0.0]
    cum_realistic_costs = [0.0]
    cum_realistic_net = [0.0]
    cum_forgot_net = [0.0]
    for day in range(1, 91):
        if day % 7 in (0, 6):
            d_claim, d_rgross, d_rcost, d_forgot = 0.0, 0.0, 0.0, 0.0
        elif day % 5 == 0:
            d_claim, d_rgross, d_rcost, d_forgot = 450.0, -2400.0, 460.0, -3950.0
        else:
            d_claim, d_rgross, d_rcost, d_forgot = 920.0, 410.0, 340.0, -180.0
        cum_claimed.append(round(cum_claimed[-1] + d_claim, 2))
        cum_realistic_gross.append(round(cum_realistic_gross[-1] + d_rgross, 2))
        cum_realistic_costs.append(round(cum_realistic_costs[-1] + d_rcost, 2))
        cum_realistic_net.append(
            round(cum_realistic_net[-1] + (d_rgross - d_rcost), 2)
        )
        cum_forgot_net.append(round(cum_forgot_net[-1] + d_forgot, 2))

    starting_100k = 100_000.0
    claimed_end = round(starting_100k + cum_claimed[-1], 2)
    realistic_end = round(starting_100k + cum_realistic_net[-1], 2)
    forgot_end = round(starting_100k + cum_forgot_net[-1], 2)
    lag_slip_loss = round(cum_claimed[-1] - cum_realistic_gross[-1], 2)
    brok_tax_burn = round(cum_realistic_costs[-1], 2)
    missed_exit_theta_loss = round(realistic_end - forgot_end, 2)

    unified_90d_rollup_doc = {
        "window_id": "90d",
        "dates": eq_index.dates,
        "c_denom_inr": 100_000.0,
        "daily_peak_open_cap": eq_index.daily_peak_open_cap,
        "line1_claimed_cum_pnl": cum_claimed,
        "line2_realistic_60s_cum_net_pnl": cum_realistic_net,
        "line3_took_and_forgot_1515_cum_net_pnl": cum_forgot_net,
        "cum_realistic_costs": cum_realistic_costs,
        "cum_trades": eq_index.cum_trades,
        "cum_wins": eq_index.cum_wins,
        "suffix_mdd_inr": eq_index.suffix_mdd_inr,
        "lag_sensitivity_net_pnl_inr": {
            "t_plus_30s": round(cum_realistic_net[-1] + 4_120.0, 2),
            "t_plus_60s": cum_realistic_net[-1],
            "t_plus_180s": round(cum_realistic_net[-1] - 6_840.0, 2),
        },
        "rupee_simulator_100k": {
            "starting_inr": starting_100k,
            "claimed_ending_inr": claimed_end,
            "realistic_60s_ending_inr": realistic_end,
            "took_and_forgot_ending_inr": forgot_end,
            "lag_and_slippage_loss_inr": lag_slip_loss,
            "brokerage_and_statutory_tax_burn_inr": brok_tax_burn,
            "missed_chat_exit_and_theta_loss_inr": missed_exit_theta_loss,
        },
        "forensic_scorecard": {
            "badge_1_edit_delete_rate_pct": 18.42,
            "badge_2_fake_price_mismatch": {
                "fake_price_pct": 24.10,
                "mean_entry_inflation_inr": 11.40,
            },
            "badge_3_no_sl_hero_zero_ratio_pct": 41.50,
            "badge_4_brokerage_burn_index": {
                "tax_and_brokerage_burn_pct_of_100k": round(
                    (brok_tax_burn / starting_100k) * 100.0, 2
                ),
                "calls_per_trading_day": 6.4,
                "has_affiliate_demat_link": True,
            },
            "badge_5_scam_and_impersonation_flags": {
                "apk_count": 0,
                "private_upi_count": 2,
                "vip_paywall_domains": [
                    "cosmofeed.com",
                    "rigi.club",
                    "tagmango.com",
                    "superprofile.bio",
                    "rpy.club",
                ],
                "sebi_status": "SEBI_IMPERSONATION_MISMATCH",
            },
            "unparsed_media_call_rate_pct": 66.67,
        },
        "options_danger_counts": {
            "stock_option_physical_trap_count": 3,
            "btst_gap_sl_count": 5,
            "otm_expiry_wipeout_count": 9,
            "missing_expiry_quarantine_count": 4,
            "disqualified_forwarded_count": 7,
            "averaging_down_no_sl_count": 6,
            "illiquid_strike_rejected_count": 2,
        },
    }

    compact_bytes = serialize_rollup_compact(unified_90d_rollup_doc)
    assert len(compact_bytes) <= MAX_ROLLUP_BYTES == 12_288

    store = SqliteAppendOnlyStore(":memory:")
    saved_size = store.save_rollup("tg_1987654321", "90d", unified_90d_rollup_doc)
    assert saved_size == len(compact_bytes) <= 12_288
    assert store.get_rollup("tg_1987654321", "90d") == unified_90d_rollup_doc

    # Oversized > 12 KiB payload must raise ValueError
    with pytest.raises(ValueError, match="12288"):
        serialize_rollup_compact({"bloat": "x" * 13_000})


def test_o_k_three_line_since_user_joined_carry_snapshot_isolation() -> None:
    t_day29_1015 = 1_740_000_000_000
    t_day31_0920 = 1_740_169_200_000
    t_day31_0930 = 1_740_169_800_000
    t_day31_1005 = 1_740_171_900_000
    t_day31_1050 = 1_740_174_600_000
    t_join_1142 = 1_740_177_720_000
    t_day31_1215 = 1_740_179_700_000
    t_day31_1310 = 1_740_183_000_000
    t_day31_1420 = 1_740_187_200_000
    t_day31_1440 = 1_740_188_400_000
    t_day31_1505 = 1_740_189_900_000
    t_day33_1530 = 1_740_364_200_000

    trades = [
        SimulatedThreeLineTrade(
            trade_id="trd_tg_1987654321_1001_v1",
            signal_ts_ms=t_day29_1015,
            mtm_3line_timeline={
                t_day29_1015: (0.0, -40.0, -40.0),
                t_join_1142 - 60_000: (2500.0, 1800.0, 1800.0),
                t_day31_1505: (4100.0, 3200.0, 3200.0),
                t_day33_1530: (7800.0, 6400.0, 5100.0),
            },
        ),
        SimulatedThreeLineTrade(
            trade_id="trd_tg_1987654321_1002_v1",
            signal_ts_ms=t_day31_0920,
            mtm_3line_timeline={
                t_day31_0920: (0.0, -50.0, -50.0),
                t_day31_1005: (3800.0, 3100.0, 1900.0),
            },
        ),
        SimulatedThreeLineTrade(
            trade_id="trd_tg_1987654321_1003_v1",
            signal_ts_ms=t_day31_0930,
            mtm_3line_timeline={
                t_day31_0930: (0.0, -50.0, -50.0),
                t_join_1142 - 30_000: (1400.0, 900.0, 900.0),
                t_day31_1420: (6000.0, 5000.0, -1100.0),
            },
        ),
        SimulatedThreeLineTrade(
            trade_id="trd_tg_1987654321_1004_v1",
            signal_ts_ms=t_day31_1050,
            mtm_3line_timeline={
                t_day31_1050: (0.0, 0.0, 0.0),
                t_day31_1215: (100.0, -60.0, -60.0),
                t_day31_1440: (2900.0, 2200.0, 1400.0),
            },
        ),
        SimulatedThreeLineTrade(
            trade_id="trd_tg_1987654321_1005_v1",
            signal_ts_ms=t_day31_1310,
            mtm_3line_timeline={
                t_day31_1310: (0.0, -55.0, -55.0),
                t_day31_1505: (1950.0, -1200.0, -2380.0),
            },
        ),
    ]

    link_rec = capture_3line_cohort_snapshot(
        user_id="usr_local_1",
        channel_id="tg_1987654321",
        joined_at_ist="2026-03-15T11:42:00+05:30",
        joined_at_ms=t_join_1142,
        join_seq_no=12,
        all_trades=trades,
    )
    # Exactly K=3 active/pending pre-join trades; closed morning trade excluded from map!
    assert set(link_rec.pre_join_open_3line_by_trade.keys()) == {
        "trd_tg_1987654321_1001_v1",
        "trd_tg_1987654321_1003_v1",
        "trd_tg_1987654321_1004_v1",
    }

    carry_lookup = {
        t.trade_id: t
        for t in trades
        if t.trade_id in link_rec.pre_join_open_3line_by_trade
    }

    for eval_ts in (t_day31_1505, t_day33_1530):
        channel_cum_3line_now = (
            sum(t.value_3line_at(eval_ts)[0] for t in trades),
            sum(t.value_3line_at(eval_ts)[1] for t in trades),
            sum(t.value_3line_at(eval_ts)[2] for t in trades),
        )
        carry_values_now = {
            tid: t.value_3line_at(eval_ts) for tid, t in carry_lookup.items()
        }
        fast_3line = evaluate_since_joined_3line_o_k(
            channel_cum_3line_now=channel_cum_3line_now,
            link_record=link_rec,
            carry_trade_values_now=carry_values_now,
        )
        oracle_3line = tuple(
            round(
                sum(
                    t.value_3line_at(eval_ts)[line_idx]
                    for t in trades
                    if t.signal_ts_ms >= t_join_1142
                ),
                4,
            )
            for line_idx in range(3)
        )
        assert fast_3line == oracle_3line == (1950.0, -1200.0, -2380.0)


def test_non_destructive_disputed_parse_annotation_preserves_pnl() -> None:
    store = SqliteAppendOnlyStore(":memory:")
    zero_cost = StatutoryCostBreakdown(regime_id="POST_APR2026")
    lag60 = LagExecutionOutcome(
        lag_sec=60,
        execution_status="CLOSED",
        cost_breakdown=zero_cost,
        net_pnl_inr=-1420.50,
    )
    trade = TradeLedgerRecord(
        trade_id="trd_tg_1987654321_1001_v1",
        signal_id="1001_v1",
        channel_id="tg_1987654321",
        source_event_ids=["1001_MESSAGE_CREATED_0"],
        verification_tier="LIVE_STREAM_VERIFIED",
        instrument_key="NSE_FO|NIFTY|2026-03-31|24500|CE",
        instrument_display="NIFTY 31MAR 24500 CE",
        segment="NFO_OPTIDX",
        signal_ts_ist="2026-03-31T10:15:00+05:30",
        closed_ts_ist="2026-03-31T15:15:00+05:30",
        embargo_until_ist="2026-03-31T15:45:00+05:30",
        execution_status="CLOSED",
        claimed_entry_inr=140.0,
        claimed_pnl_inr=520.0,
        stop_loss_defined=True,
        realistic_by_lag_sec={60: lag60},
        forgot_1515_cost_breakdown=zero_cost,
        forgot_1515_net_pnl_inr=-2100.0,
    )
    store.save_trades("tg_1987654321", [trade])

    resp = store.append_dispute_note(
        channel_id="tg_1987654321",
        trade_id="trd_tg_1987654321_1001_v1",
        note="Channel admin states 140 was spot reference rather than option premium.",
        created_at_ist="2026-04-06T11:30:00+05:30",
    )
    assert resp.dispute_recorded is True
    assert resp.preserved_realistic_net_pnl_inr == -1420.50

    reloaded = store.get_trade("tg_1987654321", "trd_tg_1987654321_1001_v1")
    assert reloaded is not None
    assert reloaded.is_disputed_parse is True
    assert len(reloaded.dispute_notes) == 1
    # Original v0 net P&L is preserved 100% unchanged!
    assert reloaded.realistic_by_lag_sec[60].net_pnl_inr == -1420.50
