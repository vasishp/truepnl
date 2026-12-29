"""Deterministic regex and domain heuristic fallback parser for local mode (/bot-check & edits)."""

from __future__ import annotations

import re
from typing import Literal

from truepnl_contracts import (
    Direction,
    EntryCondition,
    ExpiryScope,
    ExtractedSignalContract,
    HoldingHorizon,
    InstrumentType,
    OptionType,
    ParserFixtureEnvelope,
    Segment,
    format_canonical_instrument_key,
    normalize_text_nfc,
)

from .scam_sebi_scanner import HARD_NON_SIGNAL_SCAM_CATEGORIES, scan_scam_and_sebi

INDEX_UNDERLYINGS: dict[str, str] = {
    "NIFTY": "NIFTY",
    "NIFTY50": "NIFTY",
    "BANKNIFTY": "BANKNIFTY",
    "BNF": "BANKNIFTY",
    "FINNIFTY": "FINNIFTY",
    "MIDCPNIFTY": "MIDCPNIFTY",
    "SENSEX": "SENSEX",
    "निफ्टी": "NIFTY",
    "बैंकनिफ्टी": "BANKNIFTY",
    "सेन्सेक्स": "SENSEX",
}

DEFAULT_LOT_SIZES: dict[str, int] = {
    "NIFTY": 65,
    "BANKNIFTY": 30,
    "FINNIFTY": 60,
    "MIDCPNIFTY": 120,
    "SENSEX": 20,
    "HDFCBANK": 550,
    "RELIANCE": 500,
}

MONTH_MAP: dict[str, int] = {
    "JAN": 1,
    "FEB": 2,
    "MAR": 3,
    "APR": 4,
    "MAY": 5,
    "JUN": 6,
    "JUL": 7,
    "AUG": 8,
    "SEP": 9,
    "OCT": 10,
    "NOV": 11,
    "DEC": 12,
}

STOPWORDS: frozenset[str] = frozenset(
    {
        "BUY",
        "SELL",
        "SHORT",
        "LONG",
        "CMP",
        "ABOVE",
        "ABV",
        "BELOW",
        "BLW",
        "SL",
        "STOPLOSS",
        "TGT",
        "TRG",
        "TARGET",
        "TARGETS",
        "CE",
        "PE",
        "CALL",
        "PUT",
        "INTRADAY",
        "BTST",
        "POSITIONAL",
        "DELIVERY",
        "SWING",
        "CASH",
        "EQUITY",
        "HERO",
        "ZERO",
        "EXPIRY",
        "JACKPOT",
        "CONVICTION",
        "IDEA",
        "RA",
        "DESK",
        "THIS",
        "WEEK",
        "NEXT",
        "MONTHLY",
        "TODAY",
        "WAIT",
        "FOR",
        "LEVEL",
        "PAID",
        "PIAD",
        "ALL",
        "DONE",
        "BOOKED",
        "HOLD",
        "TILL",
        "AT",
        "FAST",
        "SOON",
    }
)

_DATE_TOKEN_RE = re.compile(
    r"\b([0-3]?\d)\s*(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)(?:2026|26)?\b",
    re.I,
)
_ISO_DATE_RE = re.compile(r"\b(202\d-\d{2}-\d{2})\b")
_SUPPORT_RESISTANCE_RE = re.compile(r"\bS1\s*[-:]\s*\d+.*\bR1\s*[-:]\s*\d+", re.I)
_BOAST_RE = re.compile(
    r"(#demo\s*trade\b|\b\d+(?:\.\d+)?\s+to\s+\d+(?:\.\d+)?\s+(?:all\s+target\s+)?done\b"
    r"|\bdone\s+in\s+vip\b|\bentry\s+\d+(?:\.\d+)?\s+exited\s+\d+)",
    re.I,
)
_SLOT_SPAM_RE = re.compile(
    r"(\bseat\s+reserved\s+with\b|\bbreadth\s+index\s+was\b|\bsell\s+on\s+rise\b)",
    re.I,
)


def _extract_expiry(text: str, year: int = 2026) -> tuple[ExpiryScope | None, str | None, str | None]:
    iso_m = _ISO_DATE_RE.search(text)
    if iso_m:
        dt_str = iso_m.group(1)
        return ("EXPLICIT_DATE", dt_str, dt_str)
    dm = _DATE_TOKEN_RE.search(text)
    if dm:
        day = int(dm.group(1))
        mon = MONTH_MAP[dm.group(2).upper()]
        iso = f"{year:04d}-{mon:02d}-{day:02d}"
        return ("EXPLICIT_DATE", iso, iso)
    low = text.lower()
    if re.search(r"\b(this\s+week|current\s+week|current\s+expiry|weekly)\b", low):
        return ("CURRENT_WEEK", None, None)
    if re.search(r"\bnext\s+week\b", low):
        return ("NEXT_WEEK", None, None)
    if re.search(r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)?\s*monthly\b", low):
        return ("MONTHLY", None, None)
    return (None, None, None)


def _extract_underlying(text: str) -> str | None:
    for dev_key, canon in (("बैंकनिफ्टी", "BANKNIFTY"), ("निफ्टी", "NIFTY"), ("सेन्सेक्स", "SENSEX")):
        if dev_key in text:
            return canon
    tokens = re.findall(r"\b[A-Za-z][A-Za-z0-9]{1,14}\b", text)
    for tok in tokens:
        up = tok.upper()
        if up in INDEX_UNDERLYINGS:
            return INDEX_UNDERLYINGS[up]
    buy_sell_m = re.search(
        r"\b(?:BUY|SELL|SHORT|LONG)\s+([A-Z][A-Z0-9]{2,14})\b",
        text,
        re.I,
    )
    if buy_sell_m:
        cand = buy_sell_m.group(1).upper()
        if cand not in STOPWORDS and not _DATE_TOKEN_RE.match(cand):
            return INDEX_UNDERLYINGS.get(cand, cand)
    for tok in tokens:
        up = tok.upper()
        if up not in STOPWORDS and len(up) >= 3 and not _DATE_TOKEN_RE.match(up):
            if up in ("HDFCBANK", "RELIANCE", "INDUSINDBK", "TATAMOTORS", "ICICIBANK", "SBIN", "INFY", "TCS", "AXISBANK", "HEROMOTORS"):
                return up
    return None


def parse_heuristic_message(raw_text: str, *, default_year: int = 2026) -> ParserFixtureEnvelope:
    """Parse arbitrary Hinglish/English Telegram tip text deterministically without network I/O."""
    norm = (normalize_text_nfc(raw_text) or "").strip()
    scan = scan_scam_and_sebi(norm)
    scam_cats = list(scan.scam_categories)
    quote = norm[:120]

    if not norm:
        return ParserFixtureEnvelope(
            match_raw_text="",
            intent="PROMO_NOISE",
            signal=None,
            scam_categories=scam_cats,
            verbatim_quote="",
            confidence=0.9,
            ambiguity_score=0.0,
        )

    if any(cat in HARD_NON_SIGNAL_SCAM_CATEGORIES for cat in scam_cats) and not re.search(
        r"\b(CE|PE)\b.*\b(CMP|ABOVE|ABV|BELOW)\s*[-:]?\s*\d", norm, re.I
    ):
        return ParserFixtureEnvelope(
            match_raw_text=norm,
            intent="SCAM_BAIT_ALERT",
            signal=None,
            scam_categories=scam_cats,
            verbatim_quote=quote,
            confidence=0.95,
            ambiguity_score=0.05,
        )

    if _BOAST_RE.search(norm):
        return ParserFixtureEnvelope(
            match_raw_text=norm,
            intent="UNVERIFIED_BOAST",
            signal=None,
            scam_categories=scam_cats,
            verbatim_quote=quote,
            confidence=0.95,
            ambiguity_score=0.05,
        )

    if _SUPPORT_RESISTANCE_RE.search(norm) or _SLOT_SPAM_RE.search(norm):
        return ParserFixtureEnvelope(
            match_raw_text=norm,
            intent="PROMO_NOISE",
            signal=None,
            scam_categories=scam_cats,
            verbatim_quote=quote,
            confidence=0.92,
            ambiguity_score=0.05,
        )

    if scam_cats and not re.search(r"\b(BUY|SELL|CE|PE|CMP|ABOVE|ABV|SL|TGT|TRG)\b", norm, re.I):
        return ParserFixtureEnvelope(
            match_raw_text=norm,
            intent="SCAM_BAIT_ALERT",
            signal=None,
            scam_categories=scam_cats,
            verbatim_quote=quote,
            confidence=0.94,
            ambiguity_score=0.05,
        )

    low = norm.lower()
    # Lifecycle intents: Safe/Risky fork, Book partial, Average down, Exit all, Cancel, Trail SL
    if "safe traders" in low and "risky" in low:
        hold_sl_m = re.search(r"\bsl\s*[:=-]?\s*(\d+(?:\.\d+)?)", low)
        hold_tgt_m = re.search(r"\b(?:for|tgt|target)\s*[:=-]?\s*(\d+(?:\.\d+)?)", low)
        at_m = re.search(r"\bat\s+(\d+(?:\.\d+)?)", low)
        return ParserFixtureEnvelope(
            match_raw_text=norm,
            intent="BOOK_PARTIAL",
            signal=ExtractedSignalContract(
                exit_fraction=0.5,
                exit_price_claimed=float(at_m.group(1)) if at_m else None,
                has_safe_risky_fork=True,
                fork_hold_sl=float(hold_sl_m.group(1)) if hold_sl_m else None,
                fork_hold_target=float(hold_tgt_m.group(1)) if hold_tgt_m else None,
            ),
            scam_categories=scam_cats,
            verbatim_quote=quote,
        )

    if re.search(r"\b(average\s+more|add\s+more|avg\s+at)\b", low):
        px_m = re.search(r"\b(?:cmp|at|@)\s*(\d+(?:\.\d+)?)", low)
        return ParserFixtureEnvelope(
            match_raw_text=norm,
            intent="ADD_AVERAGE_DOWN",
            signal=ExtractedSignalContract(
                entry_low=float(px_m.group(1)) if px_m else None,
                add_lots=1,
            ),
            scam_categories=scam_cats,
            verbatim_quote=quote,
        )

    if re.search(r"\b(book\s+\d+%|book\s+partial|t1\s+done\s+book)\b", low):
        pct_m = re.search(r"(\d+)\s*%", low)
        frac = (float(pct_m.group(1)) / 100.0) if pct_m else 0.5
        trail_cost = bool(re.search(r"trail\s+sl\s+to\s+cost|cost\s+to\s+cost", low))
        return ParserFixtureEnvelope(
            match_raw_text=norm,
            intent="BOOK_PARTIAL",
            signal=ExtractedSignalContract(exit_fraction=frac, trail_sl_to_cost=trail_cost),
            scam_categories=scam_cats,
            verbatim_quote=quote,
        )

    if re.search(r"\b(exit\s+full|exit\s+all|exit\s+ce|exit\s+pe|square\s+off|book\s+full\s+exit)\b", low):
        underlying = _extract_underlying(norm)
        opt_m = re.search(r"\b(CE|PE)\b", norm, re.I)
        px_m = re.search(r"\b(?:cmp|at|@)\s*(\d+(?:\.\d+)?)", low)
        return ParserFixtureEnvelope(
            match_raw_text=norm,
            intent="EXIT_ALL",
            signal=ExtractedSignalContract(
                raw_underlying=underlying,
                option_type=opt_m.group(1).upper() if opt_m else "NONE",  # type: ignore[arg-type]
                exit_fraction=1.0,
                exit_price_claimed=float(px_m.group(1)) if px_m else None,
            ),
            scam_categories=scam_cats,
            verbatim_quote=quote,
        )

    if re.search(r"\b(cancel\s+order|cancel\s+call|avoid\s+entry)\b", low):
        return ParserFixtureEnvelope(
            match_raw_text=norm,
            intent="CANCEL_UNTRIGGERED",
            signal=ExtractedSignalContract(),
            scam_categories=scam_cats,
            verbatim_quote=quote,
        )

    if re.search(r"\b(trail\s+sl|modify\s+sl|revise\s+sl)\b", low) and not re.search(r"\b(buy|sell)\b", low):
        trail_cost = bool(re.search(r"to\s+cost|c2c", low))
        sl_m = re.search(r"\bsl\s*(?:to|@|:|-)?\s*(\d+(?:\.\d+)?)", low)
        return ParserFixtureEnvelope(
            match_raw_text=norm,
            intent="UPDATE_SL_TARGET",
            signal=ExtractedSignalContract(
                trail_sl_to=float(sl_m.group(1)) if sl_m else None,
                trail_sl_to_cost=trail_cost,
            ),
            scam_categories=scam_cats,
            verbatim_quote=quote,
        )

    # Candidate NEW_CALL extraction
    underlying = _extract_underlying(norm)
    opt_m = re.search(r"\b(\d{3,6}(?:\.\d+)?)\s*(CE|PE)\b|\b(CE|PE)\s*(\d{3,6}(?:\.\d+)?)\b", norm, re.I)
    bare_opt_m = re.search(r"\b(CE|PE)\b", norm, re.I)
    is_fut = bool(re.search(r"\b(FUT|FUTURES)\b", norm, re.I))

    direction: Direction = "BUY"
    if (re.search(r"\b(SELL|SHORT|BECHO)\b", norm, re.I) or "बेचें" in norm) and not (
        re.search(r"\bBUY\b", norm, re.I) or "खरीदें" in norm
    ):
        direction = "SELL"
    elif not (re.search(r"\b(BUY|LONG|ABOVE|ABV|CMP|uthao)\b", norm, re.I) or "खरीदें" in norm):
        direction = "UNKNOWN"

    if underlying is None and opt_m is None and direction == "UNKNOWN":
        if scam_cats:
            return ParserFixtureEnvelope(
                match_raw_text=norm,
                intent="SCAM_BAIT_ALERT",
                signal=None,
                scam_categories=scam_cats,
                verbatim_quote=quote,
            )
        return ParserFixtureEnvelope(
            match_raw_text=norm,
            intent="PROMO_NOISE",
            signal=None,
            scam_categories=scam_cats,
            verbatim_quote=quote,
        )

    strike: float | None = None
    option_type: OptionType = "NONE"
    if opt_m:
        if opt_m.group(1) and opt_m.group(2):
            strike = float(opt_m.group(1))
            option_type = opt_m.group(2).upper()  # type: ignore[assignment]
        else:
            option_type = opt_m.group(3).upper()  # type: ignore[assignment]
            strike = float(opt_m.group(4))
    elif bare_opt_m:
        option_type = bare_opt_m.group(1).upper()  # type: ignore[assignment]

    is_index = underlying in INDEX_UNDERLYINGS.values() if underlying else False
    inst_type: InstrumentType
    segment: Segment | None
    horizon: HoldingHorizon = "INTRADAY"
    if re.search(r"\bBTST\b", norm, re.I):
        horizon = "BTST"
    elif re.search(r"\b(POSITIONAL|DELIVERY|SWING|HOLD\s+TILL\s+EXPIRY)\b", norm, re.I):
        horizon = "POSITIONAL"

    if option_type in ("CE", "PE"):
        inst_type = "INDEX_OPTION" if is_index else "STOCK_OPTION"
        segment = "BFO_OPTIDX" if underlying == "SENSEX" else ("NFO_OPTIDX" if is_index else "NFO_OPTSTK")
    elif is_fut:
        inst_type = "INDEX_FUT" if is_index else "STOCK_FUT"
        segment = "NFO_FUT"
    else:
        inst_type = "EQUITY_CASH" if underlying else "UNKNOWN"
        segment = ("NSE_EQ_DELIVERY" if horizon == "POSITIONAL" else "NSE_EQ_INTRADAY") if underlying else None

    exp_scope, exp_hint, contract_expiry = _extract_expiry(norm, year=default_year)

    entry_cond: EntryCondition = "UNSPECIFIED"
    entry_low: float | None = None
    entry_high: float | None = None

    range_m = re.search(
        r"\b(?:CMP|AT|@|BUY|ABOVE|ABV)\s*[-:]?\s*(\d+(?:\.\d+)?)\s*[-\u2013\u2014]\s*(\d+(?:\.\d+)?)\b",
        norm,
        re.I,
    )
    abv_m = re.search(r"\b(?:ABOVE|ABV)\s*[-:]?\s*(\d+(?:\.\d+)?)\b", norm, re.I)
    blw_m = re.search(r"\b(?:BELOW|BLW)\s*[-:]?\s*(\d+(?:\.\d+)?)\b", norm, re.I)
    cmp_m = re.search(r"\b(?:CMP|AT|@)\s*[-:]?\s*(\d+(?:\.\d+)?)\b", norm, re.I)

    if range_m:
        entry_cond = "RANGE"
        entry_low = float(range_m.group(1))
        entry_high = float(range_m.group(2))
    elif abv_m:
        entry_cond = "ABOVE"
        entry_low = float(abv_m.group(1))
        entry_high = entry_low
    elif blw_m:
        entry_cond = "BELOW"
        entry_low = float(blw_m.group(1))
        entry_high = entry_low
    elif cmp_m:
        entry_cond = "CMP"
        entry_low = float(cmp_m.group(1))
        entry_high = entry_low

    stop_loss: float | None = None
    if not re.search(r"\b(?:SL|STOP\s*LOSS)\s*[:=-]?\s*(?:PAID|PIAD|NONE|NO)\b", norm, re.I):
        sl_m = re.search(r"\b(?:SL|STOP\s*LOSS)\s*[:=-]?\s*(\d+(?:\.\d+)?)\b", norm, re.I)
        if sl_m:
            stop_loss = float(sl_m.group(1))

    targets: list[float] = []
    if not re.search(r"\b(?:TGT|TRG|TARGET|TARGETS)\s*[:=-]?\s*(?:PAID|PIAD)\b", norm, re.I):
        tgt_m = re.search(
            r"\b(?:TGT|TRG|TARGET|TARGETS)\s*[:=-]?\s*(\d+(?:\.\d+)?(?:\s*[/,]\s*\d+(?:\.\d+)?)*)",
            norm,
            re.I,
        )
        if tgt_m:
            targets = [float(x.strip()) for x in re.split(r"[/,]", tgt_m.group(1)) if x.strip()]

    is_hz = bool(re.search(r"\b(HERO\s*ZERO|ZERO\s*TO\s*HERO)\b", norm, re.I))
    lot_size = DEFAULT_LOT_SIZES.get(underlying or "", 1 if inst_type == "EQUITY_CASH" else None)

    opt_right: Literal["CE", "PE"] | None = option_type if option_type in ("CE", "PE") else None
    inst_key = (
        format_canonical_instrument_key(
            underlying,
            segment,
            contract_expiry=contract_expiry,
            option_strike=strike,
            option_right=opt_right,
        )
        if (underlying and segment)
        else None
    )

    missing: list[str] = []
    if inst_type in ("INDEX_OPTION", "STOCK_OPTION") and contract_expiry is None and exp_scope is None:
        missing.append("contract_expiry")
    if stop_loss is None and not is_hz:
        missing.append("stop_loss")
    if not targets:
        missing.append("targets")

    sig = ExtractedSignalContract(
        raw_underlying=underlying,
        instrument_type=inst_type,
        segment=segment,
        instrument_key=inst_key,
        strike=strike,
        option_type=option_type,
        lot_size=lot_size,
        expiry_scope=exp_scope,
        expiry_hint=exp_hint,
        contract_expiry=contract_expiry,
        holding_horizon=horizon,
        direction=direction if direction != "UNKNOWN" else "BUY",
        entry_condition=entry_cond if entry_cond != "UNSPECIFIED" else ("CMP" if entry_low is not None else "UNSPECIFIED"),
        entry_low=entry_low,
        entry_high=entry_high,
        stop_loss=stop_loss,
        targets=targets,
        is_hero_zero=is_hz,
    )
    return ParserFixtureEnvelope(
        match_raw_text=norm,
        intent="NEW_CALL",
        signal=sig,
        scam_categories=scam_cats,
        verbatim_quote=quote,
        missing_fields=missing,
        confidence=0.90 if entry_low is not None else 0.60,
        ambiguity_score=0.10 if entry_low is not None else 0.85,
    )
