"""Append-only ArchiveStore protocol, SQLite & Firestore adapters, DISPUTED_PARSE, and O(K) carry."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
import json
import os
from pathlib import Path
import sqlite3
from typing import Any, Literal, Protocol

from truepnl_contracts import (
    DEFAULT_LOCAL_REF_CLOCK_IST,
    GENESIS_HASH,
    ChannelId,
    DisputeNoteResponse,
    IngestionTier,
    MediaType,
    MerkleSiblingItem,
    MessageEventType,
    RawTelegramEvent,
    StrictContractModel,
    TradeId,
    TradeLedgerRecord,
    VerificationTier,
)
from .merkle_worm import (
    ChannelDailyTip,
    DailyMerkleAnchor,
    TamperVerificationError,
    serialize_rollup_compact,
    verify_channel_chain,
    verify_merkle_proof,
)
from .normalizer import (
    ArchivedMessageEvent,
    build_event_id,
    compute_event_sha256,
    epoch_ms_to_ist_iso,
    normalize_channel_id,
    normalize_text_nfc,
)

ThreeLineTuple = tuple[float, float, float]


@dataclass(frozen=True)
class SimulatedThreeLineTrade:
    """Time-indexed 3-line MTM valuation (claimed, realistic_60s, forgot_1515) for O(K) snapshot."""

    trade_id: str
    signal_ts_ms: int
    mtm_3line_timeline: dict[int, ThreeLineTuple]

    def value_3line_at(self, ts_ms: int) -> ThreeLineTuple:
        if ts_ms < self.signal_ts_ms:
            return (0.0, 0.0, 0.0)
        eligible = [t for t in self.mtm_3line_timeline if t <= ts_ms]
        if not eligible:
            return (0.0, 0.0, 0.0)
        return self.mtm_3line_timeline[max(eligible)]

    def is_closed_by(self, ts_ms: int) -> bool:
        return ts_ms >= max(self.mtm_3line_timeline)


class ChannelLinkRecord(StrictContractModel):
    """Link-time O(K) 3-line snapshot isolating S_user = {i : signal_ts >= joined_at}."""

    user_id: str
    channel_id: ChannelId
    joined_at_ist: str
    joined_at_ms: int
    status: Literal["ACTIVE", "REVOKED"] = "ACTIVE"
    join_seq_no: int = 0
    join_cum_3line: ThreeLineTuple = (0.0, 0.0, 0.0)
    pre_join_open_3line_by_trade: dict[str, ThreeLineTuple] = {}
    settled_carry_3line_inr: ThreeLineTuple = (0.0, 0.0, 0.0)
    quarantined_backfill_edits_count: int = 0


def capture_3line_cohort_snapshot(
    *,
    user_id: str,
    channel_id: int | str,
    joined_at_ist: str,
    joined_at_ms: int,
    join_seq_no: int = 0,
    all_trades: Sequence[SimulatedThreeLineTrade] = (),
    quarantined_backfill_edits_count: int = 0,
) -> ChannelLinkRecord:
    norm_cid = normalize_channel_id(channel_id)
    cum_c = round(sum(t.value_3line_at(joined_at_ms)[0] for t in all_trades), 4)
    cum_r = round(sum(t.value_3line_at(joined_at_ms)[1] for t in all_trades), 4)
    cum_f = round(sum(t.value_3line_at(joined_at_ms)[2] for t in all_trades), 4)
    pre_open: dict[str, ThreeLineTuple] = {}
    for t in all_trades:
        if t.signal_ts_ms < joined_at_ms and not t.is_closed_by(joined_at_ms):
            v = t.value_3line_at(joined_at_ms)
            pre_open[t.trade_id] = (round(v[0], 4), round(v[1], 4), round(v[2], 4))
    return ChannelLinkRecord(
        user_id=user_id,
        channel_id=norm_cid,
        joined_at_ist=joined_at_ist,
        joined_at_ms=joined_at_ms,
        status="ACTIVE",
        join_seq_no=join_seq_no,
        join_cum_3line=(cum_c, cum_r, cum_f),
        pre_join_open_3line_by_trade=pre_open,
        quarantined_backfill_edits_count=quarantined_backfill_edits_count,
    )


def evaluate_since_joined_3line_o_k(
    *,
    channel_cum_3line_now: ThreeLineTuple,
    link_record: ChannelLinkRecord,
    carry_trade_values_now: dict[str, ThreeLineTuple],
) -> ThreeLineTuple:
    """Compute exact 3-line post-join P&L in O(K) with zero pre-join open-trade contamination."""
    results: list[float] = []
    for idx in range(3):
        raw_delta = channel_cum_3line_now[idx] - link_record.join_cum_3line[idx]
        carry_contamination = link_record.settled_carry_3line_inr[idx]
        for tid, join_3l in link_record.pre_join_open_3line_by_trade.items():
            if tid in carry_trade_values_now:
                carry_contamination += carry_trade_values_now[tid][idx] - join_3l[idx]
        results.append(round(raw_delta - carry_contamination, 4))
    return (results[0], results[1], results[2])


class DisputeAnnotation(StrictContractModel):
    trade_id: TradeId
    channel_id: ChannelId
    admin_or_user_note: str
    created_at_ist: str
    preserved_realistic_net_pnl_inr: float


class ChannelHeadState(StrictContractModel):
    channel_id: ChannelId
    title: str
    handle: str | None = None
    noforwards_default: bool = False
    latest_seq_no: int = 0
    latest_event_hash: str = GENESIS_HASH
    local_pts: int | None = None
    last_ingested_at_ist: str = DEFAULT_LOCAL_REF_CLOCK_IST
    has_stream_gap_warning: bool = False


class ArchiveStore(Protocol):
    """Typed storage port shared across SQLite local mode and Cloud Firestore Native mode."""

    def upsert_channel_metadata(
        self,
        channel_id: int | str,
        *,
        title: str,
        handle: str | None = None,
        noforwards_default: bool = False,
    ) -> ChannelHeadState: ...

    def get_channel_head(self, channel_id: int | str) -> ChannelHeadState | None: ...
    def list_channels(self) -> list[ChannelHeadState]: ...

    def append_raw_event(
        self, event: RawTelegramEvent
    ) -> tuple[ArchivedMessageEvent, bool]: ...

    def append_event(
        self,
        *,
        channel_id: int | str,
        telegram_msg_id: int,
        event_type: MessageEventType,
        server_ingested_at_ms: int,
        server_ingested_at_ist: str | None = None,
        raw_text: str | None = None,
        telegram_date: int | None = None,
        telegram_edit_date: int | None = None,
        pts: int | None = None,
        observed_utc_sec: int | None = None,
        reply_to_msg_id: int | None = None,
        grouped_id: str | None = None,
        noforwards: bool = False,
        is_forwarded: bool = False,
        forward_date: int | None = None,
        forward_from_channel_id: int | str | None = None,
        forward_from_msg_id: int | None = None,
        media_type: MediaType = "NONE",
        sticker_emoji: str | None = None,
        media_sha256: str | None = None,
        verification_tier: VerificationTier = "LIVE_STREAM_VERIFIED",
        ingestion_tier: IngestionTier = "TIER_A_PUBLIC_POOL",
    ) -> tuple[ArchivedMessageEvent, bool]: ...

    def get_channel_events(
        self, channel_id: int | str, *, verify: bool = True
    ) -> list[ArchivedMessageEvent]: ...

    def get_events_by_ids(
        self, channel_id: int | str, event_ids: Sequence[str]
    ) -> list[ArchivedMessageEvent]: ...

    def verify_channel_integrity(self, channel_id: int | str) -> ChannelHeadState: ...

    def save_daily_merkle_anchor(
        self, date_ist: str, anchor: DailyMerkleAnchor
    ) -> str: ...

    def get_merkle_proof_for_channel(
        self, channel_id: int | str, date_ist: str | None = None
    ) -> tuple[str, list[MerkleSiblingItem]]: ...

    def verify_against_merkle_anchor(
        self, channel_id: int | str, date_ist: str
    ) -> list[MerkleSiblingItem]: ...

    def save_rollup(
        self, channel_id: int | str, window_id: str, payload: dict[str, Any]
    ) -> int: ...

    def get_rollup(
        self, channel_id: int | str, window_id: str
    ) -> dict[str, Any] | None: ...

    def save_trades(
        self, channel_id: int | str, trades: Sequence[TradeLedgerRecord]
    ) -> None: ...

    def get_trades(self, channel_id: int | str) -> list[TradeLedgerRecord]: ...

    def get_trade(
        self, channel_id: int | str, trade_id: str
    ) -> TradeLedgerRecord | None: ...

    def append_dispute_note(
        self,
        *,
        channel_id: int | str,
        trade_id: str,
        note: str,
        created_at_ist: str = DEFAULT_LOCAL_REF_CLOCK_IST,
    ) -> DisputeNoteResponse: ...

    def save_channel_link(self, link: ChannelLinkRecord) -> None: ...

    def get_channel_link(
        self, user_id: str, channel_id: int | str
    ) -> ChannelLinkRecord | None: ...

    def list_active_user_linked_channels(
        self, user_id: str = "default_local_user"
    ) -> set[str]: ...

    def revoke_channel_link(self, user_id: str, channel_id: int | str) -> bool: ...

    def save_encrypted_session(self, user_id: str, bundle_dict: dict[str, Any]) -> None: ...
    def get_encrypted_session(self, user_id: str) -> dict[str, Any] | None: ...
    def delete_encrypted_session_and_user_pii(self, user_id: str) -> bool: ...


from .firestore_store import FirestoreNativeAppendOnlyStore, create_archive_store  # noqa: E402
from .sqlite_store import SqliteAppendOnlyStore  # noqa: E402

