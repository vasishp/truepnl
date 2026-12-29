"""Domain models and forensic telemetry containers for TradeLifecycleFSM."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from truepnl_contracts import (
    Badge5ScamAndSebi,
    ChannelId,
    Direction,
    EntryCondition,
    EventId,
    ExpiryScope,
    HoldingHorizon,
    InstrumentType,
    OptionType,
    SignalId,
    StrictContractModel,
    TradeExecutionInput,
    TradeId,
    UnparsedMediaTelemetry,
)

from .boundary_validator import ValidatedMessageEnvelope

ParserMode = Literal["MVP_TEXT_ONLY", "PHASE2_MULTIMODAL"]

FsmTradeState = Literal[
    "PENDING_ENTRY",
    "ACTIVE",
    "PARTIALLY_CLOSED",
    "CLOSED",
    "CANCELLED",
    "UNEXECUTABLE_AMBIGUOUS",
    "UNEXECUTABLE_INCOMPLETE",
    "UNEXECUTABLE_MISSING_EXPIRY",
    "UNEXECUTABLE_OFF_MARKET",
]


@dataclass
class ClosedTranche:
    weight: float
    exit_price: float
    points_pnl: float
    reason: str
    closed_at_sec: float


@dataclass
class FsmTradeRecord:
    trade_id: TradeId
    signal_id: SignalId
    channel_id: ChannelId
    origin_msg_id: int
    instrument_key: str
    shorthand_key: str
    underlying: str
    instrument_type: InstrumentType
    strike: float | None
    option_type: OptionType
    expiry_scope: ExpiryScope | None
    holding_horizon: HoldingHorizon
    direction: Direction
    entry_condition: EntryCondition
    entry_low: float
    entry_high: float
    immutable_v0_stop_loss: float | None
    active_stop_loss: float | None
    targets: list[float]
    state: FsmTradeState
    opened_ingested_at_sec: float
    filled_entry_price: float | None = None
    filled_at_sec: float | None = None
    lot_units: int = 1
    remaining_weight: float = 1.0
    closed_tranches: list[ClosedTranche] = field(default_factory=list)
    is_edited_after_post: bool = False
    is_deleted_by_admin: bool = False
    ambiguity_flagged: bool = False
    averaging_down_no_sl: bool = False
    fake_running_price_pts: float = 0.0
    disputed_parse: bool = False
    dispute_notes: list[str] = field(default_factory=list)
    embargo_lifted: bool = False
    tamper_notes: list[str] = field(default_factory=list)

    def weighted_realized_points(self) -> float:
        return round(sum(t.weight * t.points_pnl for t in self.closed_tranches), 4)

    def mark_to_market_points(self, current_ltp: float) -> float:
        if self.filled_entry_price is None:
            return 0.0
        mult = 1.0 if self.direction == "BUY" else -1.0
        unrealized = self.remaining_weight * mult * (current_ltp - self.filled_entry_price)
        return round(self.weighted_realized_points() + unrealized, 4)


@dataclass
class ArchivedMessageState:
    telegram_msg_id: int
    original_event_id: EventId
    original_ingested_at_sec: float
    original_telegram_date: int | None
    v0_raw_text: str
    latest_raw_text: str
    v0_envelope: ValidatedMessageEnvelope | None
    linked_trade_id: TradeId | None = None
    is_deleted_by_admin: bool = False
    edit_history: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class TransitionReceipt:
    channel_id: ChannelId
    event_id: EventId
    action_taken: str
    trade_id: TradeId | None
    idempotent_replay: bool = False
    notes: str = ""
    spot_check_execution_input: TradeExecutionInput | None = None
    scam_flags: tuple[str, ...] = ()


class ChannelForensicTelemetry(StrictContractModel):
    """Aggregated channel forensic counters ready for W2-API-BFF scorecard assembly."""

    channel_id: ChannelId
    retroactive_edit_count: int
    deleted_signal_count: int
    deleted_losing_count: int
    disqualified_forwarded_count: int
    stale_expiry_count: int
    quarantined_backfill_edits_count: int
    missing_sl_count: int
    hero_zero_count: int
    averaging_down_no_sl_count: int
    missing_expiry_quarantine_count: int
    fake_price_count: int
    fork_manipulation_count: int
    unverified_boast_count: int
    prompt_injection_attempt_count: int
    disputed_parse_count: int
    has_stream_gap_warning: bool
    has_affiliate_demat_link: bool
    edited_after_post_msg_ids: list[int]
    deleted_msg_ids: list[int]
    disputed_notes_by_trade_id: dict[str, list[str]]
    scam_flags: list[str]
    unparsed_media: UnparsedMediaTelemetry
    scam_and_sebi: Badge5ScamAndSebi
