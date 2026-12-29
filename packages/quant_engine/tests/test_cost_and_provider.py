from __future__ import annotations

from datetime import date
import json

import httpx
import pytest

import truepnl_contracts as c
from truepnl_quant.cost_engine import (
    REGIME_FY25_26,
    REGIME_FY26_27,
    StatutoryCostEngine,
    apply_slippage,
    compute_half_spread_slippage,
    compute_stock_option_delivery_margin,
    get_index_lot_size,
    get_tax_regime,
    round_tick,
    trading_days_between,
)
from truepnl_quant.market_provider import (
    MarketCandleProvider,
    SeededFixtureCandleProvider,
    UpstoxBreezeLiveProvider,
    format_ist_iso,
    parse_ist_datetime,
)


def test_tax_regimes_pre_and_post_april_2026() -> None:
    mar_regime = get_tax_regime(date(2026, 3, 31))
    apr_regime = get_tax_regime(date(2026, 4, 1))
    assert mar_regime.regime_id == REGIME_FY25_26.regime_id
    assert apr_regime.regime_id == REGIME_FY26_27.regime_id

    # Option sell leg on INR 20,000 premium turnover: 0.10% STT pre-Apr vs 0.15% Apr+
    c_mar = StatutoryCostEngine.compute_leg_cost(
        segment="NFO_OPTIDX",
        leg_side="SELL",
        turnover=20_000.0,
        trade_date=date(2026, 3, 31),
    )
    c_apr = StatutoryCostEngine.compute_leg_cost(
        segment="NFO_OPTIDX",
        leg_side="SELL",
        turnover=20_000.0,
        trade_date=date(2026, 4, 1),
    )
    assert isinstance(c_mar, c.StatutoryCostBreakdown)
    assert c_mar.stt_inr == 20.00
    assert c_apr.stt_inr == 30.00
    assert c_apr.brokerage_inr == 20.00
    # NSE option txn + IPFT = 0.03553% * 20,000 = 7.106 -> 7.11
    assert c_apr.exchange_txn_inr == 7.11
    assert c_apr.sebi_turnover_inr == 0.02

    # Futures sell leg on INR 10,00,000 turnover: 0.02% vs 0.05% STT
    f_mar = StatutoryCostEngine.compute_leg_cost(
        segment="NFO_FUT",
        leg_side="SELL",
        turnover=1_000_000.0,
        trade_date=date(2026, 3, 31),
    )
    f_apr = StatutoryCostEngine.compute_leg_cost(
        segment="NFO_FUT",
        leg_side="SELL",
        turnover=1_000_000.0,
        trade_date=date(2026, 4, 1),
    )
    assert f_mar.stt_inr == 200.00
    assert f_apr.stt_inr == 500.00

    # BSE SENSEX option fee 0.0325% + buy stamp duty 0.003%
    bse_buy = StatutoryCostEngine.compute_leg_cost(
        segment="BFO_OPTIDX",
        leg_side="BUY",
        turnover=100_000.0,
        trade_date=date(2026, 4, 9),
    )
    assert bse_buy.exchange_txn_inr == 32.50
    assert bse_buy.stamp_duty_inr == 3.00
    assert bse_buy.stt_inr == 0.00


def test_rms_auto_squareoff_and_itm_exercise_costs() -> None:
    rms_cost = StatutoryCostEngine.compute_leg_cost(
        segment="NFO_OPTSTK",
        leg_side="SELL",
        turnover=15_000.0,
        trade_date=date(2026, 4, 24),
        rms_auto_squareoff=True,
    )
    assert rms_cost.ancillary_dp_rms_inr == 50.00
    # INR 20 brokerage + INR 50 RMS = INR 70 + exch/sebi -> 18% GST includes INR 9 on RMS fee
    no_rms_cost = StatutoryCostEngine.compute_leg_cost(
        segment="NFO_OPTSTK",
        leg_side="SELL",
        turnover=15_000.0,
        trade_date=date(2026, 4, 24),
        rms_auto_squareoff=False,
    )
    assert round(rms_cost.total_cost_inr - no_rms_cost.total_cost_inr, 2) == 59.00

    itm_ex = StatutoryCostEngine.compute_leg_cost(
        segment="NFO_OPTIDX",
        leg_side="SELL",
        turnover=23_400.0,
        trade_date=date(2026, 4, 7),
        is_expiry_itm_exercise=True,
        intrinsic_turnover=23_400.0,
    )
    assert itm_ex.brokerage_inr == 0.0
    assert itm_ex.stt_inr == 35.10
    assert itm_ex.total_cost_inr == 35.10


def test_ncl_delivery_margin_and_lot_sizes() -> None:
    assert get_index_lot_size("NIFTY", date(2025, 11, 10)) == 75
    assert get_index_lot_size("NIFTY", date(2026, 4, 6)) == 65
    assert get_index_lot_size("SENSEX", date(2026, 4, 6)) == 20
    assert get_index_lot_size("BANKNIFTY", date(2026, 4, 6)) == 30

    assert trading_days_between(date(2026, 4, 24), date(2026, 4, 28)) == 2  # Fri -> Tue = E-2
    assert (
        compute_stock_option_delivery_margin(
            days_to_expiry=2,
            spot=1725.0,
            strike=1700.0,
            option_right="CE",
            quantity=550,
        )
        == 84_150.0
    )
    assert round_tick(101.23) == 101.25
    assert compute_half_spread_slippage(100.0, "NFO_OPTIDX") == 0.50
    assert apply_slippage(100.0, "BUY", "NFO_OPTIDX") == 100.50
    assert apply_slippage(0.05, "SELL", "NFO_OPTIDX") == 0.05


def test_seeded_fixture_candle_provider() -> None:
    provider = SeededFixtureCandleProvider()
    assert isinstance(provider, MarketCandleProvider)

    bars = provider.get_candles("NSE_FO|NIFTY|2026-03-31|24500|CE")
    assert len(bars) >= 3
    assert all(isinstance(b, c.MarketBar) for b in bars)

    ltp = provider.get_ltp_at_or_before(
        "NSE_FO|NIFTY|2026-03-31|24500|CE", "2026-03-31T10:15:00+05:30"
    )
    assert ltp is not None and ltp > 140.0

    dt = parse_ist_datetime("2026-04-06T11:30:00")
    assert format_ist_iso(dt) == "2026-04-06T11:30:00+05:30"


def test_upstox_breeze_live_provider_http_boundary() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "/v2/expired-instruments/option/contract" in url:
            return httpx.Response(
                200,
                json={
                    "status": "success",
                    "data": [
                        {
                            "instrument_key": "NSE_FO|53806|07-04-2026",
                            "strike_price": 24500.0,
                            "instrument_type": "CE",
                            "lot_size": 65,
                        }
                    ],
                },
            )
        if "/v2/expired-instruments/historical-candle/" in url:
            return httpx.Response(
                200,
                json={
                    "status": "success",
                    "data": {
                        "candles": [
                            ["2026-04-06T09:21:00+05:30", 100.0, 122.0, 78.0, 96.0, 15000, 120000],
                            ["2026-04-06T09:20:00+05:30", 99.0, 101.0, 98.5, 100.0, 12000, 118000],
                        ]
                    },
                },
            )
        if "breeze" in url:
            return httpx.Response(
                200,
                json={
                    "Status": 200,
                    "Success": [
                        {"datetime": "2026-04-06 09:21:01", "close": "105.0"},
                        {"datetime": "2026-04-06 09:21:02", "close": "121.0"},
                        {"datetime": "2026-04-06 09:21:03", "close": "79.0"},
                    ],
                },
            )
        return httpx.Response(404, text=json.dumps({"error": "unexpected path"}))

    client = httpx.Client(transport=httpx.MockTransport(handler))
    live = UpstoxBreezeLiveProvider(
        upstox_access_token="test_upstox_tok",
        breeze_session_token="test_breeze_tok",
        breeze_api_key="test_breeze_key",
        http_client=client,
    )
    bars = live.get_candles(
        "NSE_FO|NIFTY|2026-04-07|24500|CE",
        start_ts_ist="2026-04-06T09:15:00+05:30",
        end_ts_ist="2026-04-06T09:30:00+05:30",
        include_breeze_1s_tiebreaker=True,
    )
    assert len(bars) == 2
    # Sorted chronologically ascending
    assert bars[0].bar_ts_ist == "2026-04-06T09:20:00+05:30"
    assert bars[1].bar_ts_ist == "2026-04-06T09:21:00+05:30"
    assert bars[1].one_sec_prices == [105.0, 121.0, 79.0]

    with pytest.raises(RuntimeError):
        bad_live = UpstoxBreezeLiveProvider(upstox_access_token="", http_client=client)
        bad_live.get_candles("NSE_FO|NIFTY|2026-04-07|24500|CE")
