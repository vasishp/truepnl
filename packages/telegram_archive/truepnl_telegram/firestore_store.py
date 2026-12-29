"""Cloud Firestore Native (asia-south1) append-only ArchiveStore adapter."""

from __future__ import annotations

from collections.abc import Sequence
import json
import os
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
    ArchiveStore,
    ChannelHeadState,
    ChannelLinkRecord,
)
from .merkle_worm import (
    ChannelDailyTip,
    DailyMerkleAnchor,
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
from .sqlite_store import SqliteAppendOnlyStore


class FirestoreNativeAppendOnlyStore:
    """Firestore Native append-only store supporting Cloud Run asia-south1 or in-memory mirror."""

    def __init__(self, firestore_client: Any | None = None) -> None:
        self._fs = firestore_client
        # In-memory collection mirror used when firestore_client is omitted in offline tests
        self._channels: dict[str, ChannelHeadState] = {}
        self._events: dict[str, dict[str, ArchivedMessageEvent]] = {}
        self._ordered_events: dict[str, list[ArchivedMessageEvent]] = {}
        self._anchors: dict[str, DailyMerkleAnchor] = {}
        self._rollups: dict[tuple[str, str], bytes] = {}
        self._trades: dict[str, dict[str, TradeLedgerRecord]] = {}
        self._disputes: dict[tuple[str, str], list[str]] = {}
        self._links: dict[tuple[str, str], ChannelLinkRecord] = {}
        self._sessions: dict[str, dict[str, Any]] = {}

    def upsert_channel_metadata(
        self,
        channel_id: int | str,
        *,
        title: str,
        handle: str | None = None,
        noforwards_default: bool = False,
    ) -> ChannelHeadState:
        norm_cid = normalize_channel_id(channel_id)
        cur = self.get_channel_head(norm_cid)
        head = (
            ChannelHeadState(
                channel_id=norm_cid,
                title=title,
                handle=handle,
                noforwards_default=noforwards_default,
            )
            if cur is None
            else cur.model_copy(
                update={
                    "title": title,
                    "handle": handle,
                    "noforwards_default": noforwards_default,
                }
            )
        )
        if self._fs is not None:
            self._fs.collection("channels").document(norm_cid).set(
                head.model_dump(), merge=True
            )
        self._channels[norm_cid] = head
        return head

    def get_channel_head(self, channel_id: int | str) -> ChannelHeadState | None:
        norm_cid = normalize_channel_id(channel_id)
        if self._fs is not None:
            snap = self._fs.collection("channels").document(norm_cid).get()
            if not snap.exists:
                return None
            return ChannelHeadState.model_validate(snap.to_dict())
        return self._channels.get(norm_cid)

    def list_channels(self) -> list[ChannelHeadState]:
        if self._fs is not None:
            snaps = self._fs.collection("channels").stream()
            items = [ChannelHeadState.model_validate(s.to_dict()) for s in snaps]
            return sorted(items, key=lambda c: c.channel_id)
        return [self._channels[k] for k in sorted(self._channels)]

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

        if self._fs is not None:
            evt_ref = (
                self._fs.collection("channels")
                .document(norm_cid)
                .collection("message_events")
                .document(event_id)
            )
            existing_snap = evt_ref.get()
            if existing_snap.exists:
                return ArchivedMessageEvent.model_validate(existing_snap.to_dict()), False
        else:
            by_id = self._events.setdefault(norm_cid, {})
            if event_id in by_id:
                return by_id[event_id], False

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
        updated_head = head.model_copy(
            update={
                "latest_seq_no": next_seq,
                "latest_event_hash": digest,
                "local_pts": pts if pts is not None else head.local_pts,
                "last_ingested_at_ist": ingested_ist,
                "has_stream_gap_warning": head.has_stream_gap_warning
                or (event_type == "AUDIT_GAP_DETECTED"),
            }
        )
        if self._fs is not None:
            ch_ref = self._fs.collection("channels").document(norm_cid)
            ch_ref.collection("message_events").document(event_id).create(evt.model_dump())
            ch_ref.set(updated_head.model_dump(), merge=True)
        else:
            self._events.setdefault(norm_cid, {})[event_id] = evt
            self._ordered_events.setdefault(norm_cid, []).append(evt)
            self._channels[norm_cid] = updated_head
        return evt, True

    def get_channel_events(
        self, channel_id: int | str, *, verify: bool = True
    ) -> list[ArchivedMessageEvent]:
        norm_cid = normalize_channel_id(channel_id)
        if self._fs is not None:
            snaps = (
                self._fs.collection("channels")
                .document(norm_cid)
                .collection("message_events")
                .order_by("seq_no")
                .stream()
            )
            events = [ArchivedMessageEvent.model_validate(s.to_dict()) for s in snaps]
        else:
            events = sorted(
                self._ordered_events.get(norm_cid, []), key=lambda e: e.seq_no
            )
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
        lookup = {e.event_id: e for e in self.get_channel_events(channel_id, verify=True)}
        return [lookup[eid] for eid in event_ids if eid in lookup]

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
        self._anchors[date_ist] = anchor
        return anchor.root_hash

    def get_merkle_proof_for_channel(
        self, channel_id: int | str, date_ist: str | None = None
    ) -> tuple[str, list[MerkleSiblingItem]]:
        key = date_ist or sorted(self._anchors)[-1]
        anchor = self._anchors[key]
        return anchor.root_hash, anchor.generate_proof(channel_id)

    def verify_against_merkle_anchor(
        self, channel_id: int | str, date_ist: str
    ) -> list[MerkleSiblingItem]:
        head = self.verify_channel_integrity(channel_id)
        anchor = self._anchors[date_ist]
        siblings = anchor.generate_proof(head.channel_id)
        tip = ChannelDailyTip(
            channel_id=head.channel_id,
            date_ist=date_ist,
            latest_seq_no=head.latest_seq_no,
            latest_event_hash=head.latest_event_hash,
        )
        verify_merkle_proof(tip, siblings, anchor.root_hash, raise_on_error=True)
        return siblings

    def save_rollup(
        self, channel_id: int | str, window_id: str, payload: dict[str, Any]
    ) -> int:
        norm_cid = normalize_channel_id(channel_id)
        compact = serialize_rollup_compact(payload)
        self._rollups[(norm_cid, window_id)] = compact
        return len(compact)

    def get_rollup(
        self, channel_id: int | str, window_id: str
    ) -> dict[str, Any] | None:
        norm_cid = normalize_channel_id(channel_id)
        raw = self._rollups.get((norm_cid, window_id))
        if raw is None:
            return None
        loaded: dict[str, Any] = json.loads(raw.decode("utf-8"))
        return loaded

    def save_trades(
        self, channel_id: int | str, trades: Sequence[TradeLedgerRecord]
    ) -> None:
        norm_cid = normalize_channel_id(channel_id)
        bucket = self._trades.setdefault(norm_cid, {})
        for tr in trades:
            bucket[tr.trade_id] = tr

    def _overlay(self, tr: TradeLedgerRecord) -> TradeLedgerRecord:
        notes = self._disputes.get((tr.channel_id, tr.trade_id), [])
        if not notes:
            return tr
        return tr.model_copy(
            update={"is_disputed_parse": True, "dispute_notes": list(tr.dispute_notes) + notes}
        )

    def get_trades(self, channel_id: int | str) -> list[TradeLedgerRecord]:
        norm_cid = normalize_channel_id(channel_id)
        return [self._overlay(t) for t in self._trades.get(norm_cid, {}).values()]

    def get_trade(
        self, channel_id: int | str, trade_id: str
    ) -> TradeLedgerRecord | None:
        norm_cid = normalize_channel_id(channel_id)
        tr = self._trades.get(norm_cid, {}).get(trade_id)
        return self._overlay(tr) if tr is not None else None

    def append_dispute_note(
        self,
        *,
        channel_id: int | str,
        trade_id: str,
        note: str,
        created_at_ist: str = DEFAULT_LOCAL_REF_CLOCK_IST,
    ) -> DisputeNoteResponse:
        norm_cid = normalize_channel_id(channel_id)
        tr = self.get_trade(norm_cid, trade_id)
        if tr is None:
            raise KeyError(f"Unknown trade {trade_id} on {norm_cid}")
        clean = (normalize_text_nfc(note) or "").strip()
        if not (10 <= len(clean) <= 500):
            raise ValueError("Dispute note must be between 10 and 500 characters")
        self._disputes.setdefault((norm_cid, trade_id), []).append(clean)
        lag60 = tr.realistic_by_lag_sec.get(60)
        preserved = lag60.net_pnl_inr if lag60 is not None else 0.0
        return DisputeNoteResponse(
            trade_id=tr.trade_id, preserved_realistic_net_pnl_inr=preserved
        )

    def save_channel_link(self, link: ChannelLinkRecord) -> None:
        self._links[(link.user_id, link.channel_id)] = link

    def get_channel_link(
        self, user_id: str, channel_id: int | str
    ) -> ChannelLinkRecord | None:
        return self._links.get((user_id, normalize_channel_id(channel_id)))

    def list_active_user_linked_channels(
        self, user_id: str = "default_local_user"
    ) -> set[str]:
        return {
            rec.channel_id
            for (uid, _), rec in self._links.items()
            if uid == user_id and rec.status == "ACTIVE"
        }

    def revoke_channel_link(self, user_id: str, channel_id: int | str) -> bool:
        key = (user_id, normalize_channel_id(channel_id))
        if key not in self._links:
            return False
        self._links[key] = self._links[key].model_copy(update={"status": "REVOKED"})
        return True

    def save_encrypted_session(self, user_id: str, bundle_dict: dict[str, Any]) -> None:
        self._sessions[user_id] = dict(bundle_dict)

    def get_encrypted_session(self, user_id: str) -> dict[str, Any] | None:
        val = self._sessions.get(user_id)
        return dict(val) if val is not None else None

    def delete_encrypted_session_and_user_pii(self, user_id: str) -> bool:
        return self._sessions.pop(user_id, None) is not None


def create_archive_store(
    *,
    env: str | None = None,
    sqlite_path: str | Path | None = None,
    firestore_client: Any | None = None,
) -> ArchiveStore:
    """Create SqliteAppendOnlyStore (local) or FirestoreNativeAppendOnlyStore (cloud)."""
    resolved_env = (env or os.environ.get("TRUEPNL_ENV", "local")).strip().lower()
    if resolved_env == "cloud":
        return FirestoreNativeAppendOnlyStore(firestore_client=firestore_client)
    return SqliteAppendOnlyStore(sqlite_path=sqlite_path)
