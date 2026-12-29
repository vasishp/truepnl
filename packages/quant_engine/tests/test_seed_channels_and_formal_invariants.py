from __future__ import annotations

import pytest

import truepnl_contracts as c
from truepnl_quant.market_provider import parse_ist_datetime
from truepnl_quant.testing_helpers import (
    simulate_seed_channel_ledger as _simulate_seed_channel_ledger,
)
from truepnl_quant.window_slicer import (
    ConservationInvariantError,
    WindowSlicer,
    verify_rupee_conservation_invariant,
    verify_since_joined_isolation_invariant,
)

ALL_WINDOWS: tuple[c.WindowKey, ...] = (
    "7d",
    "30d",
    "90d",
    "Q1",
    "Q2",
    "last_100_trades",
    "since_joined",
)
ALL_LAGS: tuple[c.ReactionLagSec, ...] = (30, 60, 180)


def test_seeded_channels_relational_and_embargo_invariants() -> None:
    # 1. tg_1987654321 ("Nifty Jackpot King VIP")
    for clk in ("2026-04-06T11:30:00+05:30", "2026-04-06T16:00:00+05:30"):
        j_ledger = _simulate_seed_channel_ledger("tg_1987654321", clk)
        slc_90 = WindowSlicer.slice_window(j_ledger, window="90d", eval_clock_ist=clk)
        sim = slc_90.rupee_simulator_100k
        assert sim.claimed_ending_inr > 120_000.0
        assert 100_000.0 > sim.realistic_60s_ending_inr > sim.took_and_forgot_1515_ending_inr

        union_badges = {b for r in j_ledger for b in r.danger_badges}
        for req in c.DANGER_BADGE_CODES:
            assert req in union_badges, f"Expected badge {req} on tg_1987654321"

    # 2. tg_1845120987 ("Alpha Quant Index Desk")
    for clk in ("2026-04-06T11:30:00+05:30", "2026-04-06T16:00:00+05:30"):
        a_ledger = _simulate_seed_channel_ledger("tg_1845120987", clk)
        slc_90 = WindowSlicer.slice_window(a_ledger, window="90d", eval_clock_ist=clk)
        sim = slc_90.rupee_simulator_100k
        assert (
            sim.claimed_ending_inr
            > sim.realistic_60s_ending_inr
            > sim.took_and_forgot_1515_ending_inr
            > 100_000.0
        )

    # 3. tg_1770043210 ("Institutional QIB Block Pool") at 11:30 IST vs 16:00 IST
    q_1130 = _simulate_seed_channel_ledger("tg_1770043210", "2026-04-06T11:30:00+05:30")
    embargoed_1130 = [
        r
        for r in q_1130
        if parse_ist_datetime("2026-04-06T11:30:00+05:30")
        < parse_ist_datetime(r.embargo_until_ist)
    ]
    assert len(embargoed_1130) == 1
    assert embargoed_1130[0].execution_status == "OPEN_MTM"
    assert embargoed_1130[0].embargo_until_ist == "9999-12-31T15:45:00+05:30"

    q_1600 = _simulate_seed_channel_ledger("tg_1770043210", "2026-04-06T16:00:00+05:30")
    embargoed_1600 = [
        r
        for r in q_1600
        if parse_ist_datetime("2026-04-06T16:00:00+05:30")
        < parse_ist_datetime(r.embargo_until_ist)
    ]
    assert len(embargoed_1600) == 0
    assert all(r.execution_status == "CLOSED" for r in q_1600)


def test_formal_invariant_1_and_2_across_all_channels_windows_lags_and_filters() -> None:
    for cid in ("tg_1987654321", "tg_1845120987", "tg_1770043210"):
        for clk in ("2026-04-06T11:30:00+05:30", "2026-04-06T16:00:00+05:30"):
            ledger = _simulate_seed_channel_ledger(cid, clk)
            for w in ALL_WINDOWS:
                for lag in ALL_LAGS:
                    for ex_no_sl in (False, True):
                        slc = WindowSlicer.slice_window(
                            ledger,
                            window=w,
                            eval_clock_ist=clk,
                            selected_lag_sec=lag,
                            exclude_no_sl=ex_no_sl,
                            joined_at_ist=c.DEFAULT_DEMO_JOINED_AT_IST,
                        )
                        verify_rupee_conservation_invariant(slc.rupee_simulator_100k)
                        if w == "since_joined":
                            verify_since_joined_isolation_invariant(
                                ledger,
                                slc,
                                joined_at_ist=c.DEFAULT_DEMO_JOINED_AT_IST,
                                eval_clock_ist=clk,
                                selected_lag_sec=lag,
                                exclude_no_sl=ex_no_sl,
                            )


def test_negative_mutations_provably_fail_formal_verifiers() -> None:
    clk = "2026-04-06T11:30:00+05:30"
    ledger = _simulate_seed_channel_ledger("tg_1987654321", clk)
    slc = WindowSlicer.slice_window(
        ledger,
        window="since_joined",
        eval_clock_ist=clk,
        selected_lag_sec=60,
        exclude_no_sl=False,
        joined_at_ist=c.DEFAULT_DEMO_JOINED_AT_IST,
    )

    # Mutation 1A: Drift +INR 5.00 in selected_realistic_ending_inr breaks Invariant 1
    mut_sim_1 = slc.rupee_simulator_100k.model_copy(
        update={
            "selected_realistic_ending_inr": round(
                slc.rupee_simulator_100k.selected_realistic_ending_inr + 5.0, 2
            )
        }
    )
    with pytest.raises(ConservationInvariantError):
        verify_rupee_conservation_invariant(mut_sim_1)

    # Mutation 1B: Drift +INR 2.00 in took_and_forgot_1515_ending_inr breaks Invariant 1
    mut_sim_2 = slc.rupee_simulator_100k.model_copy(
        update={
            "took_and_forgot_1515_ending_inr": round(
                slc.rupee_simulator_100k.took_and_forgot_1515_ending_inr + 2.0, 2
            )
        }
    )
    with pytest.raises(ConservationInvariantError):
        verify_rupee_conservation_invariant(mut_sim_2)

    # Mutation 2A: Leaking pre-join carry trade (1002_v1, 2026-03-13 -> 2026-03-17) into filtered_trades
    pre_join_carry = [
        r
        for r in ledger
        if parse_ist_datetime(r.signal_ts_ist)
        < parse_ist_datetime(c.DEFAULT_DEMO_JOINED_AT_IST)
        and r.closed_ts_ist is not None
        and parse_ist_datetime(r.closed_ts_ist)
        > parse_ist_datetime(c.DEFAULT_DEMO_JOINED_AT_IST)
    ]
    assert len(pre_join_carry) >= 1
    mut_slc_trades = slc.model_copy(
        update={"filtered_trades": [pre_join_carry[0], *slc.filtered_trades]}
    )
    with pytest.raises(ConservationInvariantError):
        verify_since_joined_isolation_invariant(
            ledger,
            mut_slc_trades,
            joined_at_ist=c.DEFAULT_DEMO_JOINED_AT_IST,
            eval_clock_ist=clk,
            selected_lag_sec=60,
            exclude_no_sl=False,
        )

    # Mutation 2B: Contaminating since_joined P&L balance with pre-join carry trade P&L
    leaked_pnl = pre_join_carry[0].realistic_by_lag_sec[60].net_pnl_inr
    assert abs(leaked_pnl) > 100.0
    contaminated_sim = slc.rupee_simulator_100k.model_copy(
        update={
            "realistic_60s_ending_inr": round(
                slc.rupee_simulator_100k.realistic_60s_ending_inr + leaked_pnl, 2
            ),
            "selected_realistic_ending_inr": round(
                slc.rupee_simulator_100k.selected_realistic_ending_inr + leaked_pnl, 2
            ),
        }
    )
    mut_slc_pnl = slc.model_copy(update={"rupee_simulator_100k": contaminated_sim})
    with pytest.raises(ConservationInvariantError):
        verify_since_joined_isolation_invariant(
            ledger,
            mut_slc_pnl,
            joined_at_ist=c.DEFAULT_DEMO_JOINED_AT_IST,
            eval_clock_ist=clk,
            selected_lag_sec=60,
            exclude_no_sl=False,
        )
