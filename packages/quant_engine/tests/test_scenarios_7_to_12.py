from __future__ import annotations

from datetime import datetime, timedelta

import truepnl_contracts as c
from truepnl_quant.execution_engine import QuantExecutionEngine
from truepnl_quant.testing_helpers import make_bar as _bar, make_signal as _sig
from truepnl_quant.window_slicer import WindowSlicer


def test_scenario_7_concurrency_spam_and_itm_expiry_exercise() -> None:
    spam_records: list[c.TradeLedgerRecord] = []
    for k in range(8):
        inst = f"NSE_FO|NIFTY|2026-04-07|{24300 + k * 50}|CE"
        sig = _sig(
            700 + k,
            "2026-04-06T09:20:00",
            inst=inst,
            low=100.0,
            sl=80.0,
            targets=[110.0],
            strike=float(24300 + k * 50),
        )
        bars = [
            _bar("2026-04-06T09:21:00", 100.0, 111.0, 99.0, 109.0, inst=inst),
            _bar("2026-04-06T15:29:00", 105.0, 106.0, 104.0, 105.0, inst=inst),
        ]
        spam_records.append(QuantExecutionEngine.simulate_trade(sig, bars))

    slc = WindowSlicer.slice_window(
        spam_records, window="7d", eval_clock_ist="2026-04-06T16:00:00+05:30"
    )
    assert slc.rupee_simulator_100k.effective_capital_denom_inr == 156780.0
    assert abs(slc.rupee_simulator_100k.reconciliation_residual_inr) <= 0.02

    # ITM Index Option held to expiry: NIFTY 24500 CE bought @ 100, spot settles at 24620
    sig_itm = _sig(
        799,
        "2026-04-07T10:00:00",
        low=100.0,
        sl=None,
        targets=[200.0],
        horizon="POSITIONAL",
        expiry="2026-04-07",
        strike=24500.0,
    )
    bars_itm = [
        _bar("2026-04-07T10:01:00", 100.0, 115.0, 98.0, 110.0),
        _bar("2026-04-07T15:29:00", 119.0, 121.0, 118.0, 120.0, spot=24620.0),
    ]
    rec_itm = QuantExecutionEngine.simulate_trade(sig_itm, bars_itm)
    r60 = rec_itm.realistic_by_lag_sec[60]
    assert r60.tranche_exits[0].exit_cost.stt_inr == 35.10
    assert r60.net_pnl_inr == 3734.97


def test_scenario_8_fork_backfill_quarantine_and_frontrun() -> None:
    sig_fork = _sig(
        801,
        "2026-04-06T10:10:00",
        low=120.0,
        sl=95.0,
        targets=[160.0],
        lifecycle=[
            c.SignalMutationEvent(
                event_ts_ist="2026-04-06T10:14:00+05:30",
                action="SAFE_RISKY_FORK_50_50",
                fork_hold_sl=90.0,
                fork_hold_target=170.0,
            )
        ],
    )
    bars_fork = [
        _bar("2026-04-06T10:11:00", 120.0, 123.0, 119.0, 122.0),
        _bar("2026-04-06T10:15:00", 125.0, 126.0, 121.0, 122.0),
        _bar("2026-04-06T10:18:00", 108.0, 109.0, 88.0, 89.0),
        _bar("2026-04-06T15:29:00", 80.0, 81.0, 79.0, 80.0),
    ]
    rec_fork = QuantExecutionEngine.simulate_trade(sig_fork, bars_fork)
    r60_f = rec_fork.realistic_by_lag_sec[60]
    assert r60_f.lots == 2 and r60_f.quantity == 130
    assert r60_f.tranche_exits[0].exit_reason == "SAFE_FORK_50PCT_EXIT"
    assert r60_f.tranche_exits[1].exit_reason == "SL_HIT"
    assert "SAFE_RISKY_FORK_PENALTY" in rec_fork.danger_badges
    assert rec_fork.embargo_until_ist == "2026-04-06T15:45:00+05:30"
    assert r60_f.net_pnl_inr == -1859.59

    # Backfill edit > 15s quarantine
    sig_bf = _sig(
        802,
        "2026-04-06T18:00:00",
        tier="HISTORICAL_BACKFILL_UNWITNESSED",
        tg_date="2026-04-01T09:20:00",
        tg_edit="2026-04-01T09:20:45",
        low=100.0,
        sl=80.0,
        targets=[150.0],
    )
    rec_bf = QuantExecutionEngine.simulate_trade(sig_bf, bars_fork)
    assert rec_bf.execution_status == "QUARANTINED_BACKFILL_EDIT"
    assert rec_bf.realistic_by_lag_sec[60].net_pnl_inr == 0.0

    # Pre-signal illiquid option front-running surge (>5x median vol + >15% 3m spike)
    inst_fr = "NSE_FO|ABCSTOCK|2026-04-28|500|CE"
    bars_fr: list[c.MarketBar] = []
    base_t = datetime.fromisoformat("2026-04-06T10:35:00")
    for m in range(20):
        bt = (base_t + timedelta(minutes=m)).isoformat()
        bars_fr.append(_bar(bt, 50.0, 50.5, 49.5, 50.0, inst=inst_fr, vol=200.0))
    bars_fr.extend(
        [
            _bar("2026-04-06T10:55:00", 50.0, 51.0, 50.0, 50.5, inst=inst_fr, vol=400.0),
            _bar("2026-04-06T10:56:00", 50.5, 51.0, 50.0, 50.5, inst=inst_fr, vol=500.0),
            _bar("2026-04-06T10:57:00", 50.0, 54.0, 50.0, 53.5, inst=inst_fr, vol=1800.0),
            _bar("2026-04-06T10:58:00", 53.5, 58.0, 53.0, 57.5, inst=inst_fr, vol=2400.0),
            _bar("2026-04-06T10:59:00", 57.5, 61.0, 57.0, 60.0, inst=inst_fr, vol=2600.0),
            _bar("2026-04-06T11:01:00", 60.0, 61.0, 58.0, 59.0, inst=inst_fr, vol=1900.0),
            _bar("2026-04-06T11:02:00", 58.5, 59.0, 47.0, 47.5, inst=inst_fr, vol=3000.0),
        ]
    )
    sig_fr = _sig(
        803,
        "2026-04-06T11:00:00",
        segment="NFO_OPTSTK",
        underlying="ABCSTOCK",
        inst=inst_fr,
        display="ABCSTOCK 28APR 500 CE",
        low=60.0,
        sl=48.0,
        targets=[80.0],
        expiry="2026-04-28",
        strike=500.0,
        lot_size=250,
    )
    rec_fr = QuantExecutionEngine.simulate_trade(sig_fr, bars_fr)
    assert "ILLIQUID_FRONT_RUN_RISK" in rec_fr.danger_badges
    assert rec_fr.realistic_by_lag_sec[60].verified_entry_fill_inr == 61.50
    assert rec_fr.realistic_by_lag_sec[60].net_pnl_inr == -3826.46


def test_scenario_9_three_line_reality_and_100k_simulator() -> None:
    sig_9a = _sig(
        901,
        "2026-04-06T09:30:00",
        low=100.0,
        sl=60.0,
        targets=[145.0],
        ltp_at_post=101.50,
        lifecycle=[
            c.SignalMutationEvent(
                event_ts_ist="2026-04-06T09:33:00+05:30",
                action="EXIT_ALL_CMP",
            )
        ],
    )
    bars_9a = [
        _bar("2026-04-06T09:30:05", 101.5, 102.0, 101.0, 101.8),
        _bar("2026-04-06T09:30:30", 101.8, 102.2, 101.5, 102.0),
        _bar("2026-04-06T09:31:00", 102.0, 104.0, 101.5, 103.5),
        _bar("2026-04-06T09:33:00", 118.0, 119.0, 112.0, 113.0),
        _bar("2026-04-06T09:33:05", 115.0, 116.0, 110.0, 111.0),
        _bar("2026-04-06T09:33:30", 111.0, 112.0, 107.0, 108.0),
        _bar("2026-04-06T09:34:00", 107.0, 108.0, 104.0, 105.0),
        _bar("2026-04-06T15:15:00", 68.0, 69.0, 67.0, 67.5),
        _bar("2026-04-06T15:29:00", 65.0, 66.0, 64.0, 65.0),
    ]
    sig_9b = _sig(
        902,
        "2026-04-06T11:10:00",
        inst="NSE_FO|NIFTY|2026-04-07|24600|PE",
        low=100.0,
        sl=85.0,
        targets=[112.0],
        strike=24600.0,
        right="PE",
        ltp_at_post=106.0,
    )
    bars_9b = [
        _bar("2026-04-06T11:10:05", 106.5, 113.0, 106.0, 112.5, inst=sig_9b.instrument_key),
        _bar("2026-04-06T11:11:00", 108.0, 113.5, 107.0, 112.5, inst=sig_9b.instrument_key),
        _bar("2026-04-06T15:15:00", 88.0, 89.0, 87.0, 88.0, inst=sig_9b.instrument_key),
    ]

    r9a = QuantExecutionEngine.simulate_trade(sig_9a, bars_9a)
    r9b = QuantExecutionEngine.simulate_trade(sig_9b, bars_9b)
    assert "FAKE_RUNNING_PRICE" in r9b.danger_badges

    slc = WindowSlicer.slice_window(
        [r9a, r9b], window="7d", eval_clock_ist="2026-04-06T16:00:00+05:30", selected_lag_sec=60
    )
    sim = slc.rupee_simulator_100k
    assert sim.claimed_ending_inr == 105850.0
    assert sim.realistic_30s_ending_inr == 101501.43
    assert sim.realistic_60s_ending_inr == 100683.92
    assert sim.realistic_180s_ending_inr == 100000.0
    assert sim.took_and_forgot_1515_ending_inr == 93093.53
    assert sim.reconciliation_residual_inr == 0.0
    assert slc.forensic_2_fake_price.fake_price_count == 1


def test_scenario_10_stock_option_physical_delivery_trap() -> None:
    inst = "NSE_FO|HDFCBANK|2026-04-28|1700|CE"
    sig_10 = _sig(
        1001,
        "2026-04-24T10:00:00",
        segment="NFO_OPTSTK",
        underlying="HDFCBANK",
        inst=inst,
        display="HDFCBANK 28APR 1700 CE",
        low=32.0,
        sl=20.0,
        targets=[55.0],
        horizon="POSITIONAL",
        expiry="2026-04-28",
        strike=1700.0,
        lot_size=550,
        spot_at_sig=1725.0,
    )
    bars_10 = [
        _bar("2026-04-24T10:01:00", 32.0, 34.0, 31.0, 33.0, inst=inst, spot=1725.0),
        _bar("2026-04-24T15:15:00", 29.0, 29.5, 28.0, 28.5, inst=inst, spot=1722.0),
        _bar("2026-04-24T15:29:00", 28.5, 29.0, 28.0, 28.5, inst=inst, spot=1722.0),
    ]
    rec_10 = QuantExecutionEngine.simulate_trade(sig_10, bars_10)
    assert "STOCK_OPTION_PHYSICAL_DELIVERY_TRAP" in rec_10.danger_badges
    assert rec_10.physical_delivery_margin_required_inr == 84150.0
    r60 = rec_10.realistic_by_lag_sec[60]
    assert r60.tranche_exits[0].exit_reason == "RMS_PHYSICAL_MARGIN_SQUAREOFF"
    assert r60.cost_breakdown.ancillary_dp_rms_inr == 50.0
    assert r60.net_pnl_inr == -3443.55


def test_scenario_11_btst_gap_through_sl_and_averaging_down_no_sl() -> None:
    sig_11a = _sig(
        1101,
        "2026-04-06T15:05:00",
        low=110.0,
        sl=95.0,
        targets=[155.0],
        horizon="BTST",
    )
    bars_11a = [
        _bar("2026-04-06T15:06:00", 110.0, 112.0, 108.0, 111.0),
        _bar("2026-04-06T15:29:00", 111.0, 112.0, 110.0, 111.5),
        _bar("2026-04-07T09:15:00", 62.0, 65.0, 58.0, 60.0),
        _bar("2026-04-07T15:29:00", 20.0, 21.0, 19.0, 20.0),
    ]
    rec_11a = QuantExecutionEngine.simulate_trade(sig_11a, bars_11a)
    assert "BTST_GAP_THROUGH_SL" in rec_11a.danger_badges
    assert rec_11a.realistic_by_lag_sec[60].tranche_exits[0].slipped_exit_price == 61.50
    assert rec_11a.realistic_by_lag_sec[60].net_pnl_inr == -6439.01

    sig_11b = _sig(
        1102,
        "2026-04-06T10:00:00",
        inst="NSE_FO|NIFTY|2026-04-07|24900|CE",
        low=100.0,
        sl=None,
        targets=[220.0],
        horizon="POSITIONAL",
        hero_zero=True,
        strike=24900.0,
        lifecycle=[
            c.SignalMutationEvent(
                event_ts_ist="2026-04-06T13:00:00+05:30",
                action="ADD_AVERAGE_LOT",
                add_lots=1,
            )
        ],
    )
    bars_11b = [
        _bar("2026-04-06T10:01:00", 100.0, 102.0, 95.0, 96.0, inst=sig_11b.instrument_key),
        _bar("2026-04-06T13:01:00", 60.0, 61.0, 58.0, 59.0, inst=sig_11b.instrument_key),
        _bar("2026-04-06T15:29:00", 40.0, 41.0, 39.0, 40.0, inst=sig_11b.instrument_key),
        _bar("2026-04-07T15:29:00", 0.10, 0.15, 0.05, 0.05, inst=sig_11b.instrument_key, spot=24550.0),
    ]
    rec_11b = QuantExecutionEngine.simulate_trade(sig_11b, bars_11b)
    assert rec_11b.realistic_by_lag_sec[60].lots == 4
    assert rec_11b.realistic_by_lag_sec[60].quantity == 260
    assert "AVERAGING_DOWN_NO_SL" in rec_11b.danger_badges
    assert "OTM_EXPIRY_WIPEOUT" in rec_11b.danger_badges
    assert "HERO_ZERO_LOTTERY" in rec_11b.danger_badges
    assert rec_11b.realistic_by_lag_sec[60].net_pnl_inr == -23598.42


def test_scenario_12_missing_expiry_and_illiquid_strike() -> None:
    sig_12a = _sig(
        1201,
        "2026-04-06T09:40:00",
        inst="NSE_FO|NIFTY|UNSPECIFIED|24500|CE",
        low=110.0,
        sl=90.0,
        targets=[140.0],
        expiry=None,
        expiry_explicit=False,
    )
    rec_12a = QuantExecutionEngine.simulate_trade(
        sig_12a, [_bar("2026-04-06T09:41:00", 110.0, 145.0, 108.0, 142.0)]
    )
    assert rec_12a.execution_status == "UNEXECUTABLE_MISSING_EXPIRY"
    assert "MISSING_EXPIRY_DATE" in rec_12a.danger_badges
    assert rec_12a.claimed_pnl_inr == 0.0
    assert rec_12a.realistic_by_lag_sec[60].net_pnl_inr == 0.0
    assert rec_12a.forgot_1515_net_pnl_inr == 0.0

    inst_12b = "NSE_FO|TINYCAP|2026-04-28|900|CE"
    sig_12b = _sig(
        1202,
        "2026-04-06T10:20:00",
        segment="NFO_OPTSTK",
        underlying="TINYCAP",
        inst=inst_12b,
        display="TINYCAP 28APR 900 CE",
        low=15.0,
        sl=10.0,
        targets=[45.0],
        expiry="2026-04-28",
        strike=900.0,
        lot_size=500,
    )
    bars_12b = [
        _bar("2026-04-06T10:21:00", 15.0, 46.0, 14.5, 45.0, inst=inst_12b, vol=1000.0, oi=4000.0)
    ]
    rec_12b = QuantExecutionEngine.simulate_trade(sig_12b, bars_12b)
    assert rec_12b.execution_status == "ILLIQUID_STRIKE_REJECTED"
    assert "ILLIQUID_STRIKE_REJECTED" in rec_12b.danger_badges
    assert rec_12b.realistic_by_lag_sec[60].net_pnl_inr == 0.0
