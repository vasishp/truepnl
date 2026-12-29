"""Canonical frozen contracts, branded ID validators, statutory constants, and seed loaders."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import unicodedata
from typing import Annotated, Any, Literal, Union

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    model_validator,
)

SCHEMA_VERSION: int = 1
PARSE_SCHEMA_VERSION: int = 1
GENESIS_HASH: str = "0" * 64
TELEGRAM_BOT_API_CHANNEL_OFFSET: int = -1_000_000_000_000

DEFAULT_LOCAL_REF_CLOCK_IST: str = "2026-04-06T11:30:00+05:30"
DEFAULT_DEMO_JOINED_AT_IST: str = "2026-03-15T11:42:00+05:30"
SENTINEL_OPEN_EMBARGO_IST: str = "2099-12-31T15:45:00+05:30"

CONTRACTS_ROOT_DIR: Path = Path(__file__).resolve().parents[2]
DEFAULT_SCHEMAS_DIR: Path = CONTRACTS_ROOT_DIR / "schemas"
DEFAULT_SEEDS_DIR: Path = Path(
    os.environ.get("TRUEPNL_SEEDS_DIR", str(CONTRACTS_ROOT_DIR / "seeds"))
)

SEED_CHANNEL_IDS: tuple[str, ...] = (
    "tg_1987654321",
    "tg_1845120987",
    "tg_1770043210",
    "tg_1600000001",
)

CHANNEL_ID_PATTERN: str = r"^tg_[1-9][0-9]{4,18}$"
EVENT_ID_PATTERN: str = (
    r"^([1-9][0-9]*_(MESSAGE_CREATED|MESSAGE_DELETED)_0"
    r"|[1-9][0-9]*_MESSAGE_EDITED_[1-9][0-9]*"
    r"|0_AUDIT_GAP_DETECTED_[1-9][0-9]*"
    r"|0_CHANNEL_BIO_UPDATED_[0-9]+_[0-9a-f]{12})$"
)
SIGNAL_ID_PATTERN: str = r"^[1-9][0-9]*_v[1-9][0-9]*$"
TRADE_ID_PATTERN: str = r"^trd_tg_[1-9][0-9]{4,18}_[1-9][0-9]*_v[1-9][0-9]*$"
SEBI_REG_NO_PATTERN: str = r"^IN[HA][0-9]{9}$"

_CHANNEL_ID_RE = re.compile(CHANNEL_ID_PATTERN)
_EVENT_ID_RE = re.compile(EVENT_ID_PATTERN)
_SIGNAL_ID_RE = re.compile(SIGNAL_ID_PATTERN)
_TRADE_ID_RE = re.compile(TRADE_ID_PATTERN)
_SEBI_REG_RE = re.compile(SEBI_REG_NO_PATTERN)

STATUTORY_DISCLAIMER_TEXT: str = (
    "Simulated paper-trade audit of historical messaging claims using standardized NSE/BSE lot sizes, "
    "brokerage, STT, and slippage rules. TrueP&L is an independent consumer fraud-detection software utility, "
    "NOT a SEBI-registered Research Analyst (INH), Investment Adviser (INA), or SEBI-recognized Past Risk and "
    "Return Verification Agency (PaRRVA). Nothing on this platform constitutes investment advice or a "
    "recommendation to buy, sell, or follow any channel."
)

BNS356_FORBIDDEN_PATTERNS: tuple[str, ...] = (
    r"\bscammer(s)?\b",
    r"\bfraudster(s)?\b",
    r"\bcriminal(s)?\b",
    r"\bcrook(s)?\b",
    r"\bthief\b",
    r"\bconman\b",
    r"\bfake advisor\b",
    r"\bcaught lying\b",
    r"\bfraud\b(?!-detection|-audit)",
)

_COMPILED_BNS356_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (pat, re.compile(pat, re.IGNORECASE)) for pat in BNS356_FORBIDDEN_PATTERNS
)


def find_bns356_violations(text: str) -> list[str]:
    """Return all BNS Section 356 forbidden epithet matches in text."""
    matches: list[str] = []
    for raw_pat, compiled in _COMPILED_BNS356_PATTERNS:
        found = compiled.search(text)
        if found is not None:
            matches.append(f"{raw_pat}:{found.group(0)}")
    return matches


def assert_bns356_compliant(text: str) -> str:
    """Validate that user-facing telemetry text contains zero BNS Section 356 epithets."""
    violations = find_bns356_violations(text)
    if violations:
        raise ValueError(f"BNS Section 356 forbidden phrasing detected: {violations}")
    return text


def normalize_text_nfc(value: str | None) -> str | None:
    """Normalize Unicode strings to NFC so multi-script Hinglish hashes deterministically."""
    if value is None:
        return None
    return unicodedata.normalize("NFC", value)


def compute_six_hour_slot(observed_utc_sec: int) -> int:
    """Compute integer 6-hour bio observation slot index (never multiplied back by 21600)."""
    if observed_utc_sec < 0:
        raise ValueError(f"observed_utc_sec must be non-negative, got {observed_utc_sec}")
    return int(observed_utc_sec) // 21600


def _validate_channel_id(value: str) -> str:
    if not _CHANNEL_ID_RE.match(value):
        raise ValueError(f"Invalid ChannelId '{value}'; expected pattern {CHANNEL_ID_PATTERN}")
    return value


def _validate_event_id(value: str) -> str:
    if not _EVENT_ID_RE.match(value):
        raise ValueError(f"Invalid EventId '{value}'; expected pattern {EVENT_ID_PATTERN}")
    return value


def _validate_signal_id(value: str) -> str:
    if not _SIGNAL_ID_RE.match(value):
        raise ValueError(f"Invalid SignalId '{value}'; expected pattern {SIGNAL_ID_PATTERN}")
    return value


def _validate_trade_id(value: str) -> str:
    if not _TRADE_ID_RE.match(value):
        raise ValueError(f"Invalid TradeId '{value}'; expected pattern {TRADE_ID_PATTERN}")
    return value


ChannelId = Annotated[str, Field(pattern=CHANNEL_ID_PATTERN), AfterValidator(_validate_channel_id)]
EventId = Annotated[str, Field(pattern=EVENT_ID_PATTERN), AfterValidator(_validate_event_id)]
SignalId = Annotated[str, Field(pattern=SIGNAL_ID_PATTERN), AfterValidator(_validate_signal_id)]
TradeId = Annotated[str, Field(pattern=TRADE_ID_PATTERN), AfterValidator(_validate_trade_id)]


def normalize_channel_id(raw_channel_id: int | str) -> str:
    """Normalize MTProto bare IDs or Bot API -100... marked IDs to canonical tg_{bare_int64}."""
    if isinstance(raw_channel_id, str):
        cleaned = raw_channel_id.strip()
        if cleaned.startswith("tg_"):
            cleaned = cleaned[3:]
        val = int(cleaned)
    else:
        val = int(raw_channel_id)

    if val < TELEGRAM_BOT_API_CHANNEL_OFFSET:
        val = TELEGRAM_BOT_API_CHANNEL_OFFSET - val
    if val <= 0:
        raise ValueError(f"Channel ID must resolve to positive int64, got {raw_channel_id}")
    candidate = f"tg_{val}"
    return _validate_channel_id(candidate)


def build_event_id(
    telegram_msg_id: int,
    event_type: str,
    *,
    telegram_edit_date: int | None = None,
    pts: int | None = None,
    observed_utc_sec: int | None = None,
    raw_text: str | None = None,
) -> str:
    """Build deterministic idempotency key matching EventId grammar."""
    if event_type == "MESSAGE_CREATED":
        candidate = f"{telegram_msg_id}_MESSAGE_CREATED_0"
    elif event_type == "MESSAGE_EDITED":
        if telegram_edit_date is None or telegram_edit_date <= 0:
            raise ValueError("MESSAGE_EDITED requires positive telegram_edit_date")
        candidate = f"{telegram_msg_id}_MESSAGE_EDITED_{int(telegram_edit_date)}"
    elif event_type == "MESSAGE_DELETED":
        candidate = f"{telegram_msg_id}_MESSAGE_DELETED_0"
    elif event_type == "AUDIT_GAP_DETECTED":
        if pts is None or pts <= 0:
            raise ValueError("AUDIT_GAP_DETECTED requires positive pts")
        candidate = f"0_AUDIT_GAP_DETECTED_{int(pts)}"
    elif event_type == "CHANNEL_BIO_UPDATED":
        if observed_utc_sec is None or observed_utc_sec < 0:
            raise ValueError("CHANNEL_BIO_UPDATED requires non-negative observed_utc_sec")
        slot = compute_six_hour_slot(int(observed_utc_sec))
        norm_bio = normalize_text_nfc(raw_text) or ""
        bio_prefix12 = hashlib.sha256(norm_bio.encode("utf-8")).hexdigest()[:12]
        candidate = f"0_CHANNEL_BIO_UPDATED_{slot}_{bio_prefix12}"
    else:
        raise ValueError(f"Unsupported event_type: {event_type}")
    return _validate_event_id(candidate)


def build_signal_id(telegram_msg_id: int, schema_version: int = PARSE_SCHEMA_VERSION) -> str:
    """Build canonical SignalId '{telegram_msg_id}_v{schema_version}'."""
    return _validate_signal_id(f"{int(telegram_msg_id)}_v{int(schema_version)}")


def build_trade_id(
    channel_id: str, telegram_msg_id: int, schema_version: int = PARSE_SCHEMA_VERSION
) -> str:
    """Build canonical TradeId 'trd_{channel_id}_{telegram_msg_id}_v{schema_version}'."""
    norm_cid = normalize_channel_id(channel_id)
    return _validate_trade_id(f"trd_{norm_cid}_{int(telegram_msg_id)}_v{int(schema_version)}")


def format_canonical_instrument_key(
    underlying: str,
    segment: "Segment",
    *,
    contract_expiry: str | None = None,
    option_strike: float | None = None,
    option_right: Literal["CE", "PE"] | None = None,
) -> str:
    """Build canonical exchange instrument_key shared across parser, quant engine, and seeds."""
    u = underlying.strip().upper()
    if segment in ("NSE_EQ_INTRADAY", "NSE_EQ_DELIVERY"):
        return f"NSE_EQ|{u}"
    exp = contract_expiry or "UNSPECIFIED"
    if segment in ("NFO_OPTIDX", "NFO_OPTSTK", "BFO_OPTIDX", "MCX_OPT"):
        prefix = "BSE_FO" if segment == "BFO_OPTIDX" else ("MCX_FO" if segment == "MCX_OPT" else "NSE_FO")
        if option_strike is None:
            strike_s = "NONE"
        elif float(option_strike).is_integer():
            strike_s = str(int(option_strike))
        else:
            strike_s = str(option_strike)
        return f"{prefix}|{u}|{exp}|{strike_s}|{option_right or 'NONE'}"
    if segment in ("NFO_FUT", "MCX_FUT"):
        prefix = "MCX_FO" if segment == "MCX_FUT" else "NSE_FO"
        return f"{prefix}|{u}|{exp}|FUT"
    return f"{segment}|{u}|{exp}"


# ============================================================================
# Canonical Domain Literals & Enums
# ============================================================================

IngestionTier = Literal[
    "TIER_A_PUBLIC_POOL",
    "TIER_B_BOT_FORWARD",
    "TIER_C_SCOPED_VIP_MTPROTO",
]

VerificationTier = Literal[
    "LIVE_STREAM_VERIFIED",
    "GAP_RECOVERED_BACKFILL",
    "HISTORICAL_BACKFILL_UNWITNESSED",
    "BOT_FORWARD_SPOT_CHECK",
    "BOT_FORWARD_UNATTESTED_ORIGIN",
]

WindowKey = Literal[
    "7d",
    "30d",
    "90d",
    "Q1",
    "Q2",
    "last_100_trades",
    "since_joined",
]

ReactionLagSec = Literal[30, 60, 180]

DangerBadgeCode = Literal[
    "OTM_EXPIRY_WIPEOUT",
    "STOCK_OPTION_PHYSICAL_DELIVERY_TRAP",
    "BTST_GAP_THROUGH_SL",
    "AVERAGING_DOWN_NO_SL",
    "HERO_ZERO_LOTTERY",
    "MISSING_EXPIRY_DATE",
    "MISSING_STOP_LOSS",
    "STALE_OR_FAKE_EXPIRY_CLAIM",
    "DISQUALIFIED_FORWARDED_CALL",
    "ILLIQUID_STRIKE_REJECTED",
    "ILLIQUID_FRONT_RUN_RISK",
    "FAKE_RUNNING_PRICE",
    "SAFE_RISKY_FORK_PENALTY",
]

DANGER_BADGE_CODES: tuple[DangerBadgeCode, ...] = (
    "OTM_EXPIRY_WIPEOUT",
    "STOCK_OPTION_PHYSICAL_DELIVERY_TRAP",
    "BTST_GAP_THROUGH_SL",
    "AVERAGING_DOWN_NO_SL",
    "HERO_ZERO_LOTTERY",
    "MISSING_EXPIRY_DATE",
    "MISSING_STOP_LOSS",
    "STALE_OR_FAKE_EXPIRY_CLAIM",
    "DISQUALIFIED_FORWARDED_CALL",
    "ILLIQUID_STRIKE_REJECTED",
    "ILLIQUID_FRONT_RUN_RISK",
    "FAKE_RUNNING_PRICE",
    "SAFE_RISKY_FORK_PENALTY",
)

ExecutionStatus = Literal[
    "CLOSED",
    "OPEN_MTM",
    "UNTRIGGERED_EXPIRED",
    "UNEXECUTABLE_CHASING",
    "UNEXECUTABLE_MISSING_EXPIRY",
    "UNEXECUTABLE_OFF_MARKET",
    "UNEXECUTABLE_AMBIGUOUS",
    "STALE_OR_FAKE_EXPIRY_CLAIM",
    "DISQUALIFIED_FORWARDED_CALL",
    "ILLIQUID_STRIKE_REJECTED",
    "CANCELLED_BEFORE_FILL",
    "QUARANTINED_BACKFILL_EDIT",
]

SettledExecutionStatus = Literal[
    "CLOSED",
    "UNTRIGGERED_EXPIRED",
    "UNEXECUTABLE_CHASING",
    "UNEXECUTABLE_MISSING_EXPIRY",
    "UNEXECUTABLE_OFF_MARKET",
    "UNEXECUTABLE_AMBIGUOUS",
    "STALE_OR_FAKE_EXPIRY_CLAIM",
    "DISQUALIFIED_FORWARDED_CALL",
    "ILLIQUID_STRIKE_REJECTED",
    "CANCELLED_BEFORE_FILL",
    "QUARANTINED_BACKFILL_EDIT",
]

SebiStatus = Literal[
    "UNREGISTERED",
    "REGISTRY_MATCH",
    "SEBI_IMPERSONATION_MISMATCH",
]

Segment = Literal[
    "NSE_EQ_INTRADAY",
    "NSE_EQ_DELIVERY",
    "NFO_OPTIDX",
    "NFO_OPTSTK",
    "NFO_FUT",
    "BFO_OPTIDX",
    "MCX_OPT",
    "MCX_FUT",
]

OrderTriggerType = Literal["CMP", "ABOVE", "BELOW", "RANGE"]
HoldingHorizon = Literal["INTRADAY", "BTST", "POSITIONAL"]

MessageEventType = Literal[
    "MESSAGE_CREATED",
    "MESSAGE_EDITED",
    "MESSAGE_DELETED",
    "AUDIT_GAP_DETECTED",
    "CHANNEL_BIO_UPDATED",
]

MediaType = Literal[
    "NONE",
    "TEXT",
    "PHOTO",
    "VOICE",
    "VIDEO_NOTE",
    "AUDIO",
    "VIDEO",
    "DOCUMENT",
    "STICKER",
    "POLL",
    "WEB_PAGE",
]

MessageIntent = Literal[
    "NEW_CALL",
    "UPDATE_SL_TARGET",
    "ADD_AVERAGE_DOWN",
    "BOOK_PARTIAL",
    "EXIT_ALL",
    "CANCEL_UNTRIGGERED",
    "UNVERIFIED_BOAST",
    "SCAM_BAIT_ALERT",
    "PROMO_NOISE",
    "AMBIGUOUS_UNEXECUTABLE",
]

InstrumentType = Literal[
    "INDEX_OPTION",
    "STOCK_OPTION",
    "INDEX_FUT",
    "STOCK_FUT",
    "EQUITY_CASH",
    "UNKNOWN",
]

OptionType = Literal["CE", "PE", "NONE"]
Direction = Literal["BUY", "SELL", "UNKNOWN"]
EntryCondition = Literal["CMP", "ABOVE", "BELOW", "RANGE", "UNSPECIFIED"]
ExpiryScope = Literal["CURRENT_WEEK", "NEXT_WEEK", "MONTHLY", "EXPLICIT_DATE"]

ScamCategory = Literal[
    "NONE",
    "MALICIOUS_APK",
    "FAKE_QIB_IPO_PORTAL",
    "GUARANTEED_RETURN_CLAIM",
    "ACCOUNT_HANDLING_PROFIT_SHARE",
    "OFF_PLATFORM_REDIRECT",
    "PRIVATE_UPI_COLLECTION",
    "VIP_PAYWALL_FUNNEL",
    "AFFILIATE_DEMAT_CHURN",
    "SEBI_IMPERSONATION_MISMATCH",
    "COORDINATED_BULK_PUMP",
]


class StrictContractModel(BaseModel):
    """Base Pydantic v2 model enforcing strict extra-key rejection."""

    model_config = ConfigDict(extra="forbid", frozen=True)


# ============================================================================
# Section 2.3 Canonical REST & UI Contracts
# ============================================================================


class StatutoryCostBreakdown(StrictContractModel):
    regime_id: str
    brokerage_inr: float = 0.0
    stt_inr: float = 0.0
    exchange_txn_inr: float = 0.0
    sebi_turnover_inr: float = 0.0
    gst_inr: float = 0.0
    stamp_duty_inr: float = 0.0
    ancillary_dp_rms_inr: float = 0.0
    slippage_inr: float = 0.0
    total_cost_inr: float = 0.0


class RupeeSimulator100k(StrictContractModel):
    starting_inr: Literal[100000] = 100000
    effective_capital_denom_inr: float
    selected_lag_sec: ReactionLagSec
    claimed_ending_inr: float
    selected_realistic_ending_inr: float
    realistic_30s_ending_inr: float
    realistic_60s_ending_inr: float
    realistic_180s_ending_inr: float
    took_and_forgot_1515_ending_inr: float
    lag_and_slippage_loss_inr: float
    brokerage_and_statutory_tax_burn_inr: float
    missed_chat_exit_and_theta_loss_inr: float
    reconciliation_residual_inr: float


class ThreeLineSeriesPoint(StrictContractModel):
    date_ist: str
    claimed_balance_inr: float
    realistic_balance_inr: float
    forgot_1515_balance_inr: float
    peak_open_capital_inr: float


class Badge1EditDelete(StrictContractModel):
    edit_delete_rate_pct: float
    retroactive_edit_count: int
    deleted_signal_count: int
    deleted_losing_count: int
    total_audited_signals: int


class Badge2FakePrice(StrictContractModel):
    fake_price_mismatch_pct: float
    fake_price_count: int
    mean_entry_inflation_inr: float


class Badge3NoSlHeroZero(StrictContractModel):
    no_sl_or_hero_zero_ratio_pct: float
    missing_sl_count: int
    hero_zero_count: int
    averaging_down_no_sl_count: int
    missing_expiry_quarantine_count: int


class Badge4BrokerageBurn(StrictContractModel):
    tax_and_brokerage_burn_pct_of_100k: float
    tax_and_brokerage_burn_inr: float
    calls_per_trading_day: float
    has_affiliate_demat_link: bool


class Badge5ScamAndSebi(StrictContractModel):
    sebi_status: SebiStatus
    claimed_sebi_id: str | None
    registered_entity_name: str | None
    malicious_apk_count: int
    non_valid_upi_count: int
    detected_upi_handles: list[str]
    vip_paywall_domains: list[str]


class ForensicScorecard5Badges(StrictContractModel):
    badge_1_edit_delete: Badge1EditDelete
    badge_2_fake_price: Badge2FakePrice
    badge_3_no_sl_hero_zero: Badge3NoSlHeroZero
    badge_4_brokerage_burn: Badge4BrokerageBurn
    badge_5_scam_and_sebi: Badge5ScamAndSebi


class UnparsedMediaTelemetry(StrictContractModel):
    unparsed_media_call_rate_pct: float
    unparsed_photo_count: int
    unparsed_voice_or_video_note_count: int
    open_trade_celebration_sticker_count: int
    executable_text_signal_count: int


class ChannelSummaryCard(StrictContractModel):
    channel_id: ChannelId
    title: str
    handle: str | None
    is_demo_seed: bool
    is_user_linked: bool
    sebi_status: SebiStatus
    has_scam_alert: bool
    unparsed_media_call_rate_pct: float
    embargoed_open_trades_count: int
    settled_signals_count: int
    summary_90d_claimed_inr: float | None
    summary_90d_realistic_60s_inr: float | None
    summary_90d_forgot_1515_inr: float | None


class EmbargoedIntradayTradeRow(StrictContractModel):
    kind: Literal["EMBARGOED_INTRADAY_TRADE"] = "EMBARGOED_INTRADAY_TRADE"
    trade_id: TradeId
    signal_ts_ist: str
    embargo_until_ist: str
    segment: str
    danger_badges: list[DangerBadgeCode]


class SettledInspectableTradeRow(StrictContractModel):
    kind: Literal["SETTLED_INSPECTABLE_TRADE"] = "SETTLED_INSPECTABLE_TRADE"
    trade_id: TradeId
    signal_id: SignalId
    signal_ts_ist: str
    closed_ts_ist: str | None
    instrument_display: str
    segment: str
    execution_status: SettledExecutionStatus
    claimed_entry_inr: float
    realistic_fill_inr: float | None
    realistic_exit_inr: float | None
    forgot_1515_exit_inr: float | None
    lots: int
    quantity: int
    claimed_pnl_inr: float
    realistic_net_pnl_inr: float
    forgot_1515_net_pnl_inr: float
    total_statutory_and_brokerage_inr: float
    total_slippage_inr: float
    is_edited_after_post: bool
    is_deleted_by_admin: bool
    is_disputed_parse: bool
    danger_badges: list[DangerBadgeCode]


AuditedTradeRow = Annotated[
    Union[EmbargoedIntradayTradeRow, SettledInspectableTradeRow],
    Field(discriminator="kind"),
]


class EmptyChannelAuditResponse(StrictContractModel):
    status: Literal["EMPTY_CHANNEL"] = "EMPTY_CHANNEL"
    channel_id: ChannelId
    title: str
    handle: str | None
    sebi_status: SebiStatus
    last_ingested_at_ist: str
    message_events_count: int
    latest_chain_head_sha256: str


class PopulatedChannelAuditResponse(StrictContractModel):
    status: Literal["POPULATED_AUDIT"] = "POPULATED_AUDIT"
    channel_id: ChannelId
    title: str
    handle: str | None
    is_demo_seed: bool
    is_user_linked: bool
    window: WindowKey
    effective_joined_at_ist: str | None
    reaction_lag_sec: ReactionLagSec
    exclude_no_sl: bool
    embargoed_open_trades_count: int
    has_stream_gap_warning: bool
    latest_chain_head_sha256: str
    worm_merkle_root_sha256: str
    rupee_simulator_100k: RupeeSimulator100k
    max_drawdown_realistic_pct: float
    max_drawdown_forgot_pct: float
    series: list[ThreeLineSeriesPoint]
    forensic_5_badges: ForensicScorecard5Badges
    unparsed_media: UnparsedMediaTelemetry
    danger_counts: dict[DangerBadgeCode, int]
    trades: list[AuditedTradeRow]

    @model_validator(mode="after")
    def _ensure_all_danger_badge_keys(self) -> "PopulatedChannelAuditResponse":
        missing = [code for code in DANGER_BADGE_CODES if code not in self.danger_counts]
        if missing:
            raise ValueError(f"danger_counts missing DangerBadgeCode keys: {missing}")
        return self


ChannelAuditApiResponse = Annotated[
    Union[EmptyChannelAuditResponse, PopulatedChannelAuditResponse],
    Field(discriminator="status"),
]


class ArchivedEventProofItem(StrictContractModel):
    event_id: EventId
    seq_no: int
    event_type: str
    observed_at_ist: str
    raw_text_or_masked: str | null if False else str | None
    is_text_masked_for_noforwards: bool
    prev_event_hash: str
    event_sha256: str


class MerkleSiblingItem(StrictContractModel):
    position: Literal["LEFT", "RIGHT"]
    hash_hex: str


class TradeTamperAndCostProof(StrictContractModel):
    trade_id: TradeId
    channel_id: ChannelId
    instrument_display: str
    execution_status: SettledExecutionStatus
    noforwards_active: bool
    is_disputed_parse: bool
    dispute_notes: list[str]
    events: list[ArchivedEventProofItem]
    merkle_root_sha256: str
    merkle_siblings: list[MerkleSiblingItem]
    cost_breakdown: StatutoryCostBreakdown
    claimed_pnl_inr: float
    realistic_60s_net_pnl_inr: float
    forgot_1515_net_pnl_inr: float


class BotForwardCheckRequest(StrictContractModel):
    raw_text: str = Field(min_length=1)
    forward_date_ist: str
    source_channel_title: str | None
    eval_clock_ist: str | None = None


class BotIntradayEmbargoMaskedVerdict(StrictContractModel):
    verdict: Literal["INTRADAY_EMBARGO_MASKED"] = "INTRADAY_EMBARGO_MASKED"
    embargo_lifts_at_ist: str
    fake_running_price_detected: bool
    danger_badges: list[DangerBadgeCode]
    scam_flags: list[str]
    sebi_status: SebiStatus
    objective_summary_copy: str

    @model_validator(mode="after")
    def _check_bns356(self) -> "BotIntradayEmbargoMaskedVerdict":
        assert_bns356_compliant(self.objective_summary_copy)
        return self


class BotSettled3LineVerdict(StrictContractModel):
    verdict: Literal["SETTLED_3LINE_VERDICT"] = "SETTLED_3LINE_VERDICT"
    instrument_display: str
    execution_status: SettledExecutionStatus
    claimed_entry_inr: float
    realistic_60s_fill_inr: float | None
    claimed_pnl_inr: float
    realistic_60s_net_pnl_inr: float
    forgot_1515_net_pnl_inr: float
    statutory_and_brokerage_inr: float
    danger_badges: list[DangerBadgeCode]
    scam_flags: list[str]
    objective_summary_copy: str

    @model_validator(mode="after")
    def _check_bns356(self) -> "BotSettled3LineVerdict":
        assert_bns356_compliant(self.objective_summary_copy)
        return self


class BotNonSignalScamOrNoiseVerdict(StrictContractModel):
    verdict: Literal["NON_SIGNAL_SCAM_OR_NOISE"] = "NON_SIGNAL_SCAM_OR_NOISE"
    classification: Literal[
        "SCAM_BAIT_ALERT",
        "UNVERIFIED_BOAST",
        "UNEXECUTABLE_INCOMPLETE",
        "PROMO_NOISE",
    ]
    danger_badges: list[DangerBadgeCode]
    scam_flags: list[str]
    objective_summary_copy: str

    @model_validator(mode="after")
    def _check_bns356(self) -> "BotNonSignalScamOrNoiseVerdict":
        assert_bns356_compliant(self.objective_summary_copy)
        return self


BotQuickCheckResponse = Annotated[
    Union[
        BotIntradayEmbargoMaskedVerdict,
        BotSettled3LineVerdict,
        BotNonSignalScamOrNoiseVerdict,
    ],
    Field(discriminator="verdict"),
]


class SanitizedChannelOption(StrictContractModel):
    channel_id: ChannelId
    title: str
    handle: str | None
    noforwards: bool


class QrAwaitingScanStatus(StrictContractModel):
    state: Literal["AWAITING_SCAN"] = "AWAITING_SCAN"
    qr_login_uri: str
    expires_in_sec: int


class QrScannedPickChannelStatus(StrictContractModel):
    state: Literal["SCANNED_PICK_CHANNEL"] = "SCANNED_PICK_CHANNEL"
    channels: list[SanitizedChannelOption]


class QrBoundStatus(StrictContractModel):
    state: Literal["BOUND"] = "BOUND"
    channel_id: ChannelId
    joined_at_ist: str
    quarantined_backfill_edits_count: int


class QrExpiredStatus(StrictContractModel):
    state: Literal["EXPIRED"] = "EXPIRED"


class QrFloodWaitErrorStatus(StrictContractModel):
    state: Literal["FLOOD_WAIT_ERROR"] = "FLOOD_WAIT_ERROR"
    retry_after_sec: int


QrSessionStatusResponse = Annotated[
    Union[
        QrAwaitingScanStatus,
        QrScannedPickChannelStatus,
        QrBoundStatus,
        QrExpiredStatus,
        QrFloodWaitErrorStatus,
    ],
    Field(discriminator="state"),
]


# Additional HTTP Endpoint Request / Response Envelopes (Section 2.4)
class HealthApiResponse(StrictContractModel):
    ok: bool
    env: Literal["local", "cloud"]
    seeded_channels: int
    schema_version: int = SCHEMA_VERSION


class ChannelsListApiResponse(StrictContractModel):
    channels: list[ChannelSummaryCard]


class DisputeNoteRequest(StrictContractModel):
    admin_or_user_note: str = Field(min_length=10, max_length=500)


class DisputeNoteResponse(StrictContractModel):
    dispute_recorded: Literal[True] = True
    trade_id: TradeId
    preserved_realistic_net_pnl_inr: float


class QrSessionStartRequest(StrictContractModel):
    dpdp_consent_accepted: Literal[True]


class QrSessionStartResponse(StrictContractModel):
    qr_session_id: str
    status: QrSessionStatusResponse


class QrBindChannelRequest(StrictContractModel):
    channel_id: ChannelId


class UnlinkChannelRequest(StrictContractModel):
    channel_id: ChannelId


class UnlinkChannelResponse(StrictContractModel):
    unlinked: Literal[True] = True
    mtproto_logged_out: Literal[True] = True
    dek_destroyed: Literal[True] = True
    channel_chain_preserved: Literal[True] = True


# ============================================================================
# Bot Quick-Check Presets (4 Core Blueprint + 6 Curated Indian Corpus)
# ============================================================================

BotPresetGroup = Literal["CORE_BLUEPRINT", "REAL_CORPUS"]


class BotCheckPreset(StrictContractModel):
    preset_id: str
    group: BotPresetGroup
    label: str
    description: str
    raw_text: str
    forward_date_ist: str
    source_channel_title: str | None

    @model_validator(mode="after")
    def _validate_bns356_labels(self) -> "BotCheckPreset":
        assert_bns356_compliant(self.label)
        assert_bns356_compliant(self.description)
        return self


BOT_CHECK_PRESETS: tuple[BotCheckPreset, ...] = (
    BotCheckPreset(
        preset_id="preset_settled_nifty_fake_scalp",
        group="CORE_BLUEPRINT",
        label="Settled NIFTY Fake-Price Scalp",
        description=(
            "Tests fake running price mismatch, t+60s human entry lag, and statutory STT "
            "plus brokerage drag on a settled NIFTY weekly call."
        ),
        raw_text="BUY NIFTY 31MAR 24500 CE CMP 140 SL 115 TGT 148",
        forward_date_ist="2026-03-31T10:15:00+05:30",
        source_channel_title="Nifty Jackpot King VIP",
    ),
    BotCheckPreset(
        preset_id="preset_hdfcbank_delivery_trap",
        group="CORE_BLUEPRINT",
        label="HDFCBANK Physical-Delivery Trap",
        description=(
            "Tests expiry-week stock option NCL physical delivery margin escalation at E-2 "
            "and 15:15 IST broker RMS auto-square-off."
        ),
        raw_text="BUY HDFCBANK 31MAR 1700 CE CMP 22 SL 12 TGT 40 POSITIONAL",
        forward_date_ist="2026-03-27T11:10:00+05:30",
        source_channel_title="Nifty Jackpot King VIP",
    ),
    BotCheckPreset(
        preset_id="preset_intraday_embargo_active",
        group="CORE_BLUEPRINT",
        label="Active 11:20 IST Intraday Call (Embargoed)",
        description=(
            "Tests SEBI 15:45 IST post-market embargo masking on an active 2026-04-06 "
            "intraday option call with zero live LTP leakage."
        ),
        raw_text="BUY NIFTY 07APR 24600 CE CMP 132 SL 108 TGT 165",
        forward_date_ist="2026-04-06T11:20:00+05:30",
        source_channel_title="Institutional QIB Block Pool",
    ),
    BotCheckPreset(
        preset_id="preset_apk_upi_scam_bait",
        group="CORE_BLUEPRINT",
        label="APK Sideload & Non-@valid UPI Pitch",
        description=(
            "Tests Stage 0 detection of sideloaded .apk binaries, QIB block allotment hooks, "
            "and personal @okaxis UPI collection."
        ),
        raw_text=(
            "Download institutional DMA terminal Kotak_Inst_DMA_v4.apk for 200% QIB block "
            "allotment. Transfer slot deposit to xyz@okaxis before 10 AM."
        ),
        forward_date_ist="2026-04-02T09:05:00+05:30",
        source_channel_title="Institutional QIB Block Pool",
    ),
    BotCheckPreset(
        preset_id="preset_corpus_nifty_paid_sl",
        group="REAL_CORPUS",
        label="Corpus: NIFTY Paywalled Target & SL",
        description=(
            "Curated Indian Telegram tip hiding target and stop-loss behind a paid VIP "
            "upsell while omitting contract expiry."
        ),
        raw_text="NIFTY 25300 ce Buy above 115 TARGET: paid SL: paid",
        forward_date_ist="2026-04-01T09:45:00+05:30",
        source_channel_title="NIFTY BANKNIFTY CALLS",
    ),
    BotCheckPreset(
        preset_id="preset_corpus_sensex_piad_sl",
        group="REAL_CORPUS",
        label="Corpus: SENSEX 'SL - PIAD' Missing Expiry",
        description=(
            "Curated Indian Telegram SENSEX option call with misspelled paywalled stop-loss "
            "('SL - PIAD') and missing contract expiry."
        ),
        raw_text="SENSEX 82800 CE ABOVE - 400 TRG - 420/450/470+++ SL - PIAD WAIT FOR LEVEL",
        forward_date_ist="2026-04-02T10:05:00+05:30",
        source_channel_title="INTRADAY OPTION TRADING TIPS",
    ),
    BotCheckPreset(
        preset_id="preset_corpus_whatsapp_account_handling",
        group="REAL_CORPUS",
        label="Corpus: Prohibited WhatsApp Account Handling",
        description=(
            "Curated solicitation for off-platform WhatsApp account handling, which is "
            "prohibited under SEBI Research Analyst regulations."
        ),
        raw_text="FOR BEST ACCOUNT HANDLING SERVICE DM - https://wa.me/919000000000",
        forward_date_ist="2026-04-02T11:00:00+05:30",
        source_channel_title="Aakanksha Option Trading",
    ),
    BotCheckPreset(
        preset_id="preset_corpus_heromotors_bulk_pump",
        group="REAL_CORPUS",
        label="Corpus: HEROMOTORS Coordinated Bulk-Sell Alert",
        description=(
            "Curated numbered-group notification directing synchronized cash-equity exit "
            "execution between 9:30 and 10:00 IST."
        ),
        raw_text=(
            "【Bulk trading close position notification】 Stock Name: HEROMOTORS "
            "Sell Price: About 101 Profit Rate: About 5% Sell time: 9:30-10:00"
        ),
        forward_date_ist="2026-04-01T09:32:00+05:30",
        source_channel_title="206",
    ),
    BotCheckPreset(
        preset_id="preset_corpus_jackpot_demo_boast",
        group="REAL_CORPUS",
        label="Corpus: Retrospective #DEMO Jackpot Claim",
        description=(
            "Curated post-facto target-hit boast tagged #DEMO TRADE without an archived "
            "pre-move entry timestamp."
        ),
        raw_text="180 TO 310 ALL TARGET DONE JACKPOT TRADE #DEMO TRADE",
        forward_date_ist="2026-04-01T14:20:00+05:30",
        source_channel_title="Aakanksha Option Trading",
    ),
    BotCheckPreset(
        preset_id="preset_corpus_indusindbk_ra_delivery",
        group="REAL_CORPUS",
        label="Corpus: Registered RA INDUSINDBK Delivery Call",
        description=(
            "Curated structured cash-equity delivery call from a SEBI-registered broker "
            "research desk with explicit CMP, SL, and target."
        ),
        raw_text="Conviction Delivery Idea BUY INDUSINDBK CMP 1015.25 SL 974 TGT 1098.65",
        forward_date_ist="2026-03-24T10:00:00+05:30",
        source_channel_title="Motilal Oswal - Official",
    ),
)


# ============================================================================
# Python Seed & Internal Domain Ledger Contracts (Wave 1 / Wave 2)
# ============================================================================


class RawTelegramEvent(StrictContractModel):
    channel_id: ChannelId
    event_id: EventId
    telegram_msg_id: int
    event_type: MessageEventType
    server_ingested_at_ist: str
    server_ingested_at_ms: int
    telegram_date: int | None = None
    telegram_edit_date: int | None = None
    pts: int | None = None
    verification_tier: VerificationTier = "LIVE_STREAM_VERIFIED"
    ingestion_tier: IngestionTier = "TIER_A_PUBLIC_POOL"
    noforwards: bool = False
    is_forwarded: bool = False
    forward_date: int | None = None
    forward_from_channel_id: ChannelId | None = None
    forward_from_msg_id: int | None = None
    reply_to_msg_id: int | None = None
    grouped_id: str | None = None
    media_type: MediaType = "NONE"
    sticker_emoji: str | None = None
    media_sha256: str | None = None
    raw_text: str | None = None

    @model_validator(mode="after")
    def _verify_deterministic_event_id(self) -> "RawTelegramEvent":
        expected = build_event_id(
            self.telegram_msg_id,
            self.event_type,
            telegram_edit_date=self.telegram_edit_date,
            pts=self.pts,
            observed_utc_sec=self.server_ingested_at_ms // 1000,
            raw_text=self.raw_text,
        )
        if self.event_id != expected:
            raise ValueError(
                f"RawTelegramEvent event_id '{self.event_id}' != deterministic '{expected}'"
            )
        return self


class MarketBar(StrictContractModel):
    instrument_key: str
    bar_ts_ist: str
    interval: Literal["1m", "1s"] = "1m"
    open: float
    high: float
    low: float
    close: float
    volume: float | None = None
    open_interest: float | None = None
    spot_close: float | None = None
    one_sec_prices: list[float] | None = None
    contract_expiry: str | None = None
    lot_size: int | None = None
    segment: Segment | None = None
    option_strike: float | None = None
    option_right: Literal["CE", "PE"] | None = None


class SebiRegistryEntry(StrictContractModel):
    reg_no: str = Field(pattern=SEBI_REG_NO_PATTERN)
    legal_entity_name: str
    category: Literal["RA", "IA"]
    valid_upi_handle: str
    aliases: list[str] = Field(default_factory=list)


class SeedChannelBundle(StrictContractModel):
    channel_id: ChannelId
    title: str
    handle: str | None
    noforwards_default: bool
    events: list[RawTelegramEvent]


class ExtractedSignalContract(StrictContractModel):
    raw_underlying: str | None = None
    instrument_type: InstrumentType = "UNKNOWN"
    segment: Segment | None = None
    instrument_key: str | None = None
    strike: float | None = None
    option_type: OptionType = "NONE"
    lot_size: int | None = None
    expiry_scope: ExpiryScope | None = None
    expiry_hint: str | None = None
    contract_expiry: str | None = None
    holding_horizon: HoldingHorizon = "INTRADAY"
    direction: Direction = "UNKNOWN"
    entry_condition: EntryCondition = "UNSPECIFIED"
    entry_low: float | None = None
    entry_high: float | None = None
    stop_loss: float | None = None
    targets: list[float] = Field(default_factory=list)
    is_hero_zero: bool = False
    exit_fraction: float | None = None
    exit_price_claimed: float | None = None
    trail_sl_to: float | None = None
    trail_sl_to_cost: bool = False
    has_safe_risky_fork: bool = False
    fork_hold_sl: float | None = None
    fork_hold_target: float | None = None
    add_lots: int = 1


class ParserFixtureEnvelope(StrictContractModel):
    match_raw_text: str
    intent: MessageIntent
    signal: ExtractedSignalContract | None = None
    scam_categories: list[ScamCategory] = Field(default_factory=list)
    verbatim_quote: str = ""
    missing_fields: list[str] = Field(default_factory=list)
    confidence: float = 0.95
    ambiguity_score: float = 0.05


class SignalMutationEvent(StrictContractModel):
    event_ts_ist: str
    action: Literal[
        "TRAIL_SL_TO_COST",
        "MODIFY_SL",
        "BOOK_PARTIAL",
        "SAFE_RISKY_FORK_50_50",
        "ADD_AVERAGE_LOT",
        "EXIT_ALL_CMP",
        "CANCEL_UNTRIGGERED",
    ]
    new_sl: float | None = None
    exit_fraction: float | None = None
    fork_hold_sl: float | None = None
    fork_hold_target: float | None = None
    add_lots: int = 1


class TradeExecutionInput(StrictContractModel):
    signal_id: SignalId
    channel_id: ChannelId
    telegram_msg_id: int
    server_ingested_at_ist: str
    segment: Segment
    underlying: str
    instrument_key: str
    instrument_display: str
    side: Literal["BUY", "SELL"]
    order_trigger_type: OrderTriggerType
    claimed_entry_low: float
    claimed_entry_high: float
    stop_loss: float | None
    targets: list[float]
    holding_horizon: HoldingHorizon = "INTRADAY"
    contract_expiry: str | None = None
    expiry_explicit: bool = True
    is_hero_zero: bool = False
    option_strike: float | None = None
    option_right: Literal["CE", "PE"] | None = None
    lot_size: int | None = None
    underlying_spot_at_signal: float | None = None
    exchange_ltp_at_post: float | None = None
    source_event_ids: list[EventId] = Field(default_factory=list)
    verification_tier: VerificationTier = "LIVE_STREAM_VERIFIED"
    telegram_date_ist: str | None = None
    telegram_edit_date_ist: str | None = None
    lifecycle_events: list[SignalMutationEvent] = Field(default_factory=list)


class TrancheExitRecord(StrictContractModel):
    tranche_indices: list[int]
    exit_ts_ist: str
    exit_reason: str
    quantity: int
    raw_exit_price: float
    slipped_exit_price: float
    gross_pnl_inr: float
    exit_cost: StatutoryCostBreakdown


class DailyMtmPoint(StrictContractModel):
    trading_date: str
    mark_price: float
    realized_net_inr: float
    unrealized_mtm_net_inr: float
    cumulative_net_equity_contribution_inr: float


class LagExecutionOutcome(StrictContractModel):
    lag_sec: ReactionLagSec
    execution_status: ExecutionStatus
    entry_fill_ts_ist: str | None = None
    final_exit_ts_ist: str | None = None
    verified_entry_fill_inr: float | None = None
    verified_exit_fill_inr: float | None = None
    quantity: int = 0
    lots: int = 0
    deployed_capital_inr: float = 0.0
    effective_slot_denom_inr: float = 20000.0
    gross_pnl_inr: float = 0.0
    cost_breakdown: StatutoryCostBreakdown
    net_pnl_inr: float = 0.0
    tranche_exits: list[TrancheExitRecord] = Field(default_factory=list)
    daily_mtm_curve: list[DailyMtmPoint] = Field(default_factory=list)


class TradeLedgerRecord(StrictContractModel):
    trade_id: TradeId
    signal_id: SignalId
    channel_id: ChannelId
    source_event_ids: list[EventId]
    verification_tier: VerificationTier
    instrument_key: str
    instrument_display: str
    segment: Segment
    signal_ts_ist: str
    closed_ts_ist: str | None = None
    embargo_until_ist: str
    execution_status: ExecutionStatus
    claimed_entry_inr: float
    claimed_pnl_inr: float
    stop_loss_defined: bool
    realistic_by_lag_sec: dict[int, LagExecutionOutcome]
    forgot_1515_exit_inr: float | None = None
    forgot_1515_gross_pnl_inr: float = 0.0
    forgot_1515_cost_breakdown: StatutoryCostBreakdown
    forgot_1515_net_pnl_inr: float = 0.0
    forgot_1515_daily_mtm_curve: list[DailyMtmPoint] = Field(default_factory=list)
    claimed_daily_mtm_curve: list[DailyMtmPoint] = Field(default_factory=list)
    physical_delivery_margin_required_inr: float = 0.0
    entry_price_inflation_inr: float = 0.0
    is_edited_after_post: bool = False
    is_deleted_by_admin: bool = False
    is_disputed_parse: bool = False
    dispute_notes: list[str] = Field(default_factory=list)
    danger_badges: list[DangerBadgeCode] = Field(default_factory=list)


# ============================================================================
# TypeAdapters & Validation Helpers for Discriminated Unions
# ============================================================================

AUDITED_TRADE_ROW_ADAPTER: TypeAdapter[AuditedTradeRow] = TypeAdapter(AuditedTradeRow)
CHANNEL_AUDIT_RESPONSE_ADAPTER: TypeAdapter[ChannelAuditApiResponse] = TypeAdapter(
    ChannelAuditApiResponse
)
BOT_QUICK_CHECK_RESPONSE_ADAPTER: TypeAdapter[BotQuickCheckResponse] = TypeAdapter(
    BotQuickCheckResponse
)
QR_SESSION_STATUS_ADAPTER: TypeAdapter[QrSessionStatusResponse] = TypeAdapter(
    QrSessionStatusResponse
)


def validate_audited_trade_row(payload: Any) -> AuditedTradeRow:
    return AUDITED_TRADE_ROW_ADAPTER.validate_python(payload)


def validate_channel_audit_response(payload: Any) -> ChannelAuditApiResponse:
    return CHANNEL_AUDIT_RESPONSE_ADAPTER.validate_python(payload)


def validate_bot_quick_check_response(payload: Any) -> BotQuickCheckResponse:
    return BOT_QUICK_CHECK_RESPONSE_ADAPTER.validate_python(payload)


def validate_qr_session_status(payload: Any) -> QrSessionStatusResponse:
    return QR_SESSION_STATUS_ADAPTER.validate_python(payload)


# ============================================================================
# Canonical Seed Loaders
# ============================================================================


def resolve_seeds_dir(seeds_dir: str | Path | None = None) -> Path:
    if seeds_dir is not None:
        return Path(seeds_dir)
    return Path(os.environ.get("TRUEPNL_SEEDS_DIR", str(CONTRACTS_ROOT_DIR / "seeds")))


def load_sebi_registry(seeds_dir: str | Path | None = None) -> list[SebiRegistryEntry]:
    base = resolve_seeds_dir(seeds_dir)
    raw = json.loads((base / "sebi_registry.json").read_text(encoding="utf-8"))
    return [SebiRegistryEntry.model_validate(item) for item in raw]


def load_seed_channel_bundles(seeds_dir: str | Path | None = None) -> dict[str, SeedChannelBundle]:
    base = resolve_seeds_dir(seeds_dir) / "channels"
    bundles: dict[str, SeedChannelBundle] = {}
    for cid in SEED_CHANNEL_IDS:
        raw = json.loads((base / f"{cid}.json").read_text(encoding="utf-8"))
        bundle = SeedChannelBundle.model_validate(raw)
        bundles[bundle.channel_id] = bundle
    return bundles


def load_market_bars(seeds_dir: str | Path | None = None) -> dict[str, list[MarketBar]]:
    base = resolve_seeds_dir(seeds_dir)
    raw: dict[str, list[dict[str, Any]]] = json.loads(
        (base / "market_bars.json").read_text(encoding="utf-8")
    )
    return {
        inst_key: [MarketBar.model_validate(bar) for bar in bar_list]
        for inst_key, bar_list in raw.items()
    }


def load_parser_fixtures(
    seeds_dir: str | Path | None = None,
) -> dict[str, ParserFixtureEnvelope]:
    base = resolve_seeds_dir(seeds_dir)
    raw = json.loads((base / "parser_fixtures.json").read_text(encoding="utf-8"))
    parsed = [ParserFixtureEnvelope.model_validate(item) for item in raw]
    return {
        (normalize_text_nfc(item.match_raw_text) or "").strip(): item
        for item in parsed
    }


__all__ = [
    "AUDITED_TRADE_ROW_ADAPTER",
    "ArchivedEventProofItem",
    "AuditedTradeRow",
    "BNS356_FORBIDDEN_PATTERNS",
    "BOT_CHECK_PRESETS",
    "BOT_QUICK_CHECK_RESPONSE_ADAPTER",
    "Badge1EditDelete",
    "Badge2FakePrice",
    "Badge3NoSlHeroZero",
    "Badge4BrokerageBurn",
    "Badge5ScamAndSebi",
    "BotCheckPreset",
    "BotForwardCheckRequest",
    "BotIntradayEmbargoMaskedVerdict",
    "BotNonSignalScamOrNoiseVerdict",
    "BotPresetGroup",
    "BotQuickCheckResponse",
    "BotSettled3LineVerdict",
    "CHANNEL_AUDIT_RESPONSE_ADAPTER",
    "CHANNEL_ID_PATTERN",
    "CONTRACTS_ROOT_DIR",
    "ChannelAuditApiResponse",
    "ChannelId",
    "ChannelSummaryCard",
    "ChannelsListApiResponse",
    "DANGER_BADGE_CODES",
    "DEFAULT_DEMO_JOINED_AT_IST",
    "DEFAULT_LOCAL_REF_CLOCK_IST",
    "DEFAULT_SCHEMAS_DIR",
    "DEFAULT_SEEDS_DIR",
    "DailyMtmPoint",
    "DangerBadgeCode",
    "Direction",
    "DisputeNoteRequest",
    "DisputeNoteResponse",
    "EVENT_ID_PATTERN",
    "EmbargoedIntradayTradeRow",
    "EmptyChannelAuditResponse",
    "EntryCondition",
    "EventId",
    "ExecutionStatus",
    "ExpiryScope",
    "ExtractedSignalContract",
    "ForensicScorecard5Badges",
    "GENESIS_HASH",
    "HealthApiResponse",
    "HoldingHorizon",
    "IngestionTier",
    "InstrumentType",
    "LagExecutionOutcome",
    "MarketBar",
    "MediaType",
    "MerkleSiblingItem",
    "MessageEventType",
    "MessageIntent",
    "OptionType",
    "OrderTriggerType",
    "PARSE_SCHEMA_VERSION",
    "ParserFixtureEnvelope",
    "PopulatedChannelAuditResponse",
    "QR_SESSION_STATUS_ADAPTER",
    "QrAwaitingScanStatus",
    "QrBindChannelRequest",
    "QrBoundStatus",
    "QrExpiredStatus",
    "QrFloodWaitErrorStatus",
    "QrScannedPickChannelStatus",
    "QrSessionStartRequest",
    "QrSessionStartResponse",
    "QrSessionStatusResponse",
    "RawTelegramEvent",
    "ReactionLagSec",
    "RupeeSimulator100k",
    "SCHEMA_VERSION",
    "SEBI_REG_NO_PATTERN",
    "SEED_CHANNEL_IDS",
    "SENTINEL_OPEN_EMBARGO_IST",
    "SIGNAL_ID_PATTERN",
    "STATUTORY_DISCLAIMER_TEXT",
    "SanitizedChannelOption",
    "ScamCategory",
    "SebiRegistryEntry",
    "SebiStatus",
    "SeedChannelBundle",
    "Segment",
    "SettledExecutionStatus",
    "SettledInspectableTradeRow",
    "SignalId",
    "SignalMutationEvent",
    "StatutoryCostBreakdown",
    "StrictContractModel",
    "TELEGRAM_BOT_API_CHANNEL_OFFSET",
    "TRADE_ID_PATTERN",
    "ThreeLineSeriesPoint",
    "TradeExecutionInput",
    "TradeId",
    "TradeLedgerRecord",
    "TradeTamperAndCostProof",
    "TrancheExitRecord",
    "UnlinkChannelRequest",
    "UnlinkChannelResponse",
    "UnparsedMediaTelemetry",
    "VerificationTier",
    "WindowKey",
    "assert_bns356_compliant",
    "build_event_id",
    "build_signal_id",
    "build_trade_id",
    "compute_six_hour_slot",
    "find_bns356_violations",
    "format_canonical_instrument_key",
    "load_market_bars",
    "load_parser_fixtures",
    "load_sebi_registry",
    "load_seed_channel_bundles",
    "normalize_channel_id",
    "normalize_text_nfc",
    "resolve_seeds_dir",
    "validate_audited_trade_row",
    "validate_bot_quick_check_response",
    "validate_channel_audit_response",
    "validate_qr_session_status",
]
