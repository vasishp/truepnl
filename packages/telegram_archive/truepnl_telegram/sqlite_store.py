"""SQLite append-only ArchiveStore implementation for hermetic TRUEPNL_ENV=local."""

from __future__ import annotations

from collections.abc import Sequence
import json
import os
from pathlib import Path
import sqlite3
from typing import Any

from truepnl_contracts import (
    DEFAULT_LOCAL_REF_CLOCK_IST,
    GENESIS_HASH,
    DisputeNoteResponse,
    IngestionTier,
    MediaType,
    MerkleSiblingItem,
    MessageEventType,
    RawTelegramEvent,
    TradeLedgerRecord,
    VerificationTier,
)
from .archive_store import (
    ChannelHeadState,
    ChannelLinkRecord,
    DisputeAnnotation,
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

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS channels (
    channel_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    handle TEXT,
    noforwards_default INTEGER NOT NULL DEFAULT 0,
    latest_seq_no INTEGER NOT NULL DEFAULT 0,
    latest_event_hash TEXT NOT NULL,
    local_pts INTEGER,
    last_ingested_at_ist TEXT NOT NULL,
    has_stream_gap_warning INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS message_events (
    channel_id TEXT NOT NULL,
    event_id TEXT NOT NULL,
    seq_no INTEGER NOT NULL,
    telegram_msg_id INTEGER NOT NULL,
    event_type TEXT NOT NULL,
    verification_tier TEXT NOT NULL,
    ingestion_tier TEXT NOT NULL,
    pts INTEGER,
    telegram_date INTEGER,
    telegram_edit_date INTEGER,
    server_ingested_at_ist TEXT NOT NULL,
    server_ingested_at_ms INTEGER NOT NULL,
    raw_text TEXT,
    reply_to_msg_id INTEGER,
    grouped_id TEXT,
    noforwards INTEGER NOT NULL DEFAULT 0,
    is_forwarded INTEGER NOT NULL DEFAULT 0,
    forward_date INTEGER,
    forward_from_channel_id TEXT,
    forward_from_msg_id INTEGER,
    media_type TEXT NOT NULL DEFAULT 'NONE',
    sticker_emoji TEXT,
    media_sha256 TEXT,
    prev_event_hash TEXT NOT NULL,
    event_sha256 TEXT NOT NULL,
    PRIMARY KEY (channel_id, event_id),
    UNIQUE (channel_id, seq_no)
);

CREATE TABLE IF NOT EXISTS merkle_anchors (
    date_ist TEXT PRIMARY KEY,
    root_hash TEXT NOT NULL,
    tips_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS rollups (
    channel_id TEXT NOT NULL,
    window_id TEXT NOT NULL,
    compact_json BLOB NOT NULL,
    PRIMARY KEY (channel_id, window_id)
);

CREATE TABLE IF NOT EXISTS trades (
    channel_id TEXT NOT NULL,
    trade_id TEXT NOT NULL,
    trade_json TEXT NOT NULL,
    PRIMARY KEY (channel_id, trade_id)
);

CREATE TABLE IF NOT EXISTS dispute_annotations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_id TEXT NOT NULL,
    trade_id TEXT NOT NULL,
    note TEXT NOT NULL,
    created_at_ist TEXT NOT NULL,
    preserved_realistic_net_pnl_inr REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS channel_links (
    user_id TEXT NOT NULL,
    channel_id TEXT NOT NULL,
    link_json TEXT NOT NULL,
    PRIMARY KEY (user_id, channel_id)
);

CREATE TABLE IF NOT EXISTS encrypted_sessions (
    user_id TEXT PRIMARY KEY,
    session_json TEXT NOT NULL
);
"""


class SqliteAppendOnlyStore:
    """Deterministic SQLite append-only store verifying SHA-256 chains and Merkle roots."""

    def __init__(self, sqlite_path: str | Path | None = None) -> None:
        resolved = (
            str(sqlite_path)
            if sqlite_path is not None
            else os.environ.get("TRUEPNL_SQLITE_PATH", ":memory:")
        )
        self.sqlite_path = resolved
        if resolved != ":memory:":
            Path(resolved).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(resolved, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        if resolved != ":memory:":
            self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.executescript(_SCHEMA_SQL)
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def upsert_channel_metadata(
        self,
        channel_id: int | str,
        *,
        title: str,
        handle: str | None = None,
        noforwards_default: bool = False,
    ) -> ChannelHeadState:
        norm_cid = normalize_channel_id(channel_id)
        existing = self.get_channel_head(norm_cid)
        if existing is None:
            self._conn.execute(
                """
                INSERT INTO channels (
                    channel_id, title, handle, noforwards_default,
                    latest_seq_no, latest_event_hash, local_pts,
                    last_ingested_at_ist, has_stream_gap_warning
                ) VALUES (?, ?, ?, ?, 0, ?, NULL, ?, 0)
                """,
                (
                    norm_cid,
                    title,
                    handle,
                    int(noforwards_default),
                    GENESIS_HASH,
                    DEFAULT_LOCAL_REF_CLOCK_IST,
                ),
            )
        else:
            self._conn.execute(
                """
                UPDATE channels
                SET title = ?, handle = ?, noforwards_default = ?
                WHERE channel_id = ?
                """,
                (title, handle, int(noforwards_default), norm_cid),
            )
        self._conn.commit()
        head = self.get_channel_head(norm_cid)
        assert head is not None
        return head

    def get_channel_head(self, channel_id: int | str) -> ChannelHeadState | None:
        norm_cid = normalize_channel_id(channel_id)
        row = self._conn.execute(
            "SELECT * FROM channels WHERE channel_id = ?", (norm_cid,)
        ).fetchone()
        if row is None:
            return None
        return ChannelHeadState(
            channel_id=row["channel_id"],
            title=row["title"],
            handle=row["handle"],
            noforwards_default=bool(row["noforwards_default"]),
            latest_seq_no=int(row["latest_seq_no"]),
            latest_event_hash=row["latest_event_hash"],
            local_pts=row["local_pts"],
            last_ingested_at_ist=row["last_ingested_at_ist"],
            has_stream_gap_warning=bool(row["has_stream_gap_warning"]),
        )

    def list_channels(self) -> list[ChannelHeadState]:
        rows = self._conn.execute(
            "SELECT channel_id FROM channels ORDER BY channel_id ASC"
        ).fetchall()
        out: list[ChannelHeadState] = []
        for r in rows:
            head = self.get_channel_head(r["channel_id"])
            if head is not None:
                out.append(head)
        return out

    def append_raw_event(
        self, event: RawTelegramEvent
    ) -> tuple[ArchivedMessageEvent, bool]:
        return self.append_event(
            channel_id=event.channel_id,
            telegram_msg_id=event.telegram_msg_id,
            event_type=event.event_type,
            server_ingested_at_ms=event.server_ingested_at_ms,
            server_ingested_at_ist=event.server_ingested_at_ist,
            raw_text=event.raw_text,
            telegram_date=event.telegram_date,
            telegram_edit_date=event.telegram_edit_date,
            pts=event.pts,
            observed_utc_sec=event.server_ingested_at_ms // 1000,
            reply_to_msg_id=event.reply_to_msg_id,
            grouped_id=event.grouped_id,
            noforwards=event.noforwards,
            is_forwarded=event.is_forwarded,
            forward_date=event.forward_date,
            forward_from_channel_id=event.forward_from_channel_id,
            forward_from_msg_id=event.forward_from_msg_id,
            media_type=event.media_type,
            sticker_emoji=event.sticker_emoji,
            media_sha256=event.media_sha256,
            verification_tier=event.verification_tier,
            ingestion_tier=event.ingestion_tier,
        )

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
    ) -> tuple[ArchivedMessageEvent, bool]:
        norm_cid = normalize_channel_id(channel_id)
        norm_fwd = (
            normalize_channel_id(forward_from_channel_id)
            if forward_from_channel_id is not None
            else None
        )
        obs_sec = (
            observed_utc_sec
            if observed_utc_sec is not None
            else (server_ingested_at_ms // 1000)
        )
        norm_text = normalize_text_nfc(raw_text)
        norm_emoji = normalize_text_nfc(sticker_emoji)
        actual_msg_id = (
            0
            if event_type in ("AUDIT_GAP_DETECTED", "CHANNEL_BIO_UPDATED")
            else int(telegram_msg_id)
        )
        event_id = build_event_id(
            actual_msg_id,
            event_type,
            telegram_edit_date=telegram_edit_date,
            pts=pts,
            observed_utc_sec=obs_sec,
            raw_text=norm_text,
        )

        dup_row = self._conn.execute(
            "SELECT * FROM message_events WHERE channel_id = ? AND event_id = ?",
            (norm_cid, event_id),
        ).fetchone()
        if dup_row is not None:
            return self._row_to_event(dup_row), False

        head = self.get_channel_head(norm_cid)
        if head is None:
            head = self.upsert_channel_metadata(
                norm_cid, title=f"Channel {norm_cid}", noforwards_default=noforwards
            )

        next_seq = head.latest_seq_no + 1
        prev_hash = head.latest_event_hash
        ingested_ist = server_ingested_at_ist or epoch_ms_to_ist_iso(server_ingested_at_ms)

        body = {
            "channel_id": norm_cid,
            "event_id": event_id,
            "event_type": event_type,
            "forward_date": forward_date,
            "forward_from_channel_id": norm_fwd,
            "forward_from_msg_id": forward_from_msg_id,
            "grouped_id": grouped_id,
            "is_forwarded": is_forwarded,
            "media_sha256": media_sha256,
            "media_type": media_type,
            "noforwards": noforwards,
            "prev_event_hash": prev_hash,
            "pts": pts,
            "raw_text": norm_text,
            "reply_to_msg_id": reply_to_msg_id,
            "seq_no": next_seq,
            "server_ingested_at_ms": server_ingested_at_ms,
            "sticker_emoji": norm_emoji,
            "telegram_date": telegram_date,
            "telegram_edit_date": telegram_edit_date,
            "telegram_msg_id": actual_msg_id,
            "verification_tier": verification_tier,
        }
        digest = compute_event_sha256(body)
        evt = ArchivedMessageEvent(
            channel_id=norm_cid,
            event_id=event_id,
            seq_no=next_seq,
            telegram_msg_id=actual_msg_id,
            event_type=event_type,
            verification_tier=verification_tier,
            ingestion_tier=ingestion_tier,
            pts=pts,
            telegram_date=telegram_date,
            telegram_edit_date=telegram_edit_date,
            server_ingested_at_ist=ingested_ist,
            server_ingested_at_ms=server_ingested_at_ms,
            raw_text=norm_text,
            reply_to_msg_id=reply_to_msg_id,
            grouped_id=grouped_id,
            noforwards=noforwards,
            is_forwarded=is_forwarded,
            forward_date=forward_date,
            forward_from_channel_id=norm_fwd,
            forward_from_msg_id=forward_from_msg_id,
            media_type=media_type,
            sticker_emoji=norm_emoji,
            media_sha256=media_sha256,
            prev_event_hash=prev_hash,
            event_sha256=digest,
        )

        new_pts = pts if pts is not None else head.local_pts
        gap_warn = head.has_stream_gap_warning or (event_type == "AUDIT_GAP_DETECTED")
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO message_events VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                )
                """,
                (
                    evt.channel_id,
                    evt.event_id,
                    evt.seq_no,
                    evt.telegram_msg_id,
                    evt.event_type,
                    evt.verification_tier,
                    evt.ingestion_tier,
                    evt.pts,
                    evt.telegram_date,
                    evt.telegram_edit_date,
                    evt.server_ingested_at_ist,
                    evt.server_ingested_at_ms,
                    evt.raw_text,
                    evt.reply_to_msg_id,
                    evt.grouped_id,
                    int(evt.noforwards),
                    int(evt.is_forwarded),
                    evt.forward_date,
                    evt.forward_from_channel_id,
                    evt.forward_from_msg_id,
                    evt.media_type,
                    evt.sticker_emoji,
                    evt.media_sha256,
                    evt.prev_event_hash,
                    evt.event_sha256,
                ),
            )
            self._conn.execute(
                """
                UPDATE channels
                SET latest_seq_no = ?, latest_event_hash = ?, local_pts = ?,
                    last_ingested_at_ist = ?, has_stream_gap_warning = ?
                WHERE channel_id = ?
                """,
                (next_seq, digest, new_pts, ingested_ist, int(gap_warn), norm_cid),
            )
        return evt, True

    @staticmethod
    def _row_to_event(row: sqlite3.Row) -> ArchivedMessageEvent:
        return ArchivedMessageEvent(
            channel_id=row["channel_id"],
            event_id=row["event_id"],
            seq_no=int(row["seq_no"]),
            telegram_msg_id=int(row["telegram_msg_id"]),
            event_type=row["event_type"],
            verification_tier=row["verification_tier"],
            ingestion_tier=row["ingestion_tier"],
            pts=row["pts"],
            telegram_date=row["telegram_date"],
            telegram_edit_date=row["telegram_edit_date"],
            server_ingested_at_ist=row["server_ingested_at_ist"],
            server_ingested_at_ms=int(row["server_ingested_at_ms"]),
            raw_text=row["raw_text"],
            reply_to_msg_id=row["reply_to_msg_id"],
            grouped_id=row["grouped_id"],
            noforwards=bool(row["noforwards"]),
            is_forwarded=bool(row["is_forwarded"]),
            forward_date=row["forward_date"],
            forward_from_channel_id=row["forward_from_channel_id"],
            forward_from_msg_id=row["forward_from_msg_id"],
            media_type=row["media_type"],
            sticker_emoji=row["sticker_emoji"],
            media_sha256=row["media_sha256"],
            prev_event_hash=row["prev_event_hash"],
            event_sha256=row["event_sha256"],
        )

    def get_channel_events(
        self, channel_id: int | str, *, verify: bool = True
    ) -> list[ArchivedMessageEvent]:
        norm_cid = normalize_channel_id(channel_id)
        rows = self._conn.execute(
            "SELECT * FROM message_events WHERE channel_id = ? ORDER BY seq_no ASC",
            (norm_cid,),
        ).fetchall()
        events = [self._row_to_event(r) for r in rows]
        if verify:
            head = self.get_channel_head(norm_cid)
            if head is not None:
                verify_channel_chain(
                    events,
                    head.latest_seq_no,
                    head.latest_event_hash,
                    raise_on_error=True,
                )
        return events

    def get_events_by_ids(
        self, channel_id: int | str, event_ids: Sequence[str]
    ) -> list[ArchivedMessageEvent]:
        all_evts = {e.event_id: e for e in self.get_channel_events(channel_id, verify=True)}
        return [all_evts[eid] for eid in event_ids if eid in all_evts]

    def verify_channel_integrity(self, channel_id: int | str) -> ChannelHeadState:
        norm_cid = normalize_channel_id(channel_id)
        head = self.get_channel_head(norm_cid)
        if head is None:
            raise KeyError(f"Unknown channel_id: {norm_cid}")
        events = self.get_channel_events(norm_cid, verify=False)
        verify_channel_chain(
            events, head.latest_seq_no, head.latest_event_hash, raise_on_error=True
        )
        return head

    def save_daily_merkle_anchor(
        self, date_ist: str, anchor: DailyMerkleAnchor
    ) -> str:
        tips_payload = [
            {
                "channel_id": t.channel_id,
                "date_ist": t.date_ist,
                "latest_seq_no": t.latest_seq_no,
                "latest_event_hash": t.latest_event_hash,
            }
            for t in anchor.sorted_tips
        ]
        with self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO merkle_anchors VALUES (?, ?, ?)",
                (date_ist, anchor.root_hash, json.dumps(tips_payload)),
            )
        return anchor.root_hash

    def _load_anchor(self, date_ist: str | None = None) -> DailyMerkleAnchor:
        if date_ist is not None:
            row = self._conn.execute(
                "SELECT * FROM merkle_anchors WHERE date_ist = ?", (date_ist,)
            ).fetchone()
        else:
            row = self._conn.execute(
                "SELECT * FROM merkle_anchors ORDER BY date_ist DESC LIMIT 1"
            ).fetchone()
        if row is None:
            raise KeyError(f"No Merkle anchor stored for date_ist={date_ist}")
        tips = [ChannelDailyTip(**item) for item in json.loads(row["tips_json"])]
        return DailyMerkleAnchor(row["date_ist"], tips)

    def get_merkle_proof_for_channel(
        self, channel_id: int | str, date_ist: str | None = None
    ) -> tuple[str, list[MerkleSiblingItem]]:
        anchor = self._load_anchor(date_ist)
        return anchor.root_hash, anchor.generate_proof(channel_id)

    def verify_against_merkle_anchor(
        self, channel_id: int | str, date_ist: str
    ) -> list[MerkleSiblingItem]:
        head = self.verify_channel_integrity(channel_id)
        anchor = self._load_anchor(date_ist)
        siblings = anchor.generate_proof(head.channel_id)
        local_tip = ChannelDailyTip(
            channel_id=head.channel_id,
            date_ist=date_ist,
            latest_seq_no=head.latest_seq_no,
            latest_event_hash=head.latest_event_hash,
        )
        verify_merkle_proof(
            local_tip, siblings, anchor.root_hash, raise_on_error=True
        )
        return siblings

    def save_rollup(
        self, channel_id: int | str, window_id: str, payload: dict[str, Any]
    ) -> int:
        norm_cid = normalize_channel_id(channel_id)
        compact = serialize_rollup_compact(payload)
        with self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO rollups VALUES (?, ?, ?)",
                (norm_cid, window_id, compact),
            )
        return len(compact)

    def get_rollup(
        self, channel_id: int | str, window_id: str
    ) -> dict[str, Any] | None:
        norm_cid = normalize_channel_id(channel_id)
        row = self._conn.execute(
            "SELECT compact_json FROM rollups WHERE channel_id = ? AND window_id = ?",
            (norm_cid, window_id),
        ).fetchone()
        if row is None:
            return None
        loaded: dict[str, Any] = json.loads(bytes(row["compact_json"]).decode("utf-8"))
        return loaded

    def save_trades(
        self, channel_id: int | str, trades: Sequence[TradeLedgerRecord]
    ) -> None:
        norm_cid = normalize_channel_id(channel_id)
        with self._conn:
            for tr in trades:
                self._conn.execute(
                    "INSERT OR REPLACE INTO trades VALUES (?, ?, ?)",
                    (norm_cid, tr.trade_id, tr.model_dump_json()),
                )

    def _overlay_disputes(self, trade: TradeLedgerRecord) -> TradeLedgerRecord:
        rows = self._conn.execute(
            "SELECT note FROM dispute_annotations WHERE channel_id = ? AND trade_id = ? ORDER BY id ASC",
            (trade.channel_id, trade.trade_id),
        ).fetchall()
        if not rows:
            return trade
        merged_notes = list(trade.dispute_notes) + [
            r["note"] for r in rows if r["note"] not in trade.dispute_notes
        ]
        return trade.model_copy(
            update={"is_disputed_parse": True, "dispute_notes": merged_notes}
        )

    def get_trades(self, channel_id: int | str) -> list[TradeLedgerRecord]:
        norm_cid = normalize_channel_id(channel_id)
        rows = self._conn.execute(
            "SELECT trade_json FROM trades WHERE channel_id = ? ORDER BY rowid ASC",
            (norm_cid,),
        ).fetchall()
        return [
            self._overlay_disputes(TradeLedgerRecord.model_validate_json(r["trade_json"]))
            for r in rows
        ]

    def get_trade(
        self, channel_id: int | str, trade_id: str
    ) -> TradeLedgerRecord | None:
        norm_cid = normalize_channel_id(channel_id)
        row = self._conn.execute(
            "SELECT trade_json FROM trades WHERE channel_id = ? AND trade_id = ?",
            (norm_cid, trade_id),
        ).fetchone()
        if row is None:
            return None
        return self._overlay_disputes(
            TradeLedgerRecord.model_validate_json(row["trade_json"])
        )

    def append_dispute_note(
        self,
        *,
        channel_id: int | str,
        trade_id: str,
        note: str,
        created_at_ist: str = DEFAULT_LOCAL_REF_CLOCK_IST,
    ) -> DisputeNoteResponse:
        norm_cid = normalize_channel_id(channel_id)
        trade = self.get_trade(norm_cid, trade_id)
        if trade is None:
            raise KeyError(f"Unknown trade {trade_id} on {norm_cid}")
        clean_note = (normalize_text_nfc(note) or "").strip()
        if not (10 <= len(clean_note) <= 500):
            raise ValueError("Dispute note must be between 10 and 500 characters")
        lag60 = trade.realistic_by_lag_sec.get(60)
        preserved_pnl = lag60.net_pnl_inr if lag60 is not None else 0.0
        ann = DisputeAnnotation(
            trade_id=trade.trade_id,
            channel_id=norm_cid,
            admin_or_user_note=clean_note,
            created_at_ist=created_at_ist,
            preserved_realistic_net_pnl_inr=preserved_pnl,
        )
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO dispute_annotations (
                    channel_id, trade_id, note, created_at_ist, preserved_realistic_net_pnl_inr
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    ann.channel_id,
                    ann.trade_id,
                    ann.admin_or_user_note,
                    ann.created_at_ist,
                    ann.preserved_realistic_net_pnl_inr,
                ),
            )
        return DisputeNoteResponse(
            trade_id=trade.trade_id,
            preserved_realistic_net_pnl_inr=preserved_pnl,
        )

    def save_channel_link(self, link: ChannelLinkRecord) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO channel_links VALUES (?, ?, ?)",
                (link.user_id, link.channel_id, link.model_dump_json()),
            )

    def get_channel_link(
        self, user_id: str, channel_id: int | str
    ) -> ChannelLinkRecord | None:
        norm_cid = normalize_channel_id(channel_id)
        row = self._conn.execute(
            "SELECT link_json FROM channel_links WHERE user_id = ? AND channel_id = ?",
            (user_id, norm_cid),
        ).fetchone()
        if row is None:
            return None
        return ChannelLinkRecord.model_validate_json(row["link_json"])

    def list_active_user_linked_channels(
        self, user_id: str = "default_local_user"
    ) -> set[str]:
        rows = self._conn.execute(
            "SELECT link_json FROM channel_links WHERE user_id = ?", (user_id,)
        ).fetchall()
        active: set[str] = set()
        for r in rows:
            rec = ChannelLinkRecord.model_validate_json(r["link_json"])
            if rec.status == "ACTIVE":
                active.add(rec.channel_id)
        return active

    def revoke_channel_link(self, user_id: str, channel_id: int | str) -> bool:
        existing = self.get_channel_link(user_id, channel_id)
        if existing is None:
            return False
        revoked = existing.model_copy(update={"status": "REVOKED"})
        self.save_channel_link(revoked)
        return True

    def save_encrypted_session(
        self, user_id: str, bundle_dict: dict[str, Any]
    ) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO encrypted_sessions VALUES (?, ?)",
                (user_id, json.dumps(bundle_dict, sort_keys=True)),
            )

    def get_encrypted_session(self, user_id: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT session_json FROM encrypted_sessions WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        if row is None:
            return None
        loaded: dict[str, Any] = json.loads(row["session_json"])
        return loaded

    def delete_encrypted_session_and_user_pii(self, user_id: str) -> bool:
        with self._conn:
            cur = self._conn.execute(
                "DELETE FROM encrypted_sessions WHERE user_id = ?", (user_id,)
            )
        return cur.rowcount > 0
