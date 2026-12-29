from __future__ import annotations

import truepnl_contracts as c
from truepnl_quant.execution_engine import QuantExecutionEngine
from truepnl_quant.window_slicer import WindowSlicer


def _bar(
    ts_naive: str,
    o: float,
    h: float,
    l: float,
    cl: float,
    *,
    inst: str = "NSE_FO|NIFTY|2026-04-07|24500|CE",
    vol: float | None = None,
    oi: float | None = None,
    spot: float | None = None,
    one_sec: list[float] | None = None,
) -> c.MarketBar:
    ts = ts_naive if ts_naive.endswith("+05:30") else f"{ts_naive}+05:30"
    return c.MarketBar(
        instrument_key=inst,
        bar_ts_ist=ts,
        open=o,
        high=h,
        low=l,
        close=cl,
        volume=vol,
        open_interest=oi,
        spot_close=spot,
        one_sec_prices=one_sec,
    )


def _sig(
    msg_id: int,
    ts_naive: str,
    *,
    cid: str = "tg_1987654321",
    segment: c.Segment = "NFO_OPTIDX",
    underlying: str = "NIFTY",
    inst: str = "NSE_FO|NIFTY|2026-04-07|24500|CE",
    display: str = "NIFTY 07APR 24500 CE",
    side: c.Literal["BUY", "SELL"] = "BUY",
    trig: c.OrderTriggerType = "CMP",
    low: float = 100.0,
    high: float | None = None,
    sl: float | None = 80.0,
    targets: list[float] | None = None,
    horizon: c.HoldingHorizon = "INTRADAY",
    expiry: str | None = "2026-04-07",
    expiry_explicit: bool = True,
    hero_zero: bool = False,
    strike: float | None = 24500.0,
    right: c.Literal["CE", "PE"] | None = "CE",
    lot_size: int | None = None,
    spot_at_sig: float | None = None,
    ltp_at_post: float | None = None,
    tier: c.VerificationTier = "LIVE_STREAM_VERIFIED",
    tg_date: str | None = None,
    tg_edit: str | None = None,
    lifecycle: list[c.SignalMutationEvent] | None = None,
) -> c.TradeExecutionInput:
    ts = ts_naive if ts_naive.endswith("+05:30") else f"{ts_naive}+05:30"
    td = (tg_date if tg_date.endswith("+05:30") else f"{tg_date}+05:30") if tg_date else None
    te = (tg_edit if tg_edit.endswith("+05:30") else f"{tg_edit}+05:30") if tg_edit else None
    return c.TradeExecutionInput(
        signal_id=c.build_signal_id(msg_id),
        channel_id=cid,
        telegram_msg_id=msg_id,
        server_ingested_at_ist=ts,
        segment=segment,
        underlying=underlying,
        instrument_key=inst,
        instrument_display=display,
        side=side,
        order_trigger_type=trig,
        claimed_entry_low=low,
        claimed_entry_high=low if high is None else high,
        stop_loss=sl,
        targets=[120.0] if targets is None else targets,
        holding_horizon=horizon,
        contract_expiry=expiry,
        expiry_explicit=expiry_explicit,
        is_hero_zero=hero_zero,
        option_strike=strike,
        option_right=right,
        lot_size=lot_size,
        underlying_spot_at_signal=spot_at_sig,
        exchange_ltp_at_post=ltp_at_post,
        verification_tier=tier,
        telegram_date_ist=td,
        telegram_edit_date_ist=te,
        lifecycle_events=lifecycle or [],
    )


def test_scenario_1_scalper_5pt_trap() -> None:
    sig_1a = _sig(101, "2026-04-06T09:20:00", low=300.0, sl=280.0, targets=[305.0])
    bars_1a = [
        _bar("2026-04-06T09:21:00", 300.0, 302.0, 298.0, 301.0),
        _bar("2026-04-06T09:22:00", 301.5, 305.5, 301.0, 304.0),
        _bar("2026-04-06T15:29:00", 295.0, 296.0, 294.0, 295.0),
    ]
    rec_1a = QuantExecutionEngine.simulate_trade(sig_1a, bars_1a)
    r60_1a = rec_1a.realistic_by_lag_sec[60]
    assert r60_1a.quantity == 65
    assert r60_1a.net_pnl_inr == 114.03
    assert rec_1a.claimed_pnl_inr == 325.0

    sig_1b_apr = _sig(102, "2026-04-06T09:25:00", low=300.0, sl=280.0, targets=[305.0])
    bars_1b_apr = [
        _bar("2026-04-06T09:26:00", 302.0, 303.0, 301.0, 302.5),
        _bar("2026-04-06T09:27:00", 303.0, 305.4, 302.5, 304.5),
        _bar("2026-04-06T15:29:00", 290.0, 291.0, 289.0, 290.0),
    ]
    rec_1b_apr = QuantExecutionEngine.simulate_trade(sig_1b_apr, bars_1b_apr)
    assert rec_1b_apr.realistic_by_lag_sec[60].net_pnl_inr == -16.03

    sig_1b_mar = _sig(
        103, "2026-03-16T09:25:00", low=300.0, sl=280.0, targets=[305.0], expiry="2026-03-17"
    )
    bars_1b_mar = [
        _bar("2026-03-16T09:26:00", 302.0, 303.0, 301.0, 302.5),
        _bar("2026-03-16T09:27:00", 303.0, 305.4, 302.5, 304.5),
        _bar("2026-03-16T15:29:00", 290.0, 291.0, 289.0, 290.0),
    ]
    rec_1b_mar = QuantExecutionEngine.simulate_trade(sig_1b_mar, bars_1b_mar)
    assert rec_1b_mar.realistic_by_lag_sec[60].net_pnl_inr == -6.15

    sig_1c = _sig(
        104,
        "2026-04-09T09:20:00",
        segment="BFO_OPTIDX",
        underlying="SENSEX",
        inst="BSE_FO|SENSEX|2026-04-09|80000|CE",
        display="SENSEX 09APR 80000 CE",
        low=750.0,
        sl=700.0,
        targets=[755.0],
        expiry="2026-04-09",
        strike=80000.0,
    )
    bars_1c = [
        _bar("2026-04-09T09:21:00", 750.0, 755.5, 748.0, 754.0, inst=sig_1c.instrument_key),
        _bar("2026-04-09T15:29:00", 710.0, 712.0, 708.0, 710.0, inst=sig_1c.instrument_key),
    ]
    rec_1c = QuantExecutionEngine.simulate_trade(sig_1c, bars_1c)
    assert rec_1c.realistic_by_lag_sec[60].net_pnl_inr == -71.81


def test_scenario_2_multitarget_reversal_hindsight_trail() -> None:
    sig_2 = _sig(
        201,
        "2026-04-06T09:30:00",
        low=100.0,
        sl=60.0,
        targets=[115.0, 130.0, 150.0],
        lifecycle=[
            c.SignalMutationEvent(
                event_ts_ist="2026-04-06T09:35:10+05:30",
                action="TRAIL_SL_TO_COST",
            )
        ],
    )
    bars_2 = [
        _bar("2026-04-06T09:31:00", 100.0, 104.0, 98.0, 103.0),
        _bar("2026-04-06T09:32:00", 103.5, 116.0, 102.0, 112.0),
        _bar("2026-04-06T09:33:00", 111.0, 112.0, 82.0, 84.0),
        _bar("2026-04-06T09:34:00", 83.0, 85.0, 58.0, 59.0),
        _bar("2026-04-06T15:29:00", 45.0, 46.0, 44.0, 45.0),
    ]
    rec_2 = QuantExecutionEngine.simulate_trade(sig_2, bars_2)
    r60 = rec_2.realistic_by_lag_sec[60]
    assert r60.lots == 3 and r60.quantity == 195
    assert r60.tranche_exits[0].exit_reason == "T1_HIT"
    assert r60.tranche_exits[1].exit_reason == "SL_HIT"
    assert r60.net_pnl_inr == -4528.78


def test_scenario_3_intrabar_tiebreaker_sl_first_and_1s_override() -> None:
    sig_3 = _sig(
        301, "2026-04-06T10:00:00", low=100.0, sl=80.0, targets=[120.0, 140.0], right="PE"
    )
    bars_3 = [
        _bar("2026-04-06T10:01:00", 100.0, 102.0, 99.0, 101.0),
        _bar("2026-04-06T10:02:00", 101.0, 123.0, 78.0, 95.0),
        _bar("2026-04-06T15:29:00", 90.0, 91.0, 89.0, 90.0),
    ]
    rec_3 = QuantExecutionEngine.simulate_trade(sig_3, bars_3)
    assert rec_3.realistic_by_lag_sec[60].tranche_exits[0].exit_reason == "SL_HIT"
    assert rec_3.realistic_by_lag_sec[60].net_pnl_inr == -4180.80

    # With 1s Breeze ticks proving T1=120 hit BEFORE SL=80
    bars_3_1s = [
        _bar("2026-04-06T10:01:00", 100.0, 102.0, 99.0, 101.0),
        _bar(
            "2026-04-06T10:02:00",
            101.0,
            123.0,
            78.0,
            95.0,
            one_sec=[101.0, 121.0, 79.0],
        ),
        _bar("2026-04-06T15:29:00", 90.0, 91.0, 89.0, 90.0),
    ]
    rec_3_1s = QuantExecutionEngine.simulate_trade(sig_3, bars_3_1s)
    assert rec_3_1s.realistic_by_lag_sec[60].tranche_exits[0].exit_reason == "T1_HIT"
    assert rec_3_1s.realistic_by_lag_sec[60].tranche_exits[1].exit_reason == "SL_HIT"


def test_scenario_4_silent_baghold_expiry_wipeout() -> None:
    sig_4 = _sig(
        401,
        "2026-04-02T10:00:00",
        low=100.0,
        sl=None,
        targets=[180.0],
        horizon="POSITIONAL",
        expiry="2026-04-07",
        strike=25000.0,
    )
    bars_4 = [
        _bar("2026-04-02T10:01:00", 100.0, 103.0, 92.0, 94.0),
        _bar("2026-04-02T15:29:00", 76.0, 77.0, 74.0, 75.0),
        _bar("2026-04-03T15:29:00", 46.0, 47.0, 43.0, 45.0),
        _bar("2026-04-06T15:29:00", 19.0, 20.0, 17.0, 18.0),
        _bar("2026-04-07T15:29:00", 0.15, 0.20, 0.05, 0.05, spot=24620.0),
    ]
    rec_4 = QuantExecutionEngine.simulate_trade(sig_4, bars_4)
    r60 = rec_4.realistic_by_lag_sec[60]
    assert "MISSING_STOP_LOSS" in rec_4.danger_badges
    assert "OTM_EXPIRY_WIPEOUT" in rec_4.danger_badges
    assert r60.tranche_exits[0].slipped_exit_price == 0.05
    assert len(r60.daily_mtm_curve) == 4
    assert r60.net_pnl_inr == -19643.79


def test_scenario_5_runaway_chasing_rejected() -> None:
    sig_5a = _sig(501, "2026-04-06T11:00:00", trig="ABOVE", low=100.0, sl=80.0, targets=[120.0, 145.0])
    bars_5a = [_bar("2026-04-06T11:01:00", 128.0, 135.0, 125.0, 132.0)]
    rec_5a = QuantExecutionEngine.simulate_trade(sig_5a, bars_5a)
    assert rec_5a.execution_status == "UNEXECUTABLE_CHASING"
    assert rec_5a.realistic_by_lag_sec[60].net_pnl_inr == 0.0

    sig_5b = _sig(
        502, "2026-04-06T11:05:00", trig="RANGE", low=100.0, high=110.0, sl=85.0, targets=[135.0]
    )
    bars_5b = [_bar("2026-04-06T11:06:00", 116.0, 138.0, 115.0, 136.0)]
    rec_5b = QuantExecutionEngine.simulate_trade(sig_5b, bars_5b)
    assert rec_5b.execution_status == "UNEXECUTABLE_CHASING"
    assert rec_5b.realistic_by_lag_sec[60].net_pnl_inr == 0.0


def test_scenario_6_windows_telescoping_and_since_joined() -> None:
    rec_prejoin = QuantExecutionEngine.simulate_trade(
        _sig(601, "2026-03-26T09:20:00", low=100.0, sl=75.0, targets=[165.0], horizon="POSITIONAL", expiry="2026-03-31", strike=24200.0),
        [
            _bar("2026-03-26T09:21:00", 100.0, 130.0, 98.0, 128.0),
            _bar("2026-03-26T15:29:00", 127.0, 129.0, 125.0, 128.0),
            _bar("2026-03-27T10:15:00", 150.0, 167.0, 149.0, 166.0),
            _bar("2026-03-27T15:29:00", 160.0, 162.0, 158.0, 160.0),
        ],
    )
    rec_q_bridge = QuantExecutionEngine.simulate_trade(
        _sig(602, "2026-03-30T10:00:00", low=100.0, sl=60.0, targets=[150.0], horizon="POSITIONAL", expiry="2026-04-07", strike=24600.0),
        [
            _bar("2026-03-30T10:01:00", 100.0, 102.0, 89.0, 90.0),
            _bar("2026-03-30T15:29:00", 89.0, 91.0, 88.0, 90.0),
            _bar("2026-03-31T15:29:00", 81.0, 82.0, 79.0, 80.0),
            _bar("2026-04-02T10:15:00", 72.0, 73.0, 58.0, 59.0),
            _bar("2026-04-02T15:29:00", 55.0, 56.0, 54.0, 55.0),
        ],
    )
    rec_post_1 = QuantExecutionEngine.simulate_trade(
        _sig(603, "2026-04-03T09:30:00", low=100.0, sl=80.0, targets=[140.0]),
        [
            _bar("2026-04-03T09:31:00", 100.0, 101.0, 79.0, 79.5),
            _bar("2026-04-03T15:29:00", 70.0, 71.0, 69.0, 70.0),
        ],
    )
    rec_post_2_open = QuantExecutionEngine.simulate_trade(
        _sig(604, "2026-04-06T14:00:00", low=100.0, sl=70.0, targets=[150.0], horizon="POSITIONAL", expiry="2026-04-14", right="PE"),
        [
            _bar("2026-04-06T14:01:00", 100.0, 102.0, 94.0, 95.0),
            _bar("2026-04-06T15:29:00", 89.0, 90.0, 87.0, 88.0),
        ],
        eval_clock_ist="2026-04-06T16:00:00+05:30",
    )
    assert rec_post_2_open.execution_status == "OPEN_MTM"
    assert rec_post_2_open.embargo_until_ist == "9999-12-31T15:45:00+05:30"

    ledger = [rec_prejoin, rec_q_bridge, rec_post_1, rec_post_2_open]
    eval_clk = "2026-04-06T16:00:00+05:30"

    s_90d = WindowSlicer.slice_window(ledger, window="90d", eval_clock_ist=eval_clk)
    s_q1 = WindowSlicer.slice_window(ledger, window="Q1", eval_clock_ist=eval_clk)
    s_q2 = WindowSlicer.slice_window(ledger, window="Q2", eval_clock_ist=eval_clk)
    s_sj = WindowSlicer.slice_window(
        ledger, window="since_joined", eval_clock_ist=eval_clk, joined_at_ist="2026-04-01T09:00:00+05:30"
    )

    pnl_90d = round(s_90d.rupee_simulator_100k.realistic_60s_ending_inr - 100_000.0, 2)
    pnl_q1 = round(s_q1.rupee_simulator_100k.realistic_60s_ending_inr - 100_000.0, 2)
    pnl_q2 = round(s_q2.rupee_simulator_100k.realistic_60s_ending_inr - 100_000.0, 2)
    pnl_sj = round(s_sj.rupee_simulator_100k.realistic_60s_ending_inr - 100_000.0, 2)

    assert pnl_q1 == 8205.35
    assert pnl_q2 == -10704.84
    assert round(pnl_q1 + pnl_q2, 2) == pnl_90d
    assert pnl_sj == -6804.59
    assert len(s_sj.filtered_trades) == 2
