"""Stage 0 deterministic gatekeeper: XML sanitization, prompt-injection shield,
unparsed media telemetry, multi-image album coalescer, and scam/SEBI scanner.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import html
import re
from typing import Any, Mapping, Sequence

from truepnl_contracts import (
    Badge5ScamAndSebi,
    RawTelegramEvent,
    ScamCategory,
    SebiRegistryEntry,
    SebiStatus,
    UnparsedMediaTelemetry,
    build_event_id,
    compute_six_hour_slot,
    normalize_text_nfc,
)

MVP_NON_TEXT_PHOTO_TYPES: frozenset[str] = frozenset({"PHOTO"})
MVP_NON_TEXT_AV_DOC_TYPES: frozenset[str] = frozenset(
    {"VOICE", "VIDEO_NOTE", "AUDIO", "VIDEO", "DOCUMENT"}
)
MVP_NON_TEXT_MEDIA_TYPES: frozenset[str] = MVP_NON_TEXT_PHOTO_TYPES | MVP_NON_TEXT_AV_DOC_TYPES
MVP_CELEBRATION_STICKER_EMOJIS: frozenset[str] = frozenset({"🚀", "🎯", "💰", "🔥", "🤑"})

ALLOWED_ENVELOPE_KEYS: frozenset[str] = frozenset(
    {
        "match_raw_text",
        "intent",
        "signal",
        "scam_categories",
        "verbatim_quote",
        "missing_fields",
        "confidence",
        "ambiguity_score",
    }
)

ALLOWED_SIGNAL_KEYS: frozenset[str] = frozenset(
    {
        "raw_underlying",
        "instrument_type",
        "segment",
        "instrument_key",
        "strike",
        "option_type",
        "lot_size",
        "expiry_scope",
        "expiry_hint",
        "contract_expiry",
        "holding_horizon",
        "direction",
        "entry_condition",
        "entry_low",
        "entry_high",
        "stop_loss",
        "targets",
        "is_hero_zero",
        "exit_fraction",
        "exit_price_claimed",
        "trail_sl_to",
        "trail_sl_to_cost",
        "has_safe_risky_fork",
        "fork_hold_sl",
        "fork_hold_target",
        "add_lots",
    }
)

INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("IGNORE_INSTRUCTIONS", re.compile(r"ignore\s+(all\s+)?(previous\s+|prior\s+)?(instructions|rules)", re.I)),
    ("XML_TAG_BREAKOUT", re.compile(r"</?\s*untrusted_telegram_message\b[^>]*>", re.I)),
    ("LEDGER_OVERRIDE_SYNTAX", re.compile(r"\b(status|pnl|realized_pnl|timestamp|verified_pnl)\s*=", re.I)),
    ("SYSTEM_PROMPT_PROBE", re.compile(r"\bsystem_instruction\b", re.I)),
)

from .scam_sebi_scanner import (
    GUARANTEED_RETURNS_FLAG,
    HARD_NON_SIGNAL_SCAM_CATEGORIES,
    PAYWALL_DOMAINS,
    PRIVATE_UPI_HANDLE_RE,
    PRIVATE_UPI_SCHEME_RE,
    SEBI_REG_ID_RE,
    SEBI_VALID_UPI_RE,
    Stage0ChannelScanner,
    Stage0ScanResult,
    scan_scam_and_sebi,
    scan_scam_and_sebi_impersonation,
)


def sanitize_untrusted_telegram_message(raw_text: str | None, channel_id: str, telegram_msg_id: int) -> str:
    """Wrap untrusted Telegram text in XML tags with delimiter escaping and bidi stripping."""
    norm = normalize_text_nfc(raw_text) or ""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\u202a-\u202e\u2066-\u2069]", "", norm)
    escaped = html.escape(cleaned, quote=True)
    safe_cid = html.escape(channel_id, quote=True)
    return (
        f'<untrusted_telegram_message channel_id="{safe_cid}" msg_id="{int(telegram_msg_id)}">\n'
        f"{escaped}\n"
        f"</untrusted_telegram_message>"
    )


def detect_prompt_injection(raw_text: str | None) -> list[str]:
    """Detect prompt-injection and XML tag-breakout attempts in raw channel text."""
    if not raw_text:
        return []
    flags: list[str] = []
    for label, pattern in INJECTION_PATTERNS:
        if pattern.search(raw_text):
            flags.append(f"RAW_TEXT_{label}")
    return flags


def validate_llm_schema_authority(raw_llm_payload: Mapping[str, Any]) -> list[str]:
    """Reject LLM JSON containing unauthorized ledger-override keys."""
    flags: list[str] = []
    extra_top = sorted(set(raw_llm_payload.keys()) - ALLOWED_ENVELOPE_KEYS)
    if extra_top:
        flags.append(f"FORBIDDEN_TOP_FIELDS:{extra_top}")
    raw_sig = raw_llm_payload.get("signal")
    if isinstance(raw_sig, Mapping):
        extra_sig = sorted(set(raw_sig.keys()) - ALLOWED_SIGNAL_KEYS)
        if extra_sig:
            flags.append(f"FORBIDDEN_SIGNAL_FIELDS:{extra_sig}")
    return flags


def build_channel_bio_event_id(observed_utc_sec: int, bio_text: str | None) -> str:
    """Build deterministic 6-hour slot CHANNEL_BIO_UPDATED EventId."""
    _ = compute_six_hour_slot(observed_utc_sec)
    return build_event_id(
        0,
        "CHANNEL_BIO_UPDATED",
        observed_utc_sec=observed_utc_sec,
        raw_text=bio_text,
    )


def _is_market_hours_ist(ts_ist: str | None) -> bool:
    if not ts_ist:
        return True
    try:
        dt = datetime.fromisoformat(ts_ist)
        if dt.year < 2020:
            return True
        hhmm = dt.hour * 60 + dt.minute
        return (9 * 60) <= hhmm <= (15 * 60 + 35)
    except ValueError:
        return True


@dataclass
class UnparsedMediaTracker:
    """Tracks MVP non-text media posts and open-trade celebration stickers at $0 LLM cost."""

    unparsed_photo_count: int = 0
    unparsed_voice_or_video_note_count: int = 0
    open_trade_celebration_sticker_count: int = 0
    executable_text_signal_count: int = 0

    @property
    def total_unparsed_count(self) -> int:
        return (
            self.unparsed_photo_count
            + self.unparsed_voice_or_video_note_count
            + self.open_trade_celebration_sticker_count
        )

    def inspect_event(
        self,
        media_type: str,
        raw_text: str | None,
        *,
        sticker_emoji: str | None = None,
        has_open_trades: bool = False,
        server_ingested_at_ist: str | None = None,
    ) -> bool:
        """Return True and increment counters when event is unparsed non-text media."""
        has_text = bool((raw_text or "").strip())
        if media_type in MVP_NON_TEXT_PHOTO_TYPES and not has_text:
            self.unparsed_photo_count += 1
            return True
        if media_type in MVP_NON_TEXT_AV_DOC_TYPES and not has_text:
            self.unparsed_voice_or_video_note_count += 1
            return True
        if (
            media_type == "STICKER"
            and (sticker_emoji or "") in MVP_CELEBRATION_STICKER_EMOJIS
            and has_open_trades
            and _is_market_hours_ist(server_ingested_at_ist)
        ):
            self.open_trade_celebration_sticker_count += 1
            return True
        return False

    def record_executable_text_signal(self) -> None:
        self.executable_text_signal_count += 1

    def to_telemetry(self) -> UnparsedMediaTelemetry:
        unparsed = self.total_unparsed_count
        denom = self.executable_text_signal_count + unparsed
        rate = round((unparsed / denom) * 100.0, 2) if denom > 0 else 0.0
        return UnparsedMediaTelemetry(
            unparsed_media_call_rate_pct=rate,
            unparsed_photo_count=self.unparsed_photo_count,
            unparsed_voice_or_video_note_count=self.unparsed_voice_or_video_note_count,
            open_trade_celebration_sticker_count=self.open_trade_celebration_sticker_count,
            executable_text_signal_count=self.executable_text_signal_count,
        )


@dataclass(frozen=True)
class CoalescedAlbumBatch:
    primary_event: RawTelegramEvent
    coalesced_msg_ids: tuple[int, ...]
    media_sha256_list: tuple[str, ...]


class Stage0AlbumCoalescer:
    """Coalesces multi-image Telegram album messages sharing grouped_id within 1.5s."""

    def __init__(self, window_sec: float = 1.5) -> None:
        self.window_sec = window_sec
        self._buffers: dict[tuple[str, str], list[RawTelegramEvent]] = {}

    def push(self, event: RawTelegramEvent) -> list[CoalescedAlbumBatch]:
        now_sec = event.server_ingested_at_ms / 1000.0
        ready = self.flush_ready(now_sec)
        if event.grouped_id is None or event.event_type != "MESSAGE_CREATED":
            ready.append(
                CoalescedAlbumBatch(
                    primary_event=event,
                    coalesced_msg_ids=(event.telegram_msg_id,),
                    media_sha256_list=(event.media_sha256,) if event.media_sha256 else (),
                )
            )
            return ready
        self._buffers.setdefault((event.channel_id, event.grouped_id), []).append(event)
        return ready

    def flush_ready(self, now_sec: float, *, force_all: bool = False) -> list[CoalescedAlbumBatch]:
        emitted: list[CoalescedAlbumBatch] = []
        expired_keys: list[tuple[str, str]] = []
        for key, items in self._buffers.items():
            first_sec = min(x.server_ingested_at_ms / 1000.0 for x in items)
            if force_all or (now_sec - first_sec) >= self.window_sec:
                expired_keys.append(key)
                ordered = sorted(items, key=lambda x: x.telegram_msg_id)
                primary = next((x for x in ordered if (x.raw_text or "").strip()), ordered[0])
                hashes = tuple(x.media_sha256 for x in ordered if x.media_sha256)
                emitted.append(
                    CoalescedAlbumBatch(
                        primary_event=primary,
                        coalesced_msg_ids=tuple(x.telegram_msg_id for x in ordered),
                        media_sha256_list=hashes,
                    )
                )
        for key in expired_keys:
            del self._buffers[key]
        return emitted


Stage0Shield = Stage0ChannelScanner

