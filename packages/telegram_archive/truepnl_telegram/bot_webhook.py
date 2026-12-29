"""@TruePnLBot webhook authenticator and Bot API 7.0+ MessageOrigin normalizer."""

from __future__ import annotations

import hmac
import os
from typing import Any, Literal

from truepnl_contracts import (
    BotForwardCheckRequest,
    ChannelId,
    MediaType,
    RawTelegramEvent,
    StrictContractModel,
     build_event_id as _contracts_build_event_id,
)
from .normalizer import (
    epoch_sec_to_ist_iso,
    normalize_channel_id,
    normalize_text_nfc,
)


class WebhookAuthError(PermissionError):
    """Raised when X-Telegram-Bot-Api-Secret-Token is missing or invalid."""


BotOriginKind = Literal[
    "channel",
    "chat",
    "user",
    "hidden_user",
    "direct_unforwarded",
]


class ParsedBotForward(StrictContractModel):
    """Normalized Bot API 7.0+ message origin and text payload for 5s forensic check."""

    update_id: int
    bot_msg_id: int
    raw_text: str
    forward_date_unix: int
    forward_date_ist: str
    source_channel_id: ChannelId | None = None
    source_channel_title: str | None = None
    source_channel_username: str | None = None
    source_msg_id: int | None = None
    origin_type: BotOriginKind
    verification_tier: Literal[
        "BOT_FORWARD_SPOT_CHECK",
        "BOT_FORWARD_UNATTESTED_ORIGIN",
    ]
    ingestion_tier: Literal["TIER_B_BOT_FORWARD"] = "TIER_B_BOT_FORWARD"
    media_type: MediaType = "NONE"

    def to_forward_check_request(
        self, *, eval_clock_ist: str | None = None
    ) -> BotForwardCheckRequest:
        return BotForwardCheckRequest(
            raw_text=self.raw_text,
            forward_date_ist=self.forward_date_ist,
            source_channel_title=self.source_channel_title,
            eval_clock_ist=eval_clock_ist,
        )

    def to_spot_check_event(self, *, ingested_at_ms: int) -> RawTelegramEvent | None:
        """Build RawTelegramEvent when forward came from an attested channel origin."""
        if self.source_channel_id is None or self.source_msg_id is None:
            return None
        eid = _contracts_build_event_id(self.source_msg_id, "MESSAGE_CREATED")
        return RawTelegramEvent(
            channel_id=self.source_channel_id,
            event_id=eid,
            telegram_msg_id=self.source_msg_id,
            event_type="MESSAGE_CREATED",
            server_ingested_at_ist=epoch_sec_to_ist_iso(ingested_at_ms // 1000),
            server_ingested_at_ms=ingested_at_ms,
            telegram_date=self.forward_date_unix,
            verification_tier=self.verification_tier,
            ingestion_tier="TIER_B_BOT_FORWARD",
            is_forwarded=True,
            forward_date=self.forward_date_unix,
            forward_from_channel_id=self.source_channel_id,
            forward_from_msg_id=self.source_msg_id,
            media_type=self.media_type,
            raw_text=self.raw_text,
        )


def _detect_bot_api_media_type(msg: dict[str, Any]) -> MediaType:
    if "photo" in msg:
        return "PHOTO"
    if "voice" in msg:
        return "VOICE"
    if "video_note" in msg:
        return "VIDEO_NOTE"
    if "audio" in msg:
        return "AUDIO"
    if "video" in msg:
        return "VIDEO"
    if "sticker" in msg:
        return "STICKER"
    if "document" in msg:
        return "DOCUMENT"
    if "poll" in msg:
        return "POLL"
    return "NONE"


class BotOriginParser:
    """Verifies X-Telegram-Bot-Api-Secret-Token and parses Bot API 7.0+ forward_origin."""

    def __init__(self, expected_secret: str | None = None) -> None:
        self._expected_secret = (
            expected_secret
            if expected_secret is not None
            else os.environ.get("TELEGRAM_BOT_WEBHOOK_SECRET", "truepnl-local-bot-secret")
        )

    def verify_secret_token(self, provided_header: str | None) -> None:
        """Constant-time verification of X-Telegram-Bot-Api-Secret-Token."""
        if not self._expected_secret:
            raise WebhookAuthError("Bot webhook secret is not configured")
        if not provided_header:
            raise WebhookAuthError("Missing X-Telegram-Bot-Api-Secret-Token header")
        ok = hmac.compare_digest(
            provided_header.encode("utf-8"),
            self._expected_secret.encode("utf-8"),
        )
        if not ok:
            raise WebhookAuthError("Invalid X-Telegram-Bot-Api-Secret-Token header")

    def parse_webhook_update(
        self,
        update_payload: dict[str, Any],
        *,
        secret_token_header: str | None,
    ) -> ParsedBotForward:
        self.verify_secret_token(secret_token_header)

        update_id = int(update_payload.get("update_id", 0))
        msg = update_payload.get("message") or update_payload.get("edited_message")
        if not isinstance(msg, dict):
            raise ValueError("Telegram Update payload missing 'message' object")

        bot_msg_id = int(msg.get("message_id", 1))
        msg_date = int(msg.get("date", 0))
        raw_str = msg.get("text") or msg.get("caption") or ""
        norm_text = (normalize_text_nfc(str(raw_str)) or "").strip()
        if not norm_text:
            norm_text = "[Media-only message forwarded without text caption]"

        media_type = _detect_bot_api_media_type(msg)
        origin = msg.get("forward_origin")

        if isinstance(origin, dict):
            o_type = str(origin.get("type", ""))
            fwd_date = int(origin.get("date", msg_date))
            if o_type == "channel":
                chat = origin.get("chat") or {}
                raw_cid = chat.get("id")
                norm_cid = normalize_channel_id(raw_cid) if raw_cid is not None else None
                title = str(chat.get("title") or "").strip() or None
                uname = chat.get("username")
                clean_uname = f"@{str(uname).lstrip('@')}" if uname else None
                orig_mid = origin.get("message_id")
                return ParsedBotForward(
                    update_id=update_id,
                    bot_msg_id=bot_msg_id,
                    raw_text=norm_text,
                    forward_date_unix=fwd_date,
                    forward_date_ist=epoch_sec_to_ist_iso(fwd_date),
                    source_channel_id=norm_cid,
                    source_channel_title=title,
                    source_channel_username=clean_uname,
                    source_msg_id=int(orig_mid) if orig_mid is not None else None,
                    origin_type="channel",
                    verification_tier="BOT_FORWARD_SPOT_CHECK",
                    media_type=media_type,
                )

            if o_type == "chat":
                sc = origin.get("sender_chat") or {}
                title = str(sc.get("title") or "").strip() or None
                return ParsedBotForward(
                    update_id=update_id,
                    bot_msg_id=bot_msg_id,
                    raw_text=norm_text,
                    forward_date_unix=fwd_date,
                    forward_date_ist=epoch_sec_to_ist_iso(fwd_date),
                    source_channel_title=title,
                    origin_type="chat",
                    verification_tier="BOT_FORWARD_UNATTESTED_ORIGIN",
                    media_type=media_type,
                )

            if o_type == "hidden_user":
                sender_name = str(origin.get("sender_user_name") or "").strip() or None
                return ParsedBotForward(
                    update_id=update_id,
                    bot_msg_id=bot_msg_id,
                    raw_text=norm_text,
                    forward_date_unix=fwd_date,
                    forward_date_ist=epoch_sec_to_ist_iso(fwd_date),
                    source_channel_title=sender_name,
                    origin_type="hidden_user",
                    verification_tier="BOT_FORWARD_UNATTESTED_ORIGIN",
                    media_type=media_type,
                )

            if o_type == "user":
                su = origin.get("sender_user") or {}
                fname = str(su.get("first_name") or "").strip() or None
                return ParsedBotForward(
                    update_id=update_id,
                    bot_msg_id=bot_msg_id,
                    raw_text=norm_text,
                    forward_date_unix=fwd_date,
                    forward_date_ist=epoch_sec_to_ist_iso(fwd_date),
                    source_channel_title=fname,
                    origin_type="user",
                    verification_tier="BOT_FORWARD_UNATTESTED_ORIGIN",
                    media_type=media_type,
                )

        # Unforwarded direct message sent to @TruePnLBot
        return ParsedBotForward(
            update_id=update_id,
            bot_msg_id=bot_msg_id,
            raw_text=norm_text,
            forward_date_unix=msg_date,
            forward_date_ist=epoch_sec_to_ist_iso(msg_date),
            origin_type="direct_unforwarded",
            verification_tier="BOT_FORWARD_UNATTESTED_ORIGIN",
            media_type=media_type,
        )
