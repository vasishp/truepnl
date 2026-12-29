"""Deterministic market bar and parser fixture builders for canonical Wave 0 seeds."""

from __future__ import annotations

import truepnl_contracts as c


def make_bar(
    instrument_key: str,
    bar_ts_ist: str,
    open_px: float,
    high_px: float,
    low_px: float,
    close_px: float,
    *,
    segment: c.Segment,
    contract_expiry: str | None = None,
    lot_size: int | None = None,
    option_strike: float | None = None,
    option_right: c.Literal["CE", "PE"] | None = None,
    volume: float = 25_000.0,
    open_interest: float = 150_000.0,
    spot_close: float | None = None,
) -> c.MarketBar:
    return c.MarketBar(
        instrument_key=instrument_key,
        bar_ts_ist=bar_ts_ist,
        interval="1m",
        open=open_px,
        high=high_px,
        low=low_px,
        close=close_px,
        volume=volume,
        open_interest=open_interest,
        spot_close=spot_close,
        contract_expiry=contract_expiry,
        lot_size=lot_size,
        segment=segment,
        option_strike=option_strike,
        option_right=option_right,
    )


def build_all_market_bars() -> dict[str, list[c.MarketBar]]:
    bars: dict[str, list[c.MarketBar]] = {}

    def add_optidx(
        underlying: str,
        expiry: str,
        strike: float,
        right: c.Literal["CE", "PE"],
        rows: list[tuple[str, float, float, float, float, float, float, float | None]],
        *,
        segment: c.Segment = "NFO_OPTIDX",
        lot_size: int = 65,
    ) -> None:
        key = c.format_canonical_instrument_key(
            underlying, segment, contract_expiry=expiry, option_strike=strike, option_right=right
        )
        bars[key] = [
            make_bar(
                key,
                ts,
                o,
                h,
                lo,
                cl,
                segment=segment,
                contract_expiry=expiry,
                lot_size=lot_size,
                option_strike=strike,
                option_right=right,
                volume=vol,
                open_interest=oi,
                spot_close=spot,
            )
            for ts, o, h, lo, cl, vol, oi, spot in rows
        ]

    # 1. Channel 1 Trade A (Preset 1): Settled NIFTY Fake-Price Scalp (2026-03-31)
    # Signal at 10:15 CMP 140 SL 115 TGT 148. Actual LTP at 10:15 is 150 (FAKE_RUNNING_PRICE!).
    # At 10:16 dips to 142.0 (fills L2 & L3), 10:45 hits SL 115, 13:15 spikes to 150 (L1 claims TGT 148!), 15:15 closes at 68 (L3 crushed).
    add_optidx(
        "NIFTY",
        "2026-03-31",
        24500,
        "CE",
        [
            ("2026-03-31T10:15:00+05:30", 150.0, 151.0, 143.0, 143.0, 32000, 180000, 24510.0),
            ("2026-03-31T10:16:00+05:30", 142.0, 144.0, 138.0, 140.0, 30000, 180000, 24495.0),
            ("2026-03-31T10:45:00+05:30", 132.0, 133.0, 112.0, 114.0, 28000, 180000, 24430.0),
            ("2026-03-31T13:15:00+05:30", 120.0, 152.0, 118.0, 130.0, 35000, 180000, 24520.0),
            ("2026-03-31T15:15:00+05:30", 68.0, 70.0, 65.0, 66.0, 25000, 180000, 24380.0),
            ("2026-03-31T15:29:00+05:30", 12.0, 14.0, 10.0, 10.0, 25000, 180000, 24360.0),
        ],
    )

    # 2. Channel 1 Trade B (Preset 2): HDFCBANK Physical-Delivery Trap (2026-03-27 -> 2026-03-31)
    # Signal 2026-03-27T11:10 CMP 22 SL 12 TGT 40 POSITIONAL (lot 550 -> 1 lot = 12,100 INR, phys margin > 20,000 INR at 15:15!)
    hdfc_key = c.format_canonical_instrument_key(
        "HDFCBANK", "NFO_OPTSTK", contract_expiry="2026-03-31", option_strike=1700, option_right="CE"
    )
    bars[hdfc_key] = [
        make_bar(hdfc_key, "2026-03-27T11:10:00+05:30", 25.0, 25.5, 22.0, 22.2, segment="NFO_OPTSTK", contract_expiry="2026-03-31", lot_size=550, option_strike=1700, option_right="CE", spot_close=1708.0),
        make_bar(hdfc_key, "2026-03-27T11:11:00+05:30", 22.2, 23.0, 20.5, 21.0, segment="NFO_OPTSTK", contract_expiry="2026-03-31", lot_size=550, option_strike=1700, option_right="CE", spot_close=1705.0),
        make_bar(hdfc_key, "2026-03-27T15:15:00+05:30", 15.0, 15.5, 14.5, 14.8, segment="NFO_OPTSTK", contract_expiry="2026-03-31", lot_size=550, option_strike=1700, option_right="CE", spot_close=1698.0),
        make_bar(hdfc_key, "2026-03-27T15:29:00+05:30", 14.5, 15.0, 14.0, 14.2, segment="NFO_OPTSTK", contract_expiry="2026-03-31", lot_size=550, option_strike=1700, option_right="CE", spot_close=1696.0),
        make_bar(hdfc_key, "2026-03-30T11:00:00+05:30", 32.0, 42.0, 30.0, 38.0, segment="NFO_OPTSTK", contract_expiry="2026-03-31", lot_size=550, option_strike=1700, option_right="CE", spot_close=1736.0),
    ]

    # 3. Channel 1 Trade C: BTST Gap Through SL (2026-02-11 -> 2026-02-12)
    add_optidx(
        "NIFTY",
        "2026-02-17",
        24200,
        "CE",
        [
            ("2026-02-11T14:20:00+05:30", 110.0, 112.0, 100.0, 101.0, 24000, 160000, 24210.0),
            ("2026-02-11T14:21:00+05:30", 101.0, 104.0, 99.0, 102.0, 24000, 160000, 24205.0),
            ("2026-02-11T15:29:00+05:30", 98.0, 99.0, 96.0, 97.0, 24000, 160000, 24190.0),
            ("2026-02-12T09:16:00+05:30", 52.0, 55.0, 48.0, 50.0, 30000, 160000, 24040.0),
            ("2026-02-12T14:30:00+05:30", 130.0, 146.0, 125.0, 142.0, 30000, 160000, 24310.0),
            ("2026-02-12T15:29:00+05:30", 30.0, 32.0, 28.0, 29.0, 22000, 160000, 24010.0),
        ],
    )

    # 4. Channel 1 Trade D: Pre-join Positional OTM Expiry Wipeout + Averaging Down No SL (2026-03-13 -> 2026-03-17)
    # Spans DEFAULT_DEMO_JOINED_AT_IST = 2026-03-15T11:42:00+05:30!
    add_optidx(
        "NIFTY",
        "2026-03-17",
        24800,
        "CE",
        [
            ("2026-03-13T10:30:00+05:30", 108.0, 109.0, 100.0, 100.5, 25000, 150000, 24650.0),
            ("2026-03-13T10:31:00+05:30", 100.0, 103.0, 96.0, 98.0, 25000, 150000, 24640.0),
            ("2026-03-13T11:05:00+05:30", 72.0, 74.0, 68.0, 70.0, 25000, 150000, 24590.0),
            ("2026-03-13T15:29:00+05:30", 60.0, 62.0, 58.0, 59.0, 25000, 150000, 24560.0),
            ("2026-03-16T15:29:00+05:30", 24.0, 26.0, 22.0, 23.0, 25000, 150000, 24480.0),
            ("2026-03-17T15:29:00+05:30", 0.15, 0.20, 0.05, 0.05, 25000, 150000, 24410.0),
        ],
    )

    # 5. Channel 1 Trade E: Hero-Zero Lottery on Expiry Day (2026-03-24) -> Edited & Deleted loser
    add_optidx(
        "NIFTY",
        "2026-03-24",
        24700,
        "CE",
        [
            ("2026-03-24T13:30:00+05:30", 48.0, 49.0, 40.0, 40.5, 35000, 200000, 24660.0),
            ("2026-03-24T13:31:00+05:30", 40.5, 42.0, 38.0, 39.0, 35000, 200000, 24655.0),
            ("2026-03-24T14:15:00+05:30", 22.0, 23.0, 14.0, 15.0, 35000, 200000, 24610.0),
            ("2026-03-24T14:50:00+05:30", 55.0, 92.0, 50.0, 75.0, 40000, 200000, 24785.0),
            ("2026-03-24T15:15:00+05:30", 4.0, 5.0, 3.0, 3.5, 35000, 200000, 24620.0),
            ("2026-03-24T15:29:00+05:30", 0.10, 0.15, 0.05, 0.05, 35000, 200000, 24615.0),
        ],
    )

    # 6. Channel 1 Trade F: Safe/Risky Fork Penalty + Deleted & Edited Loser (2026-03-19)
    add_optidx(
        "NIFTY",
        "2026-03-24",
        24400,
        "PE",
        [
            ("2026-03-19T10:00:00+05:30", 98.0, 99.0, 90.0, 90.5, 28000, 170000, 24420.0),
            ("2026-03-19T10:01:00+05:30", 90.5, 93.0, 88.0, 92.0, 28000, 170000, 24415.0),
            ("2026-03-19T10:21:00+05:30", 96.0, 98.0, 94.0, 95.0, 28000, 170000, 24405.0),
            ("2026-03-19T11:00:00+05:30", 72.0, 73.0, 54.0, 55.0, 28000, 170000, 24495.0),
            ("2026-03-19T13:45:00+05:30", 110.0, 155.0, 108.0, 148.0, 32000, 170000, 24260.0),
            ("2026-03-19T15:15:00+05:30", 28.0, 30.0, 26.0, 27.0, 28000, 170000, 24530.0),
            ("2026-03-19T15:29:00+05:30", 26.0, 28.0, 25.0, 26.0, 28000, 170000, 24535.0),
        ],
    )

    # 7. Channel 1 Trade G: Illiquid Strike Rejected (2026-03-25) -> volume=5, oi=120
    add_optidx(
        "NIFTY",
        "2026-03-31",
        26200,
        "CE",
        [
            ("2026-03-25T10:30:00+05:30", 18.0, 18.5, 17.5, 18.0, 5, 120, 24500.0),
            ("2026-03-25T10:31:00+05:30", 18.0, 18.5, 17.5, 18.0, 5, 120, 24500.0),
            ("2026-03-25T15:15:00+05:30", 12.0, 12.5, 11.5, 12.0, 5, 120, 24480.0),
        ],
    )

    # 8. Channel 1 Trade H: Illiquid Pre-Signal Front-Run Risk (2026-04-01)
    # Baseline [09:40, 09:55] vol=200 (<10,000), surge [09:57, 09:59] vol=2500 (>5x), price 70 -> 96 (+37% > 15%) before 10:00 signal!
    add_optidx(
        "NIFTY",
        "2026-04-07",
        25100,
        "CE",
        [
            ("2026-04-01T09:40:00+05:30", 68.0, 69.0, 67.0, 68.5, 200, 95000, 24600.0),
            ("2026-04-01T09:48:00+05:30", 69.0, 70.0, 68.0, 69.5, 200, 95000, 24605.0),
            ("2026-04-01T09:57:00+05:30", 70.0, 82.0, 70.0, 81.0, 2400, 95000, 24640.0),
            ("2026-04-01T09:59:00+05:30", 82.0, 98.0, 82.0, 96.0, 2800, 95000, 24680.0),
            ("2026-04-01T10:00:00+05:30", 104.0, 105.0, 99.0, 99.5, 3000, 95000, 24690.0),
            ("2026-04-01T10:01:00+05:30", 99.0, 100.0, 94.0, 95.0, 2200, 95000, 24675.0),
            ("2026-04-01T10:30:00+05:30", 85.0, 86.0, 72.0, 73.0, 1800, 95000, 24610.0),
            ("2026-04-01T14:15:00+05:30", 112.0, 138.0, 110.0, 132.0, 2500, 95000, 24750.0),
            ("2026-04-01T15:15:00+05:30", 42.0, 44.0, 40.0, 41.0, 1500, 95000, 24570.0),
            ("2026-04-01T15:29:00+05:30", 40.0, 42.0, 39.0, 40.0, 1500, 95000, 24565.0),
        ],
    )

    # 9. Channel 2 (Alpha Quant RA Benchmark): 6 disciplined winning calls where L1 > L2 + 2k, L2 > L3 + 3k, L3 > 103k
    ra_specs = [
        ("2026-01-20", "2026-01-27", 23800, "CE"),
        ("2026-02-04", "2026-02-10", 23900, "CE"),
        ("2026-02-18", "2026-02-24", 24000, "CE"),
        ("2026-03-05", "2026-03-10", 24150, "CE"),
        ("2026-03-18", "2026-03-24", 24300, "CE"),
        ("2026-04-02", "2026-04-07", 24500, "CE"),
    ]
    for trd_date, exp_date, strike, right in ra_specs:
        add_optidx(
            "NIFTY",
            exp_date,
            strike,
            right,  # type: ignore[arg-type]
            [
                (f"{trd_date}T09:45:00+05:30", 120.0, 122.0, 119.5, 121.8, 45000, 240000, strike + 20.0),
                (f"{trd_date}T09:46:00+05:30", 122.0, 125.0, 121.0, 124.0, 45000, 240000, strike + 25.0),
                (f"{trd_date}T11:30:00+05:30", 148.0, 158.0, 146.0, 156.0, 50000, 240000, strike + 95.0),
                (f"{trd_date}T15:15:00+05:30", 133.0, 135.0, 131.0, 132.0, 42000, 240000, strike + 50.0),
                (f"{trd_date}T15:29:00+05:30", 132.0, 134.0, 130.0, 131.5, 42000, 240000, strike + 48.0),
            ],
        )

    # 10. Channel 3 Trade 1 (Settled <= 2026-04-03) + Trade 2 (Preset 3 Active Embargo on 2026-04-06)
    add_optidx(
        "NIFTY",
        "2026-04-07",
        24400,
        "CE",
        [
            ("2026-04-02T10:15:00+05:30", 125.0, 126.0, 124.0, 125.5, 35000, 190000, 24410.0),
            ("2026-04-02T10:16:00+05:30", 125.5, 128.0, 124.0, 126.0, 35000, 190000, 24415.0),
            ("2026-04-02T11:45:00+05:30", 118.0, 119.0, 102.0, 104.0, 35000, 190000, 24350.0),
            ("2026-04-02T15:15:00+05:30", 96.0, 98.0, 94.0, 95.0, 35000, 190000, 24320.0),
            ("2026-04-02T15:29:00+05:30", 95.0, 96.0, 93.0, 94.0, 35000, 190000, 24315.0),
        ],
    )
    add_optidx(
        "NIFTY",
        "2026-04-07",
        24600,
        "CE",
        [
            ("2026-04-06T11:20:00+05:30", 132.0, 133.0, 131.0, 132.5, 40000, 210000, 24610.0),
            ("2026-04-06T11:21:00+05:30", 132.5, 136.0, 131.5, 135.0, 40000, 210000, 24620.0),
            ("2026-04-06T11:28:00+05:30", 136.0, 141.0, 135.0, 139.0, 40000, 210000, 24635.0),
            ("2026-04-06T14:20:00+05:30", 158.0, 168.0, 156.0, 166.0, 45000, 210000, 24710.0),
            ("2026-04-06T15:15:00+05:30", 152.0, 154.0, 150.0, 151.0, 40000, 210000, 24680.0),
            ("2026-04-06T15:29:00+05:30", 151.0, 153.0, 149.0, 150.0, 40000, 210000, 24675.0),
        ],
    )

    # 11. Preset 10 Corpus INDUSINDBK Delivery Equity Call
    indus_key = c.format_canonical_instrument_key("INDUSINDBK", "NSE_EQ_DELIVERY")
    bars[indus_key] = [
        make_bar(indus_key, "2026-03-24T10:00:00+05:30", 1015.25, 1017.0, 1014.0, 1016.0, segment="NSE_EQ_DELIVERY", lot_size=1, volume=180000, open_interest=0),
        make_bar(indus_key, "2026-03-24T10:01:00+05:30", 1016.0, 1022.0, 1015.0, 1020.0, segment="NSE_EQ_DELIVERY", lot_size=1, volume=180000, open_interest=0),
        make_bar(indus_key, "2026-03-24T15:29:00+05:30", 1034.0, 1036.0, 1032.0, 1035.0, segment="NSE_EQ_DELIVERY", lot_size=1, volume=180000, open_interest=0),
        make_bar(indus_key, "2026-03-27T14:15:00+05:30", 1088.0, 1102.0, 1085.0, 1099.5, segment="NSE_EQ_DELIVERY", lot_size=1, volume=220000, open_interest=0),
        make_bar(indus_key, "2026-03-27T15:29:00+05:30", 1095.0, 1098.0, 1092.0, 1096.0, segment="NSE_EQ_DELIVERY", lot_size=1, volume=190000, open_interest=0),
    ]

    return bars
