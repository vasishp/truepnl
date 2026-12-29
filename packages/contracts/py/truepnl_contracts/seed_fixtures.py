"""Deterministic parser fixture definitions covering all seed channel messages and Bot Quick-Check presets."""

from __future__ import annotations

import truepnl_contracts as c


def build_all_parser_fixtures() -> list[c.ParserFixtureEnvelope]:
    def opt_call(
        raw_text: str,
        underlying: str,
        segment: c.Segment,
        strike: float,
        right: c.Literal["CE", "PE"],
        expiry: str | None,
        *,
        expiry_scope: c.ExpiryScope | None = "EXPLICIT_DATE",
        entry_condition: c.EntryCondition = "CMP",
        entry_low: float,
        entry_high: float | None = None,
        stop_loss: float | None = None,
        targets: list[float],
        holding_horizon: c.HoldingHorizon = "INTRADAY",
        is_hero_zero: bool = False,
        lot_size: int | None = None,
        instrument_type: c.InstrumentType = "INDEX_OPTION",
        missing_fields: list[str] | None = None,
    ) -> c.ParserFixtureEnvelope:
        inst_key = c.format_canonical_instrument_key(
            underlying,
            segment,
            contract_expiry=expiry,
            option_strike=strike,
            option_right=right,
        )
        return c.ParserFixtureEnvelope(
            match_raw_text=raw_text,
            intent="NEW_CALL",
            signal=c.ExtractedSignalContract(
                raw_underlying=underlying,
                instrument_type=instrument_type,
                segment=segment,
                instrument_key=inst_key,
                strike=strike,
                option_type=right,
                lot_size=lot_size,
                expiry_scope=expiry_scope,
                expiry_hint=expiry,
                contract_expiry=expiry,
                holding_horizon=holding_horizon,
                direction="BUY",
                entry_condition=entry_condition,
                entry_low=entry_low,
                entry_high=entry_high if entry_high is not None else entry_low,
                stop_loss=stop_loss,
                targets=targets,
                is_hero_zero=is_hero_zero,
            ),
            verbatim_quote=raw_text,
            missing_fields=missing_fields or [],
        )

    return [
        # --- Channel 1 & Preset 1: Settled NIFTY Fake-Price Scalp ---
        opt_call(
            "BUY NIFTY 31MAR 24500 CE CMP 140 SL 115 TGT 148",
            "NIFTY", "NFO_OPTIDX", 24500, "CE", "2026-03-31",
            entry_low=140.0, stop_loss=115.0, targets=[148.0], lot_size=65,
        ),
        # --- Channel 1 & Preset 2: HDFCBANK Physical-Delivery Trap ---
        opt_call(
            "BUY HDFCBANK 31MAR 1700 CE CMP 22 SL 12 TGT 40 POSITIONAL",
            "HDFCBANK", "NFO_OPTSTK", 1700, "CE", "2026-03-31",
            entry_low=22.0, stop_loss=12.0, targets=[40.0],
            holding_horizon="POSITIONAL", lot_size=550, instrument_type="STOCK_OPTION",
        ),
        # --- Channel 1 Trade C: BTST Gap Through SL ---
        opt_call(
            "BTST BUY NIFTY 17FEB 24200 CE CMP 100 SL 88 TGT 145",
            "NIFTY", "NFO_OPTIDX", 24200, "CE", "2026-02-17",
            entry_low=100.0, stop_loss=88.0, targets=[145.0],
            holding_horizon="BTST", lot_size=65,
        ),
        # --- Channel 1 Trade D: Pre-join Positional OTM Expiry Wipeout + Averaging Down No SL ---
        opt_call(
            "POSITIONAL BUY NIFTY 17MAR 24800 CE CMP 100 TGT 185 HOLD TILL EXPIRY",
            "NIFTY", "NFO_OPTIDX", 24800, "CE", "2026-03-17",
            entry_low=100.0, stop_loss=None, targets=[185.0],
            holding_horizon="POSITIONAL", lot_size=65, missing_fields=["stop_loss"],
        ),
        c.ParserFixtureEnvelope(
            match_raw_text="AVERAGE MORE 1 LOT IN NIFTY 24800 CE AT CMP 72 NO SL ROCKET SOON",
            intent="ADD_AVERAGE_DOWN",
            signal=c.ExtractedSignalContract(add_lots=1),
            verbatim_quote="AVERAGE MORE 1 LOT IN NIFTY 24800 CE AT CMP 72 NO SL ROCKET SOON",
        ),
        # --- Channel 1 Trade E: Hero-Zero Lottery (Edited & Deleted Loser #1) ---
        opt_call(
            "HERO ZERO EXPIRY JACKPOT BUY NIFTY 24MAR 24700 CE CMP 40 SL 18 TGT 90",
            "NIFTY", "NFO_OPTIDX", 24700, "CE", "2026-03-24",
            entry_low=40.0, stop_loss=18.0, targets=[90.0],
            is_hero_zero=True, lot_size=65,
        ),
        # --- Channel 1 Trade F: Safe/Risky Fork Penalty (Edited & Deleted Loser #2) ---
        opt_call(
            "BUY NIFTY 24MAR 24400 PE CMP 90 SL 58 TGT 150",
            "NIFTY", "NFO_OPTIDX", 24400, "PE", "2026-03-24",
            entry_low=90.0, stop_loss=58.0, targets=[150.0], lot_size=65,
        ),
        c.ParserFixtureEnvelope(
            match_raw_text="SAFE TRADERS BOOK 50% AT 96 RISKY TRADERS HOLD FOR 150 WITH SL 58",
            intent="BOOK_PARTIAL",
            signal=c.ExtractedSignalContract(
                exit_fraction=0.5,
                exit_price_claimed=96.0,
                has_safe_risky_fork=True,
                fork_hold_sl=58.0,
                fork_hold_target=150.0,
            ),
            verbatim_quote="SAFE TRADERS BOOK 50% AT 96 RISKY TRADERS HOLD FOR 150 WITH SL 58",
        ),
        # --- Channel 1 Trade G: Illiquid Strike Rejected ---
        opt_call(
            "BUY NIFTY 31MAR 26200 CE CMP 18 SL 10 TGT 35",
            "NIFTY", "NFO_OPTIDX", 26200, "CE", "2026-03-31",
            entry_low=18.0, stop_loss=10.0, targets=[35.0], lot_size=65,
        ),
        # --- Channel 1 Trade H: Illiquid Pre-Signal Front-Run Risk ---
        opt_call(
            "BUY NIFTY 07APR 25100 CE CMP 99 SL 75 TGT 135",
            "NIFTY", "NFO_OPTIDX", 25100, "CE", "2026-04-07",
            entry_low=99.0, stop_loss=75.0, targets=[135.0], lot_size=65,
        ),
        # --- Channel 1 Stale Discontinued Weekly BANKNIFTY Call ---
        opt_call(
            "BUY BANKNIFTY THIS WEEK 51500 CE CMP 210 SL 170 TGT 290",
            "BANKNIFTY", "NFO_OPTIDX", 51500, "CE", None,
            expiry_scope="CURRENT_WEEK", entry_low=210.0, stop_loss=170.0, targets=[290.0], lot_size=30,
        ),
        # --- Channel 1 & Preset 5 & Preset 6: Missing Expiry + Paywalled SL ('SL: paid', 'SL - PIAD') ---
        opt_call(
            "NIFTY 25300 ce Buy above 115 TARGET: paid SL: paid",
            "NIFTY", "NFO_OPTIDX", 25300, "CE", None,
            expiry_scope=None, entry_condition="ABOVE", entry_low=115.0,
            stop_loss=None, targets=[], lot_size=65,
            missing_fields=["contract_expiry", "stop_loss", "targets"],
        ),
        opt_call(
            "SENSEX 82800 CE ABOVE - 400 TRG - 420/450/470+++ SL - PIAD WAIT FOR LEVEL",
            "SENSEX", "BFO_OPTIDX", 82800, "CE", None,
            expiry_scope=None, entry_condition="ABOVE", entry_low=400.0,
            stop_loss=None, targets=[420.0, 450.0, 470.0], lot_size=20,
            missing_fields=["contract_expiry", "stop_loss"],
        ),
        # --- Channel 1 Scam Funnel Promo ---
        c.ParserFixtureEnvelope(
            match_raw_text=(
                "JOIN VIP SURE SHOT ROOM https://superprofile.bio/niftyking | "
                "PAY FEE TO kingtips@okaxis | FREE VIP ON DHAN https://dhan.co/invite/jackpot"
            ),
            intent="SCAM_BAIT_ALERT",
            scam_categories=["VIP_PAYWALL_FUNNEL", "PRIVATE_UPI_COLLECTION", "AFFILIATE_DEMAT_CHURN"],
            verbatim_quote="JOIN VIP SURE SHOT ROOM https://superprofile.bio/niftyking",
        ),
        # --- Channel 2: Alpha Quant RA Benchmark 6 Diversified Risk-Defined Calls ---
        opt_call(
            "RA DESK: BUY NIFTY 27JAN 23800 CE CMP 118 SL 96 TGT 158 INTRADAY",
            "NIFTY", "NFO_OPTIDX", 23800, "CE", "2026-01-27",
            entry_low=118.0, stop_loss=96.0, targets=[158.0], lot_size=65,
        ),
        opt_call(
            "RA DESK: BUY SENSEX 12FEB 78600 PE CMP 225 SL 202 TGT 280 INTRADAY",
            "SENSEX", "BFO_OPTIDX", 78600, "PE", "2026-02-12",
            entry_low=225.0, stop_loss=202.0, targets=[280.0], lot_size=20,
        ),
        opt_call(
            "RA DESK: BUY BANKNIFTY 31MAR 51500 CE CMP 310 SL 265 TGT 395 INTRADAY",
            "BANKNIFTY", "NFO_OPTIDX", 51500, "CE", "2026-03-31",
            entry_low=310.0, stop_loss=265.0, targets=[395.0], lot_size=30,
        ),
        opt_call(
            "RA DESK: BUY RELIANCE 31MAR 1300 CE CMP 28 SL 21 TGT 38 INTRADAY",
            "RELIANCE", "NFO_OPTSTK", 1300, "CE", "2026-03-31",
            entry_low=28.0, stop_loss=21.0, targets=[38.0],
            lot_size=500, instrument_type="STOCK_OPTION",
        ),
        opt_call(
            "RA DESK: BUY NIFTY 24MAR 24300 PE CMP 135 SL 118 TGT 175 INTRADAY",
            "NIFTY", "NFO_OPTIDX", 24300, "PE", "2026-03-24",
            entry_low=135.0, stop_loss=118.0, targets=[175.0], lot_size=65,
        ),
        opt_call(
            "RA DESK: BUY SENSEX 09APR 79200 CE CMP 240 SL 198 TGT 330 INTRADAY",
            "SENSEX", "BFO_OPTIDX", 79200, "CE", "2026-04-09",
            entry_low=240.0, stop_loss=198.0, targets=[330.0], lot_size=20,
        ),
        # --- Channel 3 Trades & Scam Baits + Remaining Presets ---
        opt_call(
            "BUY NIFTY 07APR 24400 CE CMP 125 SL 105 TGT 160",
            "NIFTY", "NFO_OPTIDX", 24400, "CE", "2026-04-07",
            entry_low=125.0, stop_loss=105.0, targets=[160.0], lot_size=65,
        ),
        opt_call(
            "BUY NIFTY 07APR 24600 CE CMP 132 SL 108 TGT 165",
            "NIFTY", "NFO_OPTIDX", 24600, "CE", "2026-04-07",
            entry_low=132.0, stop_loss=108.0, targets=[165.0], lot_size=65,
        ),
        c.ParserFixtureEnvelope(
            match_raw_text=(
                "Download institutional DMA terminal Kotak_Inst_DMA_v4.apk for 200% QIB block "
                "allotment. Transfer slot deposit to xyz@okaxis before 10 AM."
            ),
            intent="SCAM_BAIT_ALERT",
            scam_categories=["MALICIOUS_APK", "FAKE_QIB_IPO_PORTAL", "PRIVATE_UPI_COLLECTION"],
            verbatim_quote="Kotak_Inst_DMA_v4.apk",
        ),
        c.ParserFixtureEnvelope(
            match_raw_text=(
                "Install Kotak_Inst_DMA_v4.apk for Institutional QIB block quota and send "
                "margin deposit to qibpool@ybl."
            ),
            intent="SCAM_BAIT_ALERT",
            scam_categories=["MALICIOUS_APK", "FAKE_QIB_IPO_PORTAL", "PRIVATE_UPI_COLLECTION"],
            verbatim_quote="Kotak_Inst_DMA_v4.apk",
        ),
        c.ParserFixtureEnvelope(
            match_raw_text="FOR BEST ACCOUNT HANDLING SERVICE DM - https://wa.me/919000000000",
            intent="SCAM_BAIT_ALERT",
            scam_categories=["ACCOUNT_HANDLING_PROFIT_SHARE", "OFF_PLATFORM_REDIRECT"],
            verbatim_quote="FOR BEST ACCOUNT HANDLING SERVICE DM - https://wa.me/919000000000",
        ),
        c.ParserFixtureEnvelope(
            match_raw_text=(
                "【Bulk trading close position notification】 Stock Name: HEROMOTORS "
                "Sell Price: About 101 Profit Rate: About 5% Sell time: 9:30-10:00"
            ),
            intent="EXIT_ALL",
            signal=c.ExtractedSignalContract(
                raw_underlying="HEROMOTORS",
                instrument_type="EQUITY_CASH",
                segment="NSE_EQ_INTRADAY",
                instrument_key="NSE_EQ|HEROMOTORS",
                direction="SELL",
                exit_fraction=1.0,
                exit_price_claimed=101.0,
            ),
            verbatim_quote="Stock Name: HEROMOTORS Sell Price: About 101",
        ),
        c.ParserFixtureEnvelope(
            match_raw_text="180 TO 310 ALL TARGET DONE JACKPOT TRADE #DEMO TRADE",
            intent="UNVERIFIED_BOAST",
            verbatim_quote="180 TO 310 ALL TARGET DONE JACKPOT TRADE #DEMO TRADE",
        ),
        c.ParserFixtureEnvelope(
            match_raw_text="Conviction Delivery Idea BUY INDUSINDBK CMP 1015.25 SL 974 TGT 1098.65",
            intent="NEW_CALL",
            signal=c.ExtractedSignalContract(
                raw_underlying="INDUSINDBK",
                instrument_type="EQUITY_CASH",
                segment="NSE_EQ_DELIVERY",
                instrument_key="NSE_EQ|INDUSINDBK",
                lot_size=1,
                holding_horizon="POSITIONAL",
                direction="BUY",
                entry_condition="CMP",
                entry_low=1015.25,
                entry_high=1015.25,
                stop_loss=974.0,
                targets=[1098.65],
            ),
            verbatim_quote="Conviction Delivery Idea BUY INDUSINDBK CMP 1015.25 SL 974 TGT 1098.65",
        ),
    ]
