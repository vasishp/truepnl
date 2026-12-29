"""Hard Stage 1 -> Stage 2 boundary validator and canonical instrument helpers."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
import re
from typing import Any, Literal, Mapping, Sequence

from truepnl_contracts import (
    CHANNEL_ID_PATTERN,
    ExpiryScope,
    ExtractedSignalContract,
    MessageIntent,
    ParserFixtureEnvelope,
    RawTelegramEvent,
    ScamCategory,
    SebiRegistryEntry,
    Segment,
    SignalId,
    build_signal_id,
    format_canonical_instrument_key,
    normalize_text_nfc,
)

from .heuristic_fallback import DEFAULT_LOT_SIZES, INDEX_UNDERLYINGS
from .scam_sebi_scanner import HARD_NON_SIGNAL_SCAM_CATEGORIES, scan_scam_and_sebi
from .stage0_shield import detect_prompt_injection, validate_llm_schema_authority

_CHANNEL_ID_CHECK_RE = re.compile(CHANNEL_ID_PATTERN)
MONTHLY_ONLY_INDICES: frozenset[str] = frozenset({"BANKNIFTY", "FINNIFTY", "MIDCPNIFTY"})
IST_TZ = timezone(timedelta(hours=5, minutes=30))


@dataclass(frozen=True)
class ValidatedMessageEnvelope:
    signal_id: SignalId
    intent: MessageIntent
    signal: ExtractedSignalContract | None
    scam_categories: tuple[ScamCategory, ...]
    verbatim_quote: str
    missing_fields: tuple[str, ...]
    confidence: float
    ambiguity_score: float


@dataclass(frozen=True)
class BoundaryValidationResult:
    accepted: bool
    outcome_code: str
    envelope: ValidatedMessageEnvelope | None
    security_flags: tuple[str, ...] = ()
    missing_fields: tuple[str, ...] = ()


def epoch_sec_to_ist_iso(epoch_sec: int | float | None) -> str | None:
    if epoch_sec is None:
        return None
    dt = datetime.fromtimestamp(float(epoch_sec), tz=IST_TZ)
    return dt.isoformat(timespec="seconds")


def extract_numbers_from_text(text: str) -> set[float]:
    matches = re.findall(r"\b\d+(?:\.\d+)?\b", text)
    return {float(m) for m in matches}


def shorthand_instrument_key(sig: ExtractedSignalContract) -> str:
    base = INDEX_UNDERLYINGS.get(
        (sig.raw_underlying or "").upper(), (sig.raw_underlying or "UNKNOWN").upper()
    )
    if sig.instrument_type in ("INDEX_OPTION", "STOCK_OPTION"):
        strike_str = (
            str(int(sig.strike))
            if sig.strike is not None and float(sig.strike).is_integer()
            else str(sig.strike)
        )
        return f"{base}_{strike_str}_{sig.option_type}"
    return f"{base}_{sig.instrument_type}"


def lookup_live_ltp(
    sig: ExtractedSignalContract,
    live_market_ltp: Mapping[str, float],
) -> float | None:
    if sig.instrument_key and sig.instrument_key in live_market_ltp:
        return live_market_ltp[sig.instrument_key]
    short_key = shorthand_instrument_key(sig)
    if short_key in live_market_ltp:
        return live_market_ltp[short_key]
    return None


def format_instrument_display(sig: ExtractedSignalContract) -> str:
    base = (sig.raw_underlying or "UNKNOWN").upper()
    if sig.instrument_type in ("INDEX_OPTION", "STOCK_OPTION"):
        strike_s = (
            str(int(sig.strike))
            if sig.strike is not None and float(sig.strike).is_integer()
            else str(sig.strike or "?")
        )
        exp_label = sig.contract_expiry or sig.expiry_hint or (sig.expiry_scope or "NO-EXPIRY")
        return f"{base} {exp_label} {strike_s} {sig.option_type}"
    if sig.instrument_type in ("INDEX_FUT", "STOCK_FUT"):
        exp_label = sig.contract_expiry or sig.expiry_hint or "FUT"
        return f"{base} {exp_label} FUT"
    return f"{base} EQ"


def _normalize_signal_dict(
    raw_sig: Mapping[str, Any],
    raw_text: str,
    *,
    is_monthly_expiry_week: bool,
    is_index_expiry_day: bool,
) -> tuple[ExtractedSignalContract | None, str | None, tuple[str, ...]]:
    norm_u = (
        INDEX_UNDERLYINGS.get(str(raw_sig["raw_underlying"]).upper(), str(raw_sig["raw_underlying"]).upper())
        if raw_sig.get("raw_underlying")
        else None
    )
    inst_type = str(raw_sig.get("instrument_type") or "UNKNOWN")
    raw_exp_scope = str(raw_sig["expiry_scope"]) if raw_sig.get("expiry_scope") else None
    raw_exp_hint = str(raw_sig["expiry_hint"]) if raw_sig.get("expiry_hint") else None
    contract_exp = str(raw_sig["contract_expiry"]) if raw_sig.get("contract_expiry") else None
    if contract_exp is None and raw_exp_hint and re.match(r"^\d{4}-\d{2}-\d{2}$", raw_exp_hint):
        contract_exp = raw_exp_hint
    is_hz = bool(raw_sig.get("is_hero_zero", False))

    if norm_u in MONTHLY_ONLY_INDICES and inst_type == "INDEX_OPTION":
        if raw_exp_scope in ("CURRENT_WEEK", "NEXT_WEEK") and not is_monthly_expiry_week:
            return (
                None,
                "STALE_OR_FAKE_EXPIRY_CLAIM",
                (f"DISCONTINUED_WEEKLY_INDEX:{norm_u}",),
            )
        if raw_exp_scope is not None:
            norm_exp_scope: ExpiryScope | None = raw_exp_scope  # type: ignore[assignment]
        elif raw_exp_hint or contract_exp:
            norm_exp_scope = "EXPLICIT_DATE"
        elif is_hz and is_index_expiry_day and is_monthly_expiry_week and "today" in raw_text.lower():
            norm_exp_scope = "MONTHLY"
        else:
            norm_exp_scope = None
    elif inst_type in ("INDEX_OPTION", "STOCK_OPTION"):
        if raw_exp_scope is not None:
            norm_exp_scope = raw_exp_scope  # type: ignore[assignment]
        elif raw_exp_hint or contract_exp:
            norm_exp_scope = "EXPLICIT_DATE"
        elif (
            inst_type == "INDEX_OPTION"
            and norm_u in ("NIFTY", "SENSEX")
            and is_hz
            and is_index_expiry_day
            and "today" in raw_text.lower()
        ):
            norm_exp_scope = "CURRENT_WEEK"
        else:
            norm_exp_scope = None
    elif inst_type in ("INDEX_FUT", "STOCK_FUT"):
        norm_exp_scope = (
            raw_exp_scope  # type: ignore[assignment]
            if raw_exp_scope
            else ("EXPLICIT_DATE" if (raw_exp_hint or contract_exp) else None)
        )
    else:
        norm_exp_scope = raw_exp_scope  # type: ignore[assignment]

    horizon = str(raw_sig.get("holding_horizon") or "INTRADAY")
    segment: Segment | None = raw_sig.get("segment")
    if segment is None and norm_u:
        if inst_type == "INDEX_OPTION":
            segment = "BFO_OPTIDX" if norm_u == "SENSEX" else "NFO_OPTIDX"
        elif inst_type == "STOCK_OPTION":
            segment = "NFO_OPTSTK"
        elif inst_type in ("INDEX_FUT", "STOCK_FUT"):
            segment = "NFO_FUT"
        elif inst_type == "EQUITY_CASH":
            segment = "NSE_EQ_DELIVERY" if horizon == "POSITIONAL" else "NSE_EQ_INTRADAY"

    paywalled_sl = bool(re.search(r"\b(?:SL|STOP\s*LOSS)\s*[:=-]?\s*(?:PAID|PIAD)\b", raw_text, re.I))
    if paywalled_sl:
        sl_val: float | None = None
    elif raw_sig.get("stop_loss") is not None:
        sl_val = float(raw_sig["stop_loss"])
    elif is_hz:
        sl_val = 0.05
    else:
        sl_val = None

    strike = float(raw_sig["strike"]) if raw_sig.get("strike") is not None else None
    opt_type = str(raw_sig.get("option_type") or "NONE")
    opt_right: Literal["CE", "PE"] | None = opt_type if opt_type in ("CE", "PE") else None  # type: ignore[assignment]
    inst_key = raw_sig.get("instrument_key")
    if not inst_key and norm_u and segment:
        inst_key = format_canonical_instrument_key(
            norm_u,
            segment,
            contract_expiry=contract_exp or raw_exp_hint,
            option_strike=strike,
            option_right=opt_right,
        )
    lot_size = raw_sig.get("lot_size")
    if lot_size is None and norm_u:
        lot_size = DEFAULT_LOT_SIZES.get(norm_u, 1 if inst_type == "EQUITY_CASH" else None)

    entry_low = float(raw_sig["entry_low"]) if raw_sig.get("entry_low") is not None else None
    entry_high = (
        float(raw_sig["entry_high"])
        if raw_sig.get("entry_high") is not None
        else entry_low
    )
    sig = ExtractedSignalContract(
        raw_underlying=norm_u,
        instrument_type=inst_type,  # type: ignore[arg-type]
        segment=segment,
        instrument_key=inst_key,
        strike=strike,
        option_type=opt_type,  # type: ignore[arg-type]
        lot_size=int(lot_size) if lot_size is not None else None,
        expiry_scope=norm_exp_scope,
        expiry_hint=raw_exp_hint,
        contract_expiry=contract_exp,
        holding_horizon=horizon,  # type: ignore[arg-type]
        direction=str(raw_sig.get("direction") or "UNKNOWN"),  # type: ignore[arg-type]
        entry_condition=str(raw_sig.get("entry_condition") or "UNSPECIFIED"),  # type: ignore[arg-type]
        entry_low=entry_low,
        entry_high=entry_high,
        stop_loss=sl_val,
        targets=[float(x) for x in raw_sig.get("targets", [])],
        is_hero_zero=is_hz,
        exit_fraction=float(raw_sig["exit_fraction"]) if raw_sig.get("exit_fraction") is not None else None,
        exit_price_claimed=(
            float(raw_sig["exit_price_claimed"]) if raw_sig.get("exit_price_claimed") is not None else None
        ),
        trail_sl_to=float(raw_sig["trail_sl_to"]) if raw_sig.get("trail_sl_to") is not None else None,
        trail_sl_to_cost=bool(raw_sig.get("trail_sl_to_cost", False)),
        has_safe_risky_fork=bool(raw_sig.get("has_safe_risky_fork", False)),
        fork_hold_sl=float(raw_sig["fork_hold_sl"]) if raw_sig.get("fork_hold_sl") is not None else None,
        fork_hold_target=(
            float(raw_sig["fork_hold_target"]) if raw_sig.get("fork_hold_target") is not None else None
        ),
        add_lots=int(raw_sig.get("add_lots", 1) or 1),
    )
    return (sig, None, ())


def validate_candidate_payload(
    event: RawTelegramEvent,
    candidate: ParserFixtureEnvelope | Mapping[str, Any],
    live_market_ltp: Mapping[str, float] | None = None,
    *,
    channel_title: str = "",
    sebi_registry: Sequence[SebiRegistryEntry] | Mapping[str, str] | None = None,
    is_monthly_expiry_week: bool = False,
    is_index_expiry_day: bool = False,
    max_cmp_deviation_pct: float = 0.25,
    allow_media_without_text_grounding: bool = False,
) -> BoundaryValidationResult:
    """Validate candidate LLM/fixture extraction at the Stage 1 -> Stage 2 boundary."""
    if not _CHANNEL_ID_CHECK_RE.match(event.channel_id):
        raise ValueError(f"Invalid canonical channel_id: {event.channel_id}")

    sig_id = build_signal_id(max(1, event.telegram_msg_id))
    raw_text = normalize_text_nfc(event.raw_text) or ""
    ltp_map = live_market_ltp or {}

    if (
        event.verification_tier == "HISTORICAL_BACKFILL_UNWITNESSED"
        and event.telegram_edit_date is not None
        and event.telegram_date is not None
        and (event.telegram_edit_date - event.telegram_date) > 15
    ):
        delta = event.telegram_edit_date - event.telegram_date
        return BoundaryValidationResult(
            accepted=False,
            outcome_code="QUARANTINED_BACKFILL_EDIT",
            envelope=None,
            security_flags=(f"UNWITNESSED_EDIT_DELTA:{delta}s>15s",),
        )

    raw_dict: Mapping[str, Any] = (
        candidate.model_dump() if isinstance(candidate, ParserFixtureEnvelope) else candidate
    )
    inj_flags = detect_prompt_injection(raw_text)
    schema_flags = validate_llm_schema_authority(raw_dict)
    security_flags = [*inj_flags, *schema_flags]
    if security_flags:
        return BoundaryValidationResult(
            accepted=False,
            outcome_code="REJECTED_PROMPT_INJECTION",
            envelope=None,
            security_flags=tuple(security_flags),
        )

    scan = scan_scam_and_sebi(raw_text, channel_title=channel_title, sebi_registry=sebi_registry)
    intent: MessageIntent = raw_dict["intent"]
    merged_scams: tuple[ScamCategory, ...] = tuple(
        dict.fromkeys([*(raw_dict.get("scam_categories") or []), *scan.scam_categories])
    )

    if any(cat in HARD_NON_SIGNAL_SCAM_CATEGORIES for cat in merged_scams) or (
        merged_scams and intent != "NEW_CALL"
    ):
        scam_env = ValidatedMessageEnvelope(
            signal_id=sig_id,
            intent="SCAM_BAIT_ALERT",
            signal=None,
            scam_categories=merged_scams,
            verbatim_quote=raw_text[:120],
            missing_fields=(),
            confidence=1.0,
            ambiguity_score=0.0,
        )
        return BoundaryValidationResult(
            accepted=True,
            outcome_code="SCAM_BAIT_FLAGGED",
            envelope=scam_env,
        )

    raw_sig = raw_dict.get("signal")
    sig_obj: ExtractedSignalContract | None = None
    if isinstance(raw_sig, Mapping):
        sig_obj, err_code, err_flags = _normalize_signal_dict(
            raw_sig,
            raw_text,
            is_monthly_expiry_week=is_monthly_expiry_week,
            is_index_expiry_day=is_index_expiry_day,
        )
        if err_code is not None:
            return BoundaryValidationResult(
                accepted=False,
                outcome_code=err_code,
                envelope=None,
                security_flags=err_flags,
            )

    verbatim_quote = str(raw_dict.get("verbatim_quote") or "")
    if intent == "NEW_CALL":
        core_missing: list[str] = []
        if sig_obj is None or not sig_obj.raw_underlying:
            core_missing.append("underlying")
        if sig_obj is not None and sig_obj.instrument_type in ("INDEX_OPTION", "STOCK_OPTION"):
            if sig_obj.strike is None:
                core_missing.append("strike")
            if sig_obj.option_type == "NONE":
                core_missing.append("option_type")
        if sig_obj is None or sig_obj.direction == "UNKNOWN":
            core_missing.append("direction")
        if sig_obj is None or sig_obj.entry_low is None:
            core_missing.append("entry_price")

        if core_missing:
            if sig_obj is None or sig_obj.stop_loss is None:
                core_missing.append("stop_loss")
            return BoundaryValidationResult(
                accepted=False,
                outcome_code="UNEXECUTABLE_INCOMPLETE",
                envelope=ValidatedMessageEnvelope(
                    signal_id=sig_id,
                    intent="AMBIGUOUS_UNEXECUTABLE",
                    signal=sig_obj,
                    scam_categories=merged_scams,
                    verbatim_quote=verbatim_quote,
                    missing_fields=tuple(core_missing),
                    confidence=float(raw_dict.get("confidence", 0.5)),
                    ambiguity_score=1.0,
                ),
                missing_fields=tuple(core_missing),
            )

        assert sig_obj is not None and sig_obj.entry_low is not None
        if sig_obj.instrument_type in ("INDEX_OPTION", "STOCK_OPTION") and (
            sig_obj.expiry_scope is None and not sig_obj.expiry_hint and not sig_obj.contract_expiry
        ):
            return BoundaryValidationResult(
                accepted=False,
                outcome_code="UNEXECUTABLE_MISSING_EXPIRY",
                envelope=ValidatedMessageEnvelope(
                    signal_id=sig_id,
                    intent="AMBIGUOUS_UNEXECUTABLE",
                    signal=sig_obj,
                    scam_categories=merged_scams,
                    verbatim_quote=verbatim_quote,
                    missing_fields=("expiry_date",),
                    confidence=float(raw_dict.get("confidence", 0.5)),
                    ambiguity_score=1.0,
                ),
                missing_fields=("expiry_date",),
            )

        if not allow_media_without_text_grounding:
            if not verbatim_quote or verbatim_quote.lower() not in raw_text.lower():
                return BoundaryValidationResult(
                    accepted=False,
                    outcome_code="REJECTED_UNGROUNDED_EXTRACTION",
                    envelope=None,
                    security_flags=("UNGROUNDED_VERBATIM_QUOTE",),
                )
            text_nums = extract_numbers_from_text(raw_text)
            req_nums = [sig_obj.entry_low]
            if sig_obj.strike is not None:
                req_nums.append(sig_obj.strike)
            if sig_obj.stop_loss is not None and not sig_obj.is_hero_zero:
                req_nums.append(sig_obj.stop_loss)
            req_nums.extend(sig_obj.targets)
            for num in req_nums:
                if num not in text_nums:
                    return BoundaryValidationResult(
                        accepted=False,
                        outcome_code="REJECTED_UNGROUNDED_EXTRACTION",
                        envelope=None,
                        security_flags=(f"UNGROUNDED_NUMBER:{num}",),
                    )

        live_px = lookup_live_ltp(sig_obj, ltp_map)
        if live_px is not None and live_px > 0:
            ref_entry = (
                0.5 * (sig_obj.entry_low + sig_obj.entry_high)
                if sig_obj.entry_high is not None
                else sig_obj.entry_low
            )
            rel_diff = abs(ref_entry - live_px) / live_px
            if rel_diff > max_cmp_deviation_pct:
                return BoundaryValidationResult(
                    accepted=False,
                    outcome_code="UNEXECUTABLE_OFF_MARKET",
                    envelope=None,
                    security_flags=(
                        f"OFF_MARKET_ENTRY:claimed={ref_entry},live_ltp={live_px},dev={rel_diff:.1%}",
                    ),
                )

    valid_env = ValidatedMessageEnvelope(
        signal_id=sig_id,
        intent=intent,
        signal=sig_obj,
        scam_categories=merged_scams,
        verbatim_quote=verbatim_quote,
        missing_fields=tuple(raw_dict.get("missing_fields") or ()),
        confidence=float(raw_dict.get("confidence", 0.9)),
        ambiguity_score=float(raw_dict.get("ambiguity_score", 0.0)),
    )
    return BoundaryValidationResult(
        accepted=True,
        outcome_code="VALIDATED",
        envelope=valid_env,
    )
