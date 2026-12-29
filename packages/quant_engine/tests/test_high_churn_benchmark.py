from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
import time

import truepnl_contracts as c
from truepnl_quant.execution_engine import QuantExecutionEngine
from truepnl_quant.testing_helpers import (
    make_bar as _bar,
    make_signal as _sig,
    simulate_seed_channel_ledger as _simulate_seed_channel_ledger,
)
from truepnl_quant.window_slicer import (
    WindowSlicer,
    build_audited_trade_row,
    verify_rupee_conservation_invariant,
)


def test_dec05_exclude_no_sl_keeps_forensic_badges_unfiltered() -> None:
    clk = "2026-04-06T11:30:00+05:30"
    ledger = _simulate_seed_channel_ledger("tg_1987654321", clk)
    default_slice = WindowSlicer.slice_window(
        ledger, window="90d", eval_clock_ist=clk, exclude_no_sl=False
    )
    strict_slice = WindowSlicer.slice_window(
        ledger, window="90d", eval_clock_ist=clk, exclude_no_sl=True
    )
    assert len(strict_slice.filtered_trades) < len(default_slice.filtered_trades)
    assert all(r.stop_loss_defined for r in strict_slice.filtered_trades)
    # DEC-05: Forensic badges and danger_counts stay unfiltered
    assert strict_slice.forensic_2_fake_price == default_slice.forensic_2_fake_price
    assert strict_slice.forensic_4_brokerage_burn == default_slice.forensic_4_brokerage_burn
    assert strict_slice.danger_counts == default_slice.danger_counts


def test_empty_seed_channel_and_embargo_trade_row_projection() -> None:
    empty_ledger = _simulate_seed_channel_ledger(
        "tg_1600000001", "2026-04-06T11:30:00+05:30"
    )
    assert empty_ledger == []
    empty_slice = WindowSlicer.slice_window(
        empty_ledger, window="90d", eval_clock_ist="2026-04-06T11:30:00+05:30"
    )
    assert empty_slice.rupee_simulator_100k.claimed_ending_inr == 100_000.0
    assert empty_slice.rupee_simulator_100k.realistic_60s_ending_inr == 100_000.0
    assert empty_slice.rupee_simulator_100k.took_and_forgot_1515_ending_inr == 100_000.0
    assert empty_slice.series == []

    # Check 15:35 IST post-close pre-embargo redaction via build_audited_trade_row
    q_1535 = _simulate_seed_channel_ledger("tg_1770043210", "2026-04-06T15:35:00+05:30")
    rows_1535 = [
        build_audited_trade_row(r, eval_clock_ist="2026-04-06T15:35:00+05:30") for r in q_1535
    ]
    emb_rows = [r for r in rows_1535 if r.kind == "EMBARGOED_INTRADAY_TRADE"]
    settled_rows = [r for r in rows_1535 if r.kind == "SETTLED_INSPECTABLE_TRADE"]
    assert len(emb_rows) == 1
    assert len(settled_rows) >= 1
    for r in rows_1535:
        c.validate_audited_trade_row(r.model_dump())


def test_short_sell_and_divergent_forgot_q1_q2_carry_reconciliation() -> None:
    # 1. Positional trade where Realistic hits T1 in Q1 (Mar 30), while Forgot holds to Q2 expiry (Apr 2)
    inst_div = "BSE_FO|SENSEX|2026-04-02|80000|CE"
    sig_div = _sig(
        1401,
        "2026-03-30T10:00:00",
        segment="BFO_OPTIDX",
        underlying="SENSEX",
        inst=inst_div,
        display="SENSEX 02APR 80000 CE",
        low=200.0,
        sl=120.0,
        targets=[240.0],
        horizon="POSITIONAL",
        expiry="2026-04-02",
        strike=80000.0,
    )
    bars_div = [
        _bar("2026-03-30T10:01:00", 200.0, 245.0, 198.0, 220.0, inst=inst_div),
        _bar("2026-03-30T15:29:00", 215.0, 218.0, 210.0, 212.0, inst=inst_div),
        _bar("2026-03-31T15:29:00", 160.0, 165.0, 155.0, 158.0, inst=inst_div),
        _bar("2026-04-02T15:29:00", 0.20, 0.25, 0.05, 0.05, inst=inst_div, spot=79500.0),
    ]
    rec_div = QuantExecutionEngine.simulate_trade(sig_div, bars_div)

    # 2. Short futures trade bridging Q1 -> Q2
    inst_fut = "NSE_FO|NIFTY|2026-04-28|FUT"
    sig_short = _sig(
        1402,
        "2026-03-30T11:00:00",
        segment="NFO_FUT",
        underlying="NIFTY",
        inst=inst_fut,
        display="NIFTY APR FUT",
        side="SELL",
        low=24500.0,
        sl=24800.0,
        targets=[24100.0],
        horizon="POSITIONAL",
        expiry="2026-04-28",
        strike=None,
        right=None,
    )
    bars_short = [
        _bar("2026-03-30T11:01:00", 24500.0, 24520.0, 24400.0, 24420.0, inst=inst_fut),
        _bar("2026-03-31T15:29:00", 24350.0, 24360.0, 24320.0, 24340.0, inst=inst_fut),
        _bar("2026-04-02T10:15:00", 24200.0, 24210.0, 24080.0, 24090.0, inst=inst_fut),
        _bar("2026-04-02T15:29:00", 24150.0, 24160.0, 24120.0, 24140.0, inst=inst_fut),
    ]
    rec_short = QuantExecutionEngine.simulate_trade(sig_short, bars_short)

    ledger = [rec_div, rec_short]
    clk = "2026-04-06T16:00:00+05:30"
    s_q1 = WindowSlicer.slice_window(ledger, window="Q1", eval_clock_ist=clk)
    s_q2 = WindowSlicer.slice_window(ledger, window="Q2", eval_clock_ist=clk)
    s_90 = WindowSlicer.slice_window(ledger, window="90d", eval_clock_ist=clk)

    verify_rupee_conservation_invariant(s_q1.rupee_simulator_100k)
    verify_rupee_conservation_invariant(s_q2.rupee_simulator_100k)
    verify_rupee_conservation_invariant(s_90.rupee_simulator_100k)

    # Unscaled Forgot 15:15 rupee P&L across Q1 + Q2 telescopes to full 90d Forgot 15:15 P&L
    f_q1_unscaled = (
        s_q1.rupee_simulator_100k.took_and_forgot_1515_ending_inr - 100_000.0
    ) * (s_q1.rupee_simulator_100k.effective_capital_denom_inr / 100_000.0)
    f_q2_unscaled = (
        s_q2.rupee_simulator_100k.took_and_forgot_1515_ending_inr - 100_000.0
    ) * (s_q2.rupee_simulator_100k.effective_capital_denom_inr / 100_000.0)
    f_90_unscaled = (
        s_90.rupee_simulator_100k.took_and_forgot_1515_ending_inr - 100_000.0
    ) * (s_90.rupee_simulator_100k.effective_capital_denom_inr / 100_000.0)
    assert abs((f_q1_unscaled + f_q2_unscaled) - f_90_unscaled) <= 0.05


def test_benchmark_90d_high_churn_150_trades_and_bns356_clean() -> None:
    # Benchmark budget: 150-trade 90-day simulation + all 7 window slices < 500 ms local
    start_day = date(2026, 1, 7)
    inputs_and_bars: list[tuple[c.TradeExecutionInput, list[c.MarketBar]]] = []
    msg_id = 5000
    for d_off in range(75):
        cur_d = start_day + timedelta(days=d_off)
        if cur_d.weekday() >= 5:
            continue
        for call_idx in range(3):
            msg_id += 1
            hr = 9 + call_idx
            sig_ts = f"{cur_d.isoformat()}T{hr:02d}:20:00"
            exp_d = cur_d + timedelta(days=(1 - cur_d.weekday()) % 7 or 7)
            inst = f"NSE_FO|NIFTY|{exp_d.isoformat()}|{24400 + call_idx * 100}|CE"
            win = (msg_id % 3) == 0
            sig = _sig(
                msg_id,
                sig_ts,
                inst=inst,
                low=110.0,
                sl=88.0 if (msg_id % 4 != 0) else None,
                targets=[132.0],
                expiry=exp_d.isoformat(),
                strike=float(24400 + call_idx * 100),
            )
            bars = [
                _bar(
                    f"{cur_d.isoformat()}T{hr:02d}:21:00",
                    110.5,
                    134.0 if win else 112.0,
                    108.0 if win else 85.0,
                    131.0 if win else 86.0,
                    inst=inst,
                ),
                _bar(f"{cur_d.isoformat()}T15:15:00", 92.0, 93.0, 90.0, 91.0, inst=inst),
                _bar(f"{cur_d.isoformat()}T15:29:00", 90.0, 91.0, 88.0, 89.0, inst=inst),
            ]
            inputs_and_bars.append((sig, bars))
            if len(inputs_and_bars) >= 150:
                break
        if len(inputs_and_bars) >= 150:
            break

    assert len(inputs_and_bars) == 150
    t0 = time.perf_counter()
    ledger = [
        QuantExecutionEngine.simulate_trade(
            sig, bars, eval_clock_ist="2026-04-06T16:00:00+05:30"
        )
        for sig, bars in inputs_and_bars
    ]
    slices = [
        WindowSlicer.slice_window(
            ledger,
            window=w,
            eval_clock_ist="2026-04-06T16:00:00+05:30",
            selected_lag_sec=lag,
        )
        for w in ("7d", "30d", "90d", "Q1", "Q2", "last_100_trades", "since_joined")
        for lag in (30, 60, 180)
    ]
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert len(ledger) == 150
    assert len(slices) == 21
    for slc in slices:
        verify_rupee_conservation_invariant(slc.rupee_simulator_100k)
    assert elapsed_ms < 500.0, f"150-trade simulation + 21 slices took {elapsed_ms:.2f}ms (> 500ms)"

    # Verify zero BNS 356 forbidden patterns and zero em/en dashes in owned source files
    em_dash = "\u2014"
    en_dash = "\u2013"
    pkg_root = Path(__file__).resolve().parents[1]
    for py_file in pkg_root.rglob("*.py"):
        content = py_file.read_text(encoding="utf-8")
        assert c.find_bns356_violations(content) == [], f"BNS356 violation in {py_file}"
        assert em_dash not in content and en_dash not in content, f"Em/en dash in {py_file}"
