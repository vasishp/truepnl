"""Canonical Telegram channel/event normalization and deterministic SHA-256 event bodies."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
from typing import Any

from truepnl_contracts import (
    ArchivedEventProofItem,
    ChannelId,
    EventId,
    IngestionTier,
    MediaType,
    MessageEventType,
    RawTelegramEvent,
    StrictContractModel,
    VerificationTier,
    build_event_id as _contracts_build_event_id,
    compute_six_hour_slot,
    normalize_channel_id,
    normalize_text_nfc,
)

IST_TZ = timezone(timedelta(hours=5, minutes=30))


def epoch_ms_to_ist_iso(epoch_ms: int) -> str:
    """Convert epoch milliseconds to deterministic ISO-8601 IST string."""
    dt = datetime.fromtimestamp(epoch_ms / 1000.0, tz=IST_TZ)
    return dt.isoformat(timespec="seconds")


def epoch_sec_to_ist_iso(epoch_sec: int) -> str:
    """Convert epoch seconds to deterministic ISO-8601 IST string."""
    dt = datetime.fromtimestamp(float(epoch_sec), tz=IST_TZ)
    return dt.isoformat(timespec="seconds")


def canonical_json_bytes(payload: dict[str, Any]) -> bytes:
    """Serialize dictionary to canonical UTF-8 JSON bytes with sorted keys."""
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def compute_event_sha256(body: dict[str, Any]) -> str:
    """Compute hex SHA-256 over canonical event JSON bytes."""
    return hashlib.sha256(canonical_json_bytes(body)).hexdigest()


def build_event_id(
    telegram_msg_id: int,
    event_type: str,
    *,
    telegram_edit_date: int | None = None,
    pts: int | None = None,
    observed_utc_sec: int | None = None,
    observed_sec: int | None = None,
    raw_text: str | None = None,
) -> str:
    """Build deterministic idempotency key matching truepnl_contracts.EventId."""
    effective_obs = observed_utc_sec if observed_utc_sec is not None else observed_sec
    return _contracts_build_event_id(
        telegram_msg_id,
        event_type,
        telegram_edit_date=telegram_edit_date,
        pts=pts,
        observed_utc_sec=effective_obs,
        raw_text=raw_text,
    )


class ArchivedMessageEvent(StrictContractModel):
    """Immutable hash-chained message event record stored in ArchiveStore."""

    channel_id: ChannelId
    event_id: EventId
    seq_no: int
    telegram_msg_id: int
    event_type: MessageEventType
    verification_tier: VerificationTier = "LIVE_STREAM_VERIFIED"
    ingestion_tier: IngestionTier = "TIER_A_PUBLIC_POOL"
    pts: int | None = None
    telegram_date: int | None = None
    telegram_edit_date: int | None = None
    server_ingested_at_ist: str
    server_ingested_at_ms: int
    raw_text: str | None = None
    reply_to_msg_id: int | None = None
    grouped_id: str | None = None
    noforwards: bool = False
    is_forwarded: bool = False
    forward_date: int | None = None
    forward_from_channel_id: ChannelId | None = None
    forward_from_msg_id: int | None = None
    media_type: MediaType = "NONE"
    sticker_emoji: str | None = None
    media_sha256: str | None = None
    prev_event_hash: str
    event_sha256: str

    def canonical_body(self) -> dict[str, Any]:
        """Canonical 22-field body hashed into event_sha256."""
        return {
            "channel_id": self.channel_id,
            "event_id": self.event_id,
            "event_type": self.event_type,
            "forward_date": self.forward_date,
            "forward_from_channel_id": self.forward_from_channel_id,
            "forward_from_msg_id": self.forward_from_msg_id,
            "grouped_id": self.grouped_id,
            "is_forwarded": self.is_forwarded,
            "media_sha256": self.media_sha256,
            "media_type": self.media_type,
            "noforwards": self.noforwards,
            "prev_event_hash": self.prev_event_hash,
            "pts": self.pts,
            "raw_text": normalize_text_nfc(self.raw_text),
            "reply_to_msg_id": self.reply_to_msg_id,
            "seq_no": self.seq_no,
            "server_ingested_at_ms": self.server_ingested_at_ms,
            "sticker_emoji": normalize_text_nfc(self.sticker_emoji),
            "telegram_date": self.telegram_date,
            "telegram_edit_date": self.telegram_edit_date,
            "telegram_msg_id": self.telegram_msg_id,
            "verification_tier": self.verification_tier,
        }

    def to_raw_telegram_event(self) -> RawTelegramEvent:
        """Project back to boundary RawTelegramEvent for parser/FSM consumption."""
        return RawTelegramEvent(
            channel_id=self.channel_id,
            event_id=self.event_id,
            telegram_msg_id=self.telegram_msg_id,
            event_type=self.event_type,
            server_ingested_at_ist=self.server_ingested_at_ist,
            server_ingested_at_ms=self.server_ingested_at_ms,
            telegram_date=self.telegram_date,
            telegram_edit_date=self.telegram_edit_date,
            pts=self.pts,
            verification_tier=self.verification_tier,
            ingestion_tier=self.ingestion_tier,
            noforwards=self.noforwards,
            is_forwarded=self.is_forwarded,
            forward_date=self.forward_date,
            forward_from_channel_id=self.forward_from_channel_id,
            forward_from_msg_id=self.forward_from_msg_id,
            reply_to_msg_id=self.reply_to_msg_id,
            grouped_id=self.grouped_id,
            media_type=self.media_type,
            sticker_emoji=self.sticker_emoji,
            media_sha256=self.media_sha256,
            raw_text=self.raw_text,
        )

    def to_proof_item(self, *, mask_noforwards: bool = True) -> ArchivedEventProofItem:
        """Convert to proof drawer item, masking verbatim text when noforwards is active."""
        should_mask = bool(mask_noforwards and self.noforwards)
        visible_text = (
            "[Protected channel content masked; verified via SHA-256 digest]"
            if should_mask and self.raw_text is not None
            else self.raw_text
        )
        return ArchivedEventProofItem(
            event_id=self.event_id,
            seq_no=self.seq_no,
            event_type=self.event_type,
            observed_at_ist=self.server_ingested_at_ist,
            raw_text_or_masked=visible_text,
            is_text_masked_for_noforwards=should_mask,
            prev_event_hash=self.prev_event_hash,
            event_sha256=self.event_sha256,
        )


def classify_mtproto_media(media_obj: Any) -> tuple[MediaType, str | None]:
    """Classify Telethon/MTProto media header without downloading binary files."""
    if media_obj is None:
        return "NONE", None
    cls_name = type(media_obj).__name__
    if isinstance(media_obj, dict):
        cls_name = str(media_obj.get("_", ""))
    low = cls_name.lower()
    if "photo" in low:
        return "PHOTO", None
    if "poll" in low:
        return "POLL", None
    if "webpage" in low or "web_page" in low:
        return "WEB_PAGE", None

    doc = (
        media_obj.get("document")
        if isinstance(media_obj, dict)
        else getattr(media_obj, "document", None)
    )
    if doc is not None:
        attrs = (
            doc.get("attributes", [])
            if isinstance(doc, dict)
            else getattr(doc, "attributes", []) or []
        )
        for attr in attrs:
            a_name = (
                str(attr.get("_", ""))
                if isinstance(attr, dict)
                else type(attr).__name__
            ).lower()
            if "sticker" in a_name:
                alt = (
                    attr.get("alt")
                    if isinstance(attr, dict)
                    else getattr(attr, "alt", None)
                )
                return "STICKER", normalize_text_nfc(str(alt)) if alt else None
            if "audio" in a_name:
                is_voice = bool(
                    attr.get("voice")
                    if isinstance(attr, dict)
                    else getattr(attr, "voice", False)
                )
                return ("VOICE" if is_voice else "AUDIO"), None
            if "video" in a_name:
                is_round = bool(
                    attr.get("round_message")
                    if isinstance(attr, dict)
                    else getattr(attr, "round_message", False)
                )
                return ("VIDEO_NOTE" if is_round else "VIDEO"), None
        return "DOCUMENT", None
    return "NONE", None
