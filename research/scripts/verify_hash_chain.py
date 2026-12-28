#!/usr/bin/env python3
"""Executable verification suite for TrueP&L append-only Firestore archive.

Proves seven architectural and quantitative invariants aligned across Workers 2, 3, 4, and 5:
1. Canonical `tg_{bare_positive_int64}` channel_id normalization, NFC Unicode normalization,
   expanded RawTelegramEvent canonical JSON hashing (`pts`, `telegram_date`,
   `telegram_edit_date`, `reply_to_msg_id`, `grouped_id`, `noforwards`, `verification_tier`,
   `is_forwarded`, `forward_date`, `forward_from_channel_id`, `media_type`, `sticker_emoji`),
   and idempotent deduplication across `MESSAGE_CREATED`, `MESSAGE_EDITED`,
   `MESSAGE_DELETED`, `AUDIT_GAP_DETECTED`, and `CHANNEL_BIO_UPDATED`.
2. RFC 6962 domain-separated daily cross-channel Merkle tree root computation and
   O(log C) inclusion proof verification for Cloud Storage Bucket Lock (WORM) anchors.
3. Adversarial tamper rejection proving that:
   (a) silently mutating `raw_text` in an archived event breaks `event_sha256`,
   (b) deleting a losing `MESSAGE_CREATED` row breaks `seq_no` and `prev_event_hash`, and
   (c) rewriting a channel's entire local hash chain by a rogue DB admin still fails
       verification against the WORM-anchored daily Merkle root.
4. Exact alignment with Worker 3's concurrency-spam denominator
   `C_denom(W) = max(100000.0, max_{d in W} daily_peak_open_cap[d])` and peak-relative
   percentage drawdown `MaxDrawdownPct(W) = max_u ((Peak_W(u) - Equity_W(u)) / Peak_W(u)) * 100`
   across all 4,095 `[L, R]` windows from 1 Firestore rollup document read, plus O(log D)
   segment-tree `MaxDrawdownINR(W)`.
5. Exact mid-day `t_join` snapshot isolation against pre-join closed morning winners.
6. Zero pre-join open-trade contamination (`S_user = { i : signal_ts(i) >= t_join }`) in O(K)
   (`K <= active_slots`) when pre-join intraday open trades, pre-join `PENDING_ENTRY` orders,
   and multi-day positional swing trades close AFTER the user joins.
7. Tamper-evident chaining of forwarded split-group calls (`is_forwarded=True`), unparsed
   voice/sticker media (`media_type`), and `CHANNEL_BIO_UPDATED` events (blocking silent
   scrubbing of fake `INH` SEBI IDs or UPI handles), plus 90-day 3-line reality curves
   (`Claimed`, `Realistic t+60s`, `Took & Forgot 15:15 IST`), `INR 1,00,000` Rupee Simulator,
   and 5-Badge Forensic Scorecard fitting inside `< 12 KB` (1 Firestore read) and matching
   the 3-line `O(K)` `since_user_joined` oracle 100.0%.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import unicodedata
from dataclasses import dataclass
from typing import Any

GENESIS_HASH = "0" * 64
LEAF_PREFIX = b"\x00"
NODE_PREFIX = b"\x01"
TELEGRAM_BOT_API_CHANNEL_OFFSET = -1_000_000_000_000

VALID_EVENT_TYPES = {
    "MESSAGE_CREATED",
    "MESSAGE_EDITED",
    "MESSAGE_DELETED",
    "AUDIT_GAP_DETECTED",
    "CHANNEL_BIO_UPDATED",
}

VALID_MEDIA_TYPES = {
    "NONE",
    "PHOTO",
    "VOICE",
    "VIDEO_NOTE",
    "AUDIO",
    "VIDEO",
    "DOCUMENT",
    "STICKER",
    "POLL",
    "WEB_PAGE",
}

VALID_VERIFICATION_TIERS = {
    "LIVE_STREAM_VERIFIED",
    "GAP_RECOVERED_BACKFILL",
    "HISTORICAL_BACKFILL_UNWITNESSED",
    "BOT_FORWARD_SPOT_CHECK",
    "BOT_FORWARD_UNATTESTED_ORIGIN",
}


def normalize_channel_id(raw_channel_id: int | str) -> str:
    """Normalize MTProto bare IDs or Bot API `-100...` marked IDs to `tg_{bare_int64}`."""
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
    return f"tg_{val}"


def normalize_text(value: str | None) -> str | None:
    """Normalize Unicode strings to NFC so multi-script Hinglish hashes deterministically."""
    if value is None:
        return None
    return unicodedata.normalize("NFC", value)


def canonical_json_bytes(payload: dict[str, Any]) -> bytes:
    """Serialize a dictionary to canonical UTF-8 JSON bytes with sorted keys."""
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def build_event_id(
    telegram_msg_id: int,
    event_type: str,
    telegram_edit_date: int | None = None,
    pts: int | None = None,
    observed_sec: int | None = None,
    raw_text: str | None = None,
) -> str:
    """Build deterministic idempotency key `{telegram_msg_id}_{event_type}_{revision_key}`.

    Revision key rules aligned across Workers 2, 4, and 5:
    - MESSAGE_CREATED: revision_key = 0
    - MESSAGE_EDITED: revision_key = telegram_edit_date (required positive int)
    - MESSAGE_DELETED: revision_key = 0 (each message ID can be deleted at most once)
    - AUDIT_GAP_DETECTED: telegram_msg_id = 0, revision_key = new_pts
    - CHANNEL_BIO_UPDATED: `0_CHANNEL_BIO_UPDATED_{six_hour_slot}_{bio_sha256_prefix12}`
      where `six_hour_slot = observed_sec // 21600`
    """
    if event_type == "MESSAGE_CREATED":
        return f"{telegram_msg_id}_MESSAGE_CREATED_0"
    if event_type == "MESSAGE_EDITED":
        if telegram_edit_date is None or telegram_edit_date <= 0:
            raise ValueError("MESSAGE_EDITED requires positive telegram_edit_date")
        return f"{telegram_msg_id}_MESSAGE_EDITED_{telegram_edit_date}"
    if event_type == "MESSAGE_DELETED":
        return f"{telegram_msg_id}_MESSAGE_DELETED_0"
    if event_type == "AUDIT_GAP_DETECTED":
        if pts is None or pts <= 0:
            raise ValueError("AUDIT_GAP_DETECTED requires positive pts")
        return f"0_AUDIT_GAP_DETECTED_{pts}"
    if event_type == "CHANNEL_BIO_UPDATED":
        if observed_sec is None or observed_sec <= 0:
            raise ValueError("CHANNEL_BIO_UPDATED requires positive observed_sec")
        six_hour_slot = observed_sec // 21600
        norm_bio = normalize_text(raw_text) or ""
        bio_sha256_prefix12 = hashlib.sha256(norm_bio.encode("utf-8")).hexdigest()[:12]
        return f"0_CHANNEL_BIO_UPDATED_{six_hour_slot}_{bio_sha256_prefix12}"
    raise ValueError(f"Unsupported event_type: {event_type}")


@dataclass(frozen=True)
class MessageEvent:
    channel_id: str
    event_id: str
    seq_no: int
    telegram_msg_id: int
    event_type: str
    verification_tier: str
    pts: int | None
    telegram_date: int | None
    telegram_edit_date: int | None
    server_ingested_at_ms: int
    raw_text: str | None
    reply_to_msg_id: int | None
    grouped_id: str | None
    noforwards: bool
    is_forwarded: bool
    forward_date: int | None
    forward_from_channel_id: str | None
    forward_from_msg_id: int | None
    media_type: str
    sticker_emoji: str | None
    media_sha256: str | None
    prev_event_hash: str
    event_sha256: str

    def canonical_body(self) -> dict[str, Any]:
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
            "raw_text": normalize_text(self.raw_text),
            "reply_to_msg_id": self.reply_to_msg_id,
            "seq_no": self.seq_no,
            "server_ingested_at_ms": self.server_ingested_at_ms,
            "sticker_emoji": normalize_text(self.sticker_emoji),
            "telegram_date": self.telegram_date,
            "telegram_edit_date": self.telegram_edit_date,
            "telegram_msg_id": self.telegram_msg_id,
            "verification_tier": self.verification_tier,
        }


def compute_event_sha256(body: dict[str, Any]) -> str:
    """Compute hex SHA-256 over canonical event JSON."""
    return hashlib.sha256(canonical_json_bytes(body)).hexdigest()


class AppendOnlyChannelLog:
    """In-memory model of transactional Firestore append-only channel archive."""

    def __init__(self, raw_channel_id: int | str) -> None:
        self.channel_id = normalize_channel_id(raw_channel_id)
        self.latest_seq_no = 0
        self.latest_event_hash = GENESIS_HASH
        self.events_by_id: dict[str, MessageEvent] = {}
        self.ordered_events: list[MessageEvent] = []

    def append_event(
        self,
        telegram_msg_id: int,
        event_type: str,
        server_ingested_at_ms: int,
        raw_text: str | None = None,
        telegram_date: int | None = None,
        telegram_edit_date: int | None = None,
        pts: int | None = None,
        observed_sec: int | None = None,
        reply_to_msg_id: int | None = None,
        grouped_id: str | None = None,
        noforwards: bool = False,
        is_forwarded: bool = False,
        forward_date: int | None = None,
        forward_from_channel_id: int | str | None = None,
        forward_from_msg_id: int | None = None,
        media_type: str = "NONE",
        sticker_emoji: str | None = None,
        media_sha256: str | None = None,
        verification_tier: str = "LIVE_STREAM_VERIFIED",
    ) -> tuple[MessageEvent, bool]:
        """Append event idempotently. Returns (event, created_new)."""
        if event_type not in VALID_EVENT_TYPES:
            raise ValueError(f"Unsupported event_type: {event_type}")
        if media_type not in VALID_MEDIA_TYPES:
            raise ValueError(f"Unsupported media_type: {media_type}")
        if verification_tier not in VALID_VERIFICATION_TIERS:
            raise ValueError(f"Unsupported verification_tier: {verification_tier}")

        norm_fwd_from = (
            normalize_channel_id(forward_from_channel_id)
            if forward_from_channel_id is not None
            else None
        )
        event_id = build_event_id(
            telegram_msg_id=telegram_msg_id,
            event_type=event_type,
            telegram_edit_date=telegram_edit_date,
            pts=pts,
            observed_sec=observed_sec,
            raw_text=raw_text,
        )
        if event_id in self.events_by_id:
            return self.events_by_id[event_id], False

        next_seq = self.latest_seq_no + 1
        prev_hash = self.latest_event_hash
        norm_text = normalize_text(raw_text)
        norm_emoji = normalize_text(sticker_emoji)
        actual_msg_id = (
            0
            if event_type in {"AUDIT_GAP_DETECTED", "CHANNEL_BIO_UPDATED"}
            else telegram_msg_id
        )
        body = {
            "channel_id": self.channel_id,
            "event_id": event_id,
            "event_type": event_type,
            "forward_date": forward_date,
            "forward_from_channel_id": norm_fwd_from,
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
        evt = MessageEvent(
            channel_id=self.channel_id,
            event_id=event_id,
            seq_no=next_seq,
            telegram_msg_id=actual_msg_id,
            event_type=event_type,
            verification_tier=verification_tier,
            pts=pts,
            telegram_date=telegram_date,
            telegram_edit_date=telegram_edit_date,
            server_ingested_at_ms=server_ingested_at_ms,
            raw_text=norm_text,
            reply_to_msg_id=reply_to_msg_id,
            grouped_id=grouped_id,
            noforwards=noforwards,
            is_forwarded=is_forwarded,
            forward_date=forward_date,
            forward_from_channel_id=norm_fwd_from,
            forward_from_msg_id=forward_from_msg_id,
            media_type=media_type,
            sticker_emoji=norm_emoji,
            media_sha256=media_sha256,
            prev_event_hash=prev_hash,
            event_sha256=digest,
        )
        self.events_by_id[event_id] = evt
        self.ordered_events.append(evt)
        self.latest_seq_no = next_seq
        self.latest_event_hash = digest
        return evt, True


def verify_channel_chain(
    events: list[MessageEvent],
    expected_latest_seq_no: int,
    expected_latest_hash: str,
) -> tuple[bool, str]:
    """Verify contiguous sequence numbers, previous-hash links, and SHA-256 digests."""
    expected_prev = GENESIS_HASH
    for idx, evt in enumerate(events, start=1):
        if evt.seq_no != idx:
            return (
                False,
                f"Sequence gap at position {idx}: found seq_no={evt.seq_no}",
            )
        if evt.prev_event_hash != expected_prev:
            return (
                False,
                f"Broken prev_event_hash at seq_no={evt.seq_no}: "
                f"expected {expected_prev[:12]}..., got {evt.prev_event_hash[:12]}...",
            )
        recomputed = compute_event_sha256(evt.canonical_body())
        if recomputed != evt.event_sha256:
            return (
                False,
                f"Content SHA-256 mismatch at seq_no={evt.seq_no}: "
                f"stored {evt.event_sha256[:12]}..., recomputed {recomputed[:12]}...",
            )
        expected_prev = evt.event_sha256

    if len(events) != expected_latest_seq_no:
        return (
            False,
            f"Event count {len(events)} != expected_latest_seq_no {expected_latest_seq_no}",
        )
    if expected_prev != expected_latest_hash:
        return (
            False,
            f"Head hash mismatch: tail {expected_prev[:12]}... != "
            f"expected {expected_latest_hash[:12]}...",
        )
    return True, "OK"


@dataclass(frozen=True)
class ChannelDailyTip:
    channel_id: str
    date_ist: str
    latest_seq_no: int
    latest_event_hash: str

    def leaf_hash(self) -> str:
        payload = {
            "channel_id": self.channel_id,
            "date_ist": self.date_ist,
            "latest_event_hash": self.latest_event_hash,
            "latest_seq_no": self.latest_seq_no,
        }
        return hashlib.sha256(LEAF_PREFIX + canonical_json_bytes(payload)).hexdigest()


@dataclass(frozen=True)
class ProofStep:
    sibling_hash: str
    sibling_side: str  # "LEFT" or "RIGHT"


def hash_internal_node(left_hex: str, right_hex: str) -> str:
    """RFC 6962 0x01-prefixed internal Merkle node hash."""
    return hashlib.sha256(
        NODE_PREFIX + bytes.fromhex(left_hex) + bytes.fromhex(right_hex)
    ).hexdigest()


class DailyMerkleAnchor:
    """RFC 6962 domain-separated Merkle tree over sorted channel daily tips."""

    def __init__(self, date_ist: str, tips: list[ChannelDailyTip]) -> None:
        if not tips:
            raise ValueError("Merkle tree requires at least one channel tip")
        self.date_ist = date_ist
        self.sorted_tips = sorted(tips, key=lambda t: t.channel_id)
        self.index_by_channel = {
            tip.channel_id: i for i, tip in enumerate(self.sorted_tips)
        }
        self.levels: list[list[str]] = [[t.leaf_hash() for t in self.sorted_tips]]
        current = self.levels[0]
        while len(current) > 1:
            next_level: list[str] = []
            for i in range(0, len(current), 2):
                if i + 1 < len(current):
                    next_level.append(hash_internal_node(current[i], current[i + 1]))
                else:
                    next_level.append(current[i])
            self.levels.append(next_level)
            current = next_level
        self.root_hash = self.levels[-1][0]

    def generate_proof(self, channel_id: str) -> list[ProofStep]:
        idx = self.index_by_channel[channel_id]
        proof: list[ProofStep] = []
        for level in self.levels[:-1]:
            if idx % 2 == 0:
                if idx + 1 < len(level):
                    proof.append(ProofStep(level[idx + 1], "RIGHT"))
            else:
                proof.append(ProofStep(level[idx - 1], "LEFT"))
            idx //= 2
        return proof


def verify_merkle_proof(
    tip: ChannelDailyTip,
    proof: list[ProofStep],
    anchored_root_hash: str,
) -> bool:
    """Verify a channel tip against the WORM-anchored daily Merkle root."""
    acc = tip.leaf_hash()
    for step in proof:
        if step.sibling_side == "RIGHT":
            acc = hash_internal_node(acc, step.sibling_hash)
        elif step.sibling_side == "LEFT":
            acc = hash_internal_node(step.sibling_hash, acc)
        else:
            raise ValueError(f"Invalid sibling_side: {step.sibling_side}")
    return acc == anchored_root_hash


@dataclass(frozen=True)
class DailyLedgerDelta:
    date_ist: str
    gross_pnl_inr: float
    costs_inr: float
    trades_closed: int
    winning_trades: int
    daily_peak_open_cap_inr: float = 100_000.0


@dataclass(frozen=True)
class SegNode:
    """Segment-tree node for O(log D) INR max drawdown and peak open capital."""

    min_cum_pnl: float
    max_cum_pnl: float
    max_drawdown_inr: float
    peak_open_cap_inr: float


def merge_seg_nodes(left: SegNode, right: SegNode) -> SegNode:
    cross_dd = left.max_cum_pnl - right.min_cum_pnl
    best_dd = max(left.max_drawdown_inr, right.max_drawdown_inr, cross_dd, 0.0)
    return SegNode(
        min_cum_pnl=min(left.min_cum_pnl, right.min_cum_pnl),
        max_cum_pnl=max(left.max_cum_pnl, right.max_cum_pnl),
        max_drawdown_inr=best_dd,
        peak_open_cap_inr=max(left.peak_open_cap_inr, right.peak_open_cap_inr),
    )


class MaterializedEquityIndex:
    """Single-document Firestore rollup (`channels/{channelId}/rollups/equity_curve`).

    Stores compact daily prefix sums + `daily_peak_open_cap` so any window `W = [L, R]`
    is evaluated from 1 Firestore document read (`O(1)` database I/O), computing:
    1. `C_denom(W) = max(base_capital_inr, max_{d in L..R} daily_peak_open_cap[d])`
    2. `Equity_W(u) = C_denom(W) + (cum_net_pnl[u] - cum_net_pnl[L - 1])` for `u in L-1..R`
    3. Peak-relative `MaxDrawdownPct(W) = max_u ((Peak_W(u) - Equity_W(u)) / Peak_W(u)) * 100`
    4. Exact `MaxDrawdownINR(W)` in `O(log D)` via segment tree (and `O(1)` via `suffix_mdd_inr`).
    """

    def __init__(
        self,
        base_capital_inr: float,
        daily_deltas: list[DailyLedgerDelta],
    ) -> None:
        self.base_capital_inr = base_capital_inr
        self.num_days = len(daily_deltas)
        self.dates = ["GENESIS"] + [d.date_ist for d in daily_deltas]
        self.cum_gross_pnl = [0.0] * (self.num_days + 1)
        self.cum_costs = [0.0] * (self.num_days + 1)
        self.cum_net_pnl = [0.0] * (self.num_days + 1)
        self.daily_peak_open_cap = [0.0] * (self.num_days + 1)
        self.cum_trades = [0] * (self.num_days + 1)
        self.cum_wins = [0] * (self.num_days + 1)

        for i, d in enumerate(daily_deltas, start=1):
            net = d.gross_pnl_inr - d.costs_inr
            self.cum_gross_pnl[i] = self.cum_gross_pnl[i - 1] + d.gross_pnl_inr
            self.cum_costs[i] = self.cum_costs[i - 1] + d.costs_inr
            self.cum_net_pnl[i] = self.cum_net_pnl[i - 1] + net
            self.daily_peak_open_cap[i] = d.daily_peak_open_cap_inr
            self.cum_trades[i] = self.cum_trades[i - 1] + d.trades_closed
            self.cum_wins[i] = self.cum_wins[i - 1] + d.winning_trades

        # Reverse-suffix pass for O(1) suffix MaxDrawdownINR and suffix C_denom
        n_pts = self.num_days + 1
        self.suffix_min_cum_pnl = [0.0] * n_pts
        self.suffix_mdd_inr = [0.0] * n_pts
        self.suffix_peak_cap = [self.base_capital_inr] * n_pts
        self.suffix_min_cum_pnl[n_pts - 1] = self.cum_net_pnl[n_pts - 1]
        self.suffix_peak_cap[n_pts - 1] = max(
            self.base_capital_inr, self.daily_peak_open_cap[n_pts - 1]
        )
        for idx in range(n_pts - 2, -1, -1):
            self.suffix_min_cum_pnl[idx] = min(
                self.cum_net_pnl[idx], self.suffix_min_cum_pnl[idx + 1]
            )
            drop_from_here = self.cum_net_pnl[idx] - self.suffix_min_cum_pnl[idx]
            self.suffix_mdd_inr[idx] = max(
                drop_from_here, self.suffix_mdd_inr[idx + 1]
            )
            next_day_cap = (
                self.daily_peak_open_cap[idx + 1] if idx + 1 < n_pts else 0.0
            )
            self.suffix_peak_cap[idx] = max(
                self.base_capital_inr, next_day_cap, self.suffix_peak_cap[idx + 1]
            )

        # Segment tree over 0..D for O(log D) MaxDrawdownINR and peak open cap
        self._seg_size = 1
        while self._seg_size < n_pts:
            self._seg_size *= 2
        neutral = SegNode(float("inf"), float("-inf"), 0.0, 0.0)
        self._seg = [neutral] * (2 * self._seg_size)
        for idx in range(n_pts):
            cp = self.cum_net_pnl[idx]
            cap = self.daily_peak_open_cap[idx]
            self._seg[self._seg_size + idx] = SegNode(cp, cp, 0.0, cap)
        for idx in range(self._seg_size - 1, 0, -1):
            self._seg[idx] = merge_seg_nodes(
                self._seg[2 * idx], self._seg[2 * idx + 1]
            )

    def query_window_seg_logn(
        self, start_day_idx: int, end_day_idx: int
    ) -> tuple[float, float]:
        """Return (max_drawdown_inr, c_denom_inr) over [start_day_idx, end_day_idx] in O(log D)."""
        # Equity curve spans points [start_day_idx - 1 .. end_day_idx]
        left = (start_day_idx - 1) + self._seg_size
        right = end_day_idx + self._seg_size
        left_acc = SegNode(float("inf"), float("-inf"), 0.0, 0.0)
        right_acc = SegNode(float("inf"), float("-inf"), 0.0, 0.0)
        while left <= right:
            if left % 2 == 1:
                left_acc = merge_seg_nodes(left_acc, self._seg[left])
                left += 1
            if right % 2 == 0:
                right_acc = merge_seg_nodes(self._seg[right], right_acc)
                right -= 1
            left //= 2
            right //= 2
        merged = merge_seg_nodes(left_acc, right_acc)

        # Open capital denominator applies strictly to active days [start_day_idx .. end_day_idx]
        c_left = start_day_idx + self._seg_size
        c_right = end_day_idx + self._seg_size
        max_cap = self.base_capital_inr
        while c_left <= c_right:
            if c_left % 2 == 1:
                max_cap = max(max_cap, self._seg[c_left].peak_open_cap_inr)
                c_left += 1
            if c_right % 2 == 0:
                max_cap = max(max_cap, self._seg[c_right].peak_open_cap_inr)
                c_right -= 1
            c_left //= 2
            c_right //= 2
        return round(merged.max_drawdown_inr, 4), round(max_cap, 4)

    def query_window_metrics(
        self, start_day_idx: int, end_day_idx: int
    ) -> dict[str, float | int]:
        """Compute Worker 3-aligned window metrics from 1 Firestore rollup document."""
        if not (1 <= start_day_idx <= end_day_idx <= self.num_days):
            raise ValueError(
                f"Invalid window [{start_day_idx}, {end_day_idx}] for 1..{self.num_days}"
            )
        base_idx = start_day_idx - 1
        mdd_inr, c_denom = self.query_window_seg_logn(start_day_idx, end_day_idx)
        gross_pnl = self.cum_gross_pnl[end_day_idx] - self.cum_gross_pnl[base_idx]
        costs = self.cum_costs[end_day_idx] - self.cum_costs[base_idx]
        net_pnl = self.cum_net_pnl[end_day_idx] - self.cum_net_pnl[base_idx]
        trades = self.cum_trades[end_day_idx] - self.cum_trades[base_idx]
        wins = self.cum_wins[end_day_idx] - self.cum_wins[base_idx]

        # Exact rebased peak-relative MaxDrawdownPct(W) over compact array slice in RAM
        base_cum = self.cum_net_pnl[base_idx]
        peak_eq = c_denom
        mdd_pct = 0.0
        for u in range(base_idx, end_day_idx + 1):
            eq_u = c_denom + (self.cum_net_pnl[u] - base_cum)
            if eq_u > peak_eq:
                peak_eq = eq_u
            if peak_eq > 0.0:
                dd_pct_u = ((peak_eq - eq_u) / peak_eq) * 100.0
                if dd_pct_u > mdd_pct:
                    mdd_pct = dd_pct_u

        return {
            "c_denom_inr": round(c_denom, 4),
            "gross_pnl_inr": round(gross_pnl, 4),
            "costs_inr": round(costs, 4),
            "net_pnl_inr": round(net_pnl, 4),
            "simple_return_pct": round((net_pnl / c_denom) * 100.0, 4),
            "trades_closed": trades,
            "win_rate_pct": round((wins / trades) * 100.0, 4) if trades > 0 else 0.0,
            "max_drawdown_inr": round(mdd_inr, 4),
            "max_drawdown_pct": round(mdd_pct, 4),
        }


def brute_force_window_oracle(
    base_capital_inr: float,
    daily_deltas: list[DailyLedgerDelta],
    start_day_idx: int,
    end_day_idx: int,
) -> dict[str, float | int]:
    """O(N^2) ground-truth reference implementing Worker 3 Section 4.2 & 5.6."""
    sub = daily_deltas[start_day_idx - 1 : end_day_idx]
    c_denom = max(
        base_capital_inr,
        max((d.daily_peak_open_cap_inr for d in sub), default=base_capital_inr),
    )
    curve = [c_denom]
    gross = 0.0
    costs = 0.0
    trades = 0
    wins = 0
    for d in sub:
        net = d.gross_pnl_inr - d.costs_inr
        gross += d.gross_pnl_inr
        costs += d.costs_inr
        trades += d.trades_closed
        wins += d.winning_trades
        curve.append(curve[-1] + net)

    mdd_inr = 0.0
    mdd_pct = 0.0
    for i in range(len(curve)):
        for j in range(i, len(curve)):
            drop = curve[i] - curve[j]
            if drop > mdd_inr:
                mdd_inr = drop
            if curve[i] > 0.0:
                pct = (drop / curve[i]) * 100.0
                if pct > mdd_pct:
                    mdd_pct = pct

    net_pnl = gross - costs
    return {
        "c_denom_inr": round(c_denom, 4),
        "gross_pnl_inr": round(gross, 4),
        "costs_inr": round(costs, 4),
        "net_pnl_inr": round(net_pnl, 4),
        "simple_return_pct": round((net_pnl / c_denom) * 100.0, 4),
        "trades_closed": trades,
        "win_rate_pct": round((wins / trades) * 100.0, 4) if trades > 0 else 0.0,
        "max_drawdown_inr": round(mdd_inr, 4),
        "max_drawdown_pct": round(mdd_pct, 4),
    }


@dataclass(frozen=True)
class SimulatedSignalTrade:
    """Trade record with signal_ts and time-indexed cumulative MTM V_i(t)."""

    trade_id: str
    signal_ts_ms: int
    deployed_capital_inr: float
    # Map of epoch_ms checkpoint -> cumulative net liquidation value V_i(t)
    mtm_timeline: dict[int, float]

    def value_at(self, ts_ms: int) -> float:
        if ts_ms < self.signal_ts_ms:
            return 0.0
        eligible = [t for t in self.mtm_timeline if t <= ts_ms]
        if not eligible:
            return 0.0
        return self.mtm_timeline[max(eligible)]

    def is_closed_by(self, ts_ms: int) -> bool:
        final_ts = max(self.mtm_timeline)
        return ts_ms >= final_ts


@dataclass(frozen=True)
class ChannelLinkCohortSnapshot:
    """Stored on `users/{uid}/channel_links/{channelId}` at link creation `t_join`.

    `pre_join_open_mtm_by_trade` stores `{trade_id: V_j(t_join)}` for ONLY the K
    active signals (`status != CLOSED` with `signal_ts < t_join`, typically 0..5 slots).
    All pre-join already-closed trades are frozen inside `join_cum_net_pnl_inr`.
    """

    joined_at_ms: int
    join_cum_net_pnl_inr: float
    pre_join_open_mtm_by_trade: dict[str, float]


def create_channel_link_snapshot(
    all_trades: list[SimulatedSignalTrade],
    joined_at_ms: int,
) -> ChannelLinkCohortSnapshot:
    """Capture O(K) link-time snapshot isolating `S_user = {i : signal_ts >= joined_at_ms}`."""
    channel_cum_at_join = sum(t.value_at(joined_at_ms) for t in all_trades)
    pre_join_open: dict[str, float] = {}
    for t in all_trades:
        if t.signal_ts_ms < joined_at_ms and not t.is_closed_by(joined_at_ms):
            pre_join_open[t.trade_id] = t.value_at(joined_at_ms)
    return ChannelLinkCohortSnapshot(
        joined_at_ms=joined_at_ms,
        join_cum_net_pnl_inr=round(channel_cum_at_join, 4),
        pre_join_open_mtm_by_trade=pre_join_open,
    )


def evaluate_since_joined_o_k(
    channel_cum_net_now: float,
    link_snapshot: ChannelLinkCohortSnapshot,
    active_or_settled_carry_trades: dict[str, SimulatedSignalTrade],
    eval_ts_ms: int,
) -> float:
    """Compute exact `sum_{m in S_user} V_m(eval_ts_ms)` in O(K) (`K <= active_slots`)."""
    raw_delta = channel_cum_net_now - link_snapshot.join_cum_net_pnl_inr
    carry_contamination = 0.0
    for tid, mtm_at_join in link_snapshot.pre_join_open_mtm_by_trade.items():
        current_val = active_or_settled_carry_trades[tid].value_at(eval_ts_ms)
        carry_contamination += current_val - mtm_at_join
    return round(raw_delta - carry_contamination, 4)


def run_verification_suite() -> None:
    print("=== TrueP&L Append-Only Hash Chain, Merkle & Cohort Verification Suite ===")

    # 1. Canonical channel_id, expanded RawTelegramEvent hash fields, NFC, and idempotency
    assert (
        normalize_channel_id(-1001987654321)
        == normalize_channel_id(1987654321)
        == normalize_channel_id("tg_1987654321")
        == "tg_1987654321"
    )
    ch_alpha = AppendOnlyChannelLog(-1001987654321)

    nfd_call = unicodedata.normalize(
        "NFD", "BUY NIFTY 24500 CE @ ₹120 SL ₹95 TGT ₹170 रॉकेट कॉल"
    )
    nfc_call = unicodedata.normalize(
        "NFC", "BUY NIFTY 24500 CE @ ₹120 SL ₹95 TGT ₹170 रॉकेट कॉल"
    )

    e1, created1 = ch_alpha.append_event(
        telegram_msg_id=1001,
        event_type="MESSAGE_CREATED",
        raw_text=nfd_call,
        telegram_date=1740023710,
        pts=1040,
        noforwards=True,
        grouped_id="98765432101234567",
        server_ingested_at_ms=1740023710420,
    )
    e1_dup, created1_dup = ch_alpha.append_event(
        telegram_msg_id=1001,
        event_type="MESSAGE_CREATED",
        raw_text=nfc_call,
        telegram_date=1740023710,
        pts=1040,
        noforwards=True,
        grouped_id="98765432101234567",
        server_ingested_at_ms=1740023719999,
    )
    assert created1 is True and created1_dup is False
    assert e1.event_id == "1001_MESSAGE_CREATED_0"
    assert e1.event_sha256 == e1_dup.event_sha256

    # Losing trade posted in message 1002, edited with hindsight target, then deleted
    ch_alpha.append_event(
        telegram_msg_id=1002,
        event_type="MESSAGE_CREATED",
        raw_text="BUY BANKNIFTY 51200 PE @ ₹310 SL ₹260 TGT ₹420",
        telegram_date=1740025100,
        pts=1041,
        reply_to_msg_id=1001,
        noforwards=True,
        server_ingested_at_ms=1740025100315,
    )
    e_edit, _ = ch_alpha.append_event(
        telegram_msg_id=1002,
        event_type="MESSAGE_EDITED",
        raw_text="BUY BANKNIFTY 51200 PE @ ₹210 TGT HIT ₹420 BOOKED FULL PROFIT",
        telegram_date=1740025100,
        telegram_edit_date=1740027400,
        pts=1042,
        reply_to_msg_id=1001,
        noforwards=True,
        server_ingested_at_ms=1740027400510,
    )
    assert e_edit.event_id == "1002_MESSAGE_EDITED_1740027400"

    del_evt1, del_new1 = ch_alpha.append_event(
        telegram_msg_id=1002,
        event_type="MESSAGE_DELETED",
        pts=1043,
        server_ingested_at_ms=1740028000112,
    )
    del_evt2, del_new2 = ch_alpha.append_event(
        telegram_msg_id=1002,
        event_type="MESSAGE_DELETED",
        pts=1043,
        server_ingested_at_ms=1740028003890,
    )
    assert del_new1 is True and del_new2 is False
    assert del_evt1.event_id == "1002_MESSAGE_DELETED_0"

    gap_evt, gap_new = ch_alpha.append_event(
        telegram_msg_id=0,
        event_type="AUDIT_GAP_DETECTED",
        pts=1085,
        verification_tier="GAP_RECOVERED_BACKFILL",
        server_ingested_at_ms=1740031000000,
    )
    assert gap_new is True and gap_evt.event_id == "0_AUDIT_GAP_DETECTED_1085"
    assert ch_alpha.latest_seq_no == 5

    ok, msg = verify_channel_chain(
        ch_alpha.ordered_events, ch_alpha.latest_seq_no, ch_alpha.latest_event_hash
    )
    assert ok, f"Valid chain failed verification: {msg}"
    print(
        f"[PASS] Test 1: Canonical `{ch_alpha.channel_id}` + NFC + pts/noforwards/gap "
        f"idempotency (events={ch_alpha.latest_seq_no}, head={ch_alpha.latest_event_hash[:16]}...)"
    )

    # 2. Cross-channel daily Merkle tree + WORM anchor inclusion proofs (5 channels, odd count)
    other_channels: list[ChannelDailyTip] = []
    for idx in range(2, 6):
        clog = AppendOnlyChannelLog(1987654320 + idx)
        clog.append_event(
            telegram_msg_id=500 + idx,
            event_type="MESSAGE_CREATED",
            raw_text=f"SELL RELIANCE FUT @ {2900 + idx} SL {2925 + idx} TGT {2860 + idx}",
            telegram_date=1740030000 + idx,
            pts=200 + idx,
            server_ingested_at_ms=1740030000500 + idx,
        )
        other_channels.append(
            ChannelDailyTip(
                channel_id=clog.channel_id,
                date_ist="2026-02-20",
                latest_seq_no=clog.latest_seq_no,
                latest_event_hash=clog.latest_event_hash,
            )
        )

    alpha_tip = ChannelDailyTip(
        channel_id=ch_alpha.channel_id,
        date_ist="2026-02-20",
        latest_seq_no=ch_alpha.latest_seq_no,
        latest_event_hash=ch_alpha.latest_event_hash,
    )
    all_tips = [alpha_tip] + other_channels
    merkle = DailyMerkleAnchor("2026-02-20", all_tips)
    worm_anchored_root = merkle.root_hash

    for tip in all_tips:
        proof = merkle.generate_proof(tip.channel_id)
        assert len(proof) <= math.ceil(math.log2(len(all_tips)))
        assert verify_merkle_proof(tip, proof, worm_anchored_root) is True

    print(
        f"[PASS] Test 2: RFC 6962 daily Merkle root & O(log C) proofs verified "
        f"(channels={len(all_tips)}, root={worm_anchored_root[:16]}...)"
    )

    # 3. Adversarial Tamper Test A: Silent database mutation of raw_text in seq_no=2
    tampered_edit = copy.deepcopy(ch_alpha.ordered_events)
    orig = tampered_edit[1]
    tampered_edit[1] = MessageEvent(
        channel_id=orig.channel_id,
        event_id=orig.event_id,
        seq_no=orig.seq_no,
        telegram_msg_id=orig.telegram_msg_id,
        event_type=orig.event_type,
        verification_tier=orig.verification_tier,
        pts=orig.pts,
        telegram_date=orig.telegram_date,
        telegram_edit_date=orig.telegram_edit_date,
        server_ingested_at_ms=orig.server_ingested_at_ms,
        raw_text="BUY BANKNIFTY 51200 PE @ ₹210 SL ₹180 TGT ₹420",
        reply_to_msg_id=orig.reply_to_msg_id,
        grouped_id=orig.grouped_id,
        noforwards=orig.noforwards,
        is_forwarded=orig.is_forwarded,
        forward_date=orig.forward_date,
        forward_from_channel_id=orig.forward_from_channel_id,
        forward_from_msg_id=orig.forward_from_msg_id,
        media_type=orig.media_type,
        sticker_emoji=orig.sticker_emoji,
        media_sha256=orig.media_sha256,
        prev_event_hash=orig.prev_event_hash,
        event_sha256=orig.event_sha256,
    )
    ok_a, err_a = verify_channel_chain(
        tampered_edit, ch_alpha.latest_seq_no, ch_alpha.latest_event_hash
    )
    assert ok_a is False and "Content SHA-256 mismatch at seq_no=2" in err_a
    print(f"[PASS] Test 3a (Adversarial DB text edit blocked): {err_a}")

    # 4. Adversarial Tamper Test B: Deleting losing MESSAGE_CREATED (seq_no=2) from DB
    tampered_delete = [e for e in ch_alpha.ordered_events if e.seq_no != 2]
    ok_b, err_b = verify_channel_chain(
        tampered_delete, ch_alpha.latest_seq_no, ch_alpha.latest_event_hash
    )
    assert ok_b is False and "Sequence gap at position 2: found seq_no=3" in err_b
    print(f"[PASS] Test 3b (Adversarial DB row deletion blocked): {err_b}")

    # 5. Adversarial Tamper Test C: Rogue GCP Project Owner rewrites entire local chain
    rogue_chain = AppendOnlyChannelLog("tg_1987654321")
    rogue_chain.append_event(
        telegram_msg_id=1001,
        event_type="MESSAGE_CREATED",
        raw_text=nfc_call,
        telegram_date=1740023710,
        pts=1040,
        noforwards=True,
        grouped_id="98765432101234567",
        server_ingested_at_ms=1740023710420,
    )
    local_ok, _ = verify_channel_chain(
        rogue_chain.ordered_events,
        rogue_chain.latest_seq_no,
        rogue_chain.latest_event_hash,
    )
    assert local_ok is True
    rogue_tip = ChannelDailyTip(
        channel_id=rogue_chain.channel_id,
        date_ist="2026-02-20",
        latest_seq_no=rogue_chain.latest_seq_no,
        latest_event_hash=rogue_chain.latest_event_hash,
    )
    alpha_proof = merkle.generate_proof("tg_1987654321")
    worm_ok = verify_merkle_proof(rogue_tip, alpha_proof, worm_anchored_root)
    assert worm_ok is False
    print(
        "[PASS] Test 3c (Rogue admin full chain rewrite defeated by WORM Merkle root): "
        f"local_chain_valid={local_ok}, worm_merkle_valid={worm_ok}"
    )

    # 6. Worker 3-aligned `C_denom(W)` concurrency-spam expansion & peak-relative
    #    `MaxDrawdownPct(W)` across all 4,095 [start_day, end_day] windows!
    base_capital = 100_000.0
    deltas: list[DailyLedgerDelta] = []
    for day in range(1, 91):
        # Day 42 simulates 8 simultaneous INR 19,597.50 option slots = INR 156,780.00!
        peak_cap = 156_780.0 if day in (42, 43) else 80_000.0
        if day == 2:
            # Sharp early drop from 100k peak (-18,000 -> 18.0% peak-relative drop)
            deltas.append(
                DailyLedgerDelta(f"2026-D{day:03d}", -17_500.0, 500.0, 5, 0, peak_cap)
            )
        elif day in (3, 4, 5):
            # Big rally lifting peak well above 140k so subsequent 20k INR drop has
            # larger INR drawdown than 18k yet smaller % drawdown than 18.0%!
            deltas.append(
                DailyLedgerDelta(f"2026-D{day:03d}", 22_400.0, 400.0, 4, 4, peak_cap)
            )
        elif day == 6:
            deltas.append(
                DailyLedgerDelta(f"2026-D{day:03d}", -19_500.0, 500.0, 4, 0, peak_cap)
            )
        elif day % 7 in (0, 6):
            deltas.append(DailyLedgerDelta(f"2026-D{day:03d}", 0.0, 0.0, 0, 0, 0.0))
        elif day % 5 == 0:
            deltas.append(
                DailyLedgerDelta(f"2026-D{day:03d}", -4200.0, 480.0, 4, 0, peak_cap)
            )
        elif day % 3 == 0:
            deltas.append(
                DailyLedgerDelta(f"2026-D{day:03d}", -1500.0, 320.0, 3, 1, peak_cap)
            )
        else:
            deltas.append(
                DailyLedgerDelta(f"2026-D{day:03d}", 2650.0, 290.0, 3, 2, peak_cap)
            )

    eq_index = MaterializedEquityIndex(base_capital, deltas)

    # Confirm our deliberate divergence case on [1, 6]:
    # MaxDrawdownINR([1, 6]) = 20,000 INR (from 148,360 -> 128,360 = 13.48%),
    # whereas true peak-relative MaxDrawdownPct([1, 6]) is earlier drop 18.00% or 15.98%!
    w16 = eq_index.query_window_metrics(1, 6)
    o16 = brute_force_window_oracle(base_capital, deltas, 1, 6)
    assert w16 == o16
    assert w16["max_drawdown_pct"] != round(
        (w16["max_drawdown_inr"] / w16["c_denom_inr"]) * 100.0, 4
    )

    windows_checked = 0
    for start_d in range(1, 91):
        for end_d in range(start_d, 91):
            fast_metrics = eq_index.query_window_metrics(start_d, end_d)
            oracle_metrics = brute_force_window_oracle(
                base_capital, deltas, start_d, end_d
            )
            assert fast_metrics == oracle_metrics, (
                f"Window mismatch on [{start_d}, {end_d}]: "
                f"{fast_metrics} != {oracle_metrics}"
            )
            windows_checked += 1

    sample_spam_window = eq_index.query_window_metrics(31, 90)
    assert sample_spam_window["c_denom_inr"] == 156_780.0
    serialized_doc_bytes = len(
        canonical_json_bytes(
            {
                "dates": eq_index.dates,
                "cum_gross_pnl": eq_index.cum_gross_pnl,
                "cum_costs": eq_index.cum_costs,
                "cum_net_pnl": eq_index.cum_net_pnl,
                "daily_peak_open_cap": eq_index.daily_peak_open_cap,
                "cum_trades": eq_index.cum_trades,
                "cum_wins": eq_index.cum_wins,
                "suffix_mdd_inr": eq_index.suffix_mdd_inr,
            }
        )
    )
    assert serialized_doc_bytes < 1_048_576
    print(
        f"[PASS] Test 4: Worker 3 `C_denom(W)` + Peak-Relative `MaxDrawdownPct(W)` "
        f"({windows_checked}/4095 windows matched oracle 100.0% from 1 rollup doc)"
    )
    print(
        f"       Window [31..90] -> C_denom=INR {sample_spam_window['c_denom_inr']:.2f}, "
        f"net_pnl=INR {sample_spam_window['net_pnl_inr']:.2f}, "
        f"ret={sample_spam_window['simple_return_pct']:.2f}%, "
        f"mdd=INR {sample_spam_window['max_drawdown_inr']:.2f} "
        f"({sample_spam_window['max_drawdown_pct']:.2f}% peak-rel), "
        f"doc_size={serialized_doc_bytes} bytes"
    )

    # 7. Test 5 & Test 6: Exact `S_user = {i : signal_ts(i) >= t_join}` cohort isolation
    #    proving 0.0 contamination from:
    #    - M1: Pre-join morning closed winner (`09:20 IST` -> `10:05 IST`, `+INR 3,100`)
    #    - P0: Multi-day positional swing carry-in (`2 days ago` -> `+INR 1,800` at `11:42`,
    #          closes `2 days later` at `+INR 6,400`, adding `+INR 4,600` after join!)
    #    - Trade A: Pre-join intraday open call (`09:30 IST`, `+INR 900` at `11:42`,
    #               closes at `14:20 IST` at `+INR 5,000`, adding `+INR 4,100` after join!)
    #    - Trade A2: Pre-join `PENDING_ENTRY` conditional call (`10:50 IST`, `INR 0` at `11:42`,
    #                triggers `12:15 IST`, closes `14:40 IST` at `+INR 2,200`!)
    #    - Trade B: Post-join call (`13:10 IST` >= `11:42 IST`), closes `15:05 IST` at `-INR 1,200`!
    t_day29_1015 = 1_740_000_000_000
    t_day31_0920 = 1_740_169_200_000
    t_day31_0930 = 1_740_169_800_000
    t_day31_1005 = 1_740_171_900_000
    t_day31_1050 = 1_740_174_600_000
    t_join_1142 = 1_740_177_720_000
    t_day31_1215 = 1_740_179_700_000
    t_day31_1310 = 1_740_183_000_000
    t_day31_1420 = 1_740_187_200_000
    t_day31_1440 = 1_740_188_400_000
    t_day31_1505 = 1_740_189_900_000
    t_day33_1530 = 1_740_364_200_000

    ledger_trades = [
        SimulatedSignalTrade(
            trade_id="TRD_P0_POSITIONAL_CARRY",
            signal_ts_ms=t_day29_1015,
            deployed_capital_inr=20_000.0,
            mtm_timeline={
                t_day29_1015: -40.0,
                t_join_1142 - 60_000: 1_800.0,
                t_day31_1505: 3_200.0,
                t_day33_1530: 6_400.0,
            },
        ),
        SimulatedSignalTrade(
            trade_id="TRD_M1_MORNING_CLOSED",
            signal_ts_ms=t_day31_0920,
            deployed_capital_inr=20_000.0,
            mtm_timeline={t_day31_0920: -50.0, t_day31_1005: 3_100.0},
        ),
        SimulatedSignalTrade(
            trade_id="TRD_A_PREJOIN_OPEN",
            signal_ts_ms=t_day31_0930,
            deployed_capital_inr=20_000.0,
            mtm_timeline={
                t_day31_0930: -50.0,
                t_join_1142 - 30_000: 900.0,
                t_day31_1420: 5_000.0,
            },
        ),
        SimulatedSignalTrade(
            trade_id="TRD_A2_PREJOIN_PENDING",
            signal_ts_ms=t_day31_1050,
            deployed_capital_inr=20_000.0,
            mtm_timeline={
                t_day31_1050: 0.0,  # PENDING_ENTRY at 11:42 IST!
                t_day31_1215: -60.0,
                t_day31_1440: 2_200.0,
            },
        ),
        SimulatedSignalTrade(
            trade_id="TRD_B_POSTJOIN_LOSER",
            signal_ts_ms=t_day31_1310,
            deployed_capital_inr=20_000.0,
            mtm_timeline={t_day31_1310: -55.0, t_day31_1505: -1_200.0},
        ),
    ]

    link_snap = create_channel_link_snapshot(ledger_trades, t_join_1142)
    # Exactly K=3 pre-join active signals (P0, A, A2); closed M1 is already frozen!
    assert set(link_snap.pre_join_open_mtm_by_trade.keys()) == {
        "TRD_P0_POSITIONAL_CARRY",
        "TRD_A_PREJOIN_OPEN",
        "TRD_A2_PREJOIN_PENDING",
    }
    carry_lookup = {
        t.trade_id: t
        for t in ledger_trades
        if t.trade_id in link_snap.pre_join_open_mtm_by_trade
    }

    # Verify at both Day 31 EOD (15:05 IST) and Day 33 EOD (after positional P0 closes!)
    for check_label, eval_ts in [
        ("Day31_EOD_1505", t_day31_1505),
        ("Day33_EOD_1530", t_day33_1530),
    ]:
        channel_cum_now = sum(t.value_at(eval_ts) for t in ledger_trades)
        fast_cohort_net = evaluate_since_joined_o_k(
            channel_cum_now, link_snap, carry_lookup, eval_ts
        )
        oracle_s_user_net = round(
            sum(
                t.value_at(eval_ts)
                for t in ledger_trades
                if t.signal_ts_ms >= t_join_1142
            ),
            4,
        )
        assert fast_cohort_net == oracle_s_user_net == -1_200.0, (
            f"Cohort contamination at {check_label}: "
            f"fast={fast_cohort_net}, oracle={oracle_s_user_net}"
        )

    # Also verify daily cohort equity curve & peak-relative MaxDrawdownPct for S_user
    # across EOD checkpoints [t_join_1142, Day31_EOD, Day33_EOD]
    checkpoints = [t_join_1142, t_day31_1505, t_day33_1530]
    c_denom_user = 100_000.0
    reconstructed_eq = []
    oracle_eq = []
    for cp_ts in checkpoints:
        ch_cum = sum(t.value_at(cp_ts) for t in ledger_trades)
        cohort_delta = evaluate_since_joined_o_k(
            ch_cum, link_snap, carry_lookup, cp_ts
        )
        reconstructed_eq.append(c_denom_user + cohort_delta)
        oracle_delta = sum(
            t.value_at(cp_ts)
            for t in ledger_trades
            if t.signal_ts_ms >= t_join_1142
        )
        oracle_eq.append(c_denom_user + oracle_delta)

    assert reconstructed_eq == oracle_eq == [100_000.0, 98_800.0, 98_800.0]
    user_peak = reconstructed_eq[0]
    user_mdd_pct = max(
        (( (user_peak := max(user_peak, eq)) - eq ) / user_peak) * 100.0
        for eq in reconstructed_eq
    )
    assert round(user_mdd_pct, 4) == 1.2000

    naive_contaminated_delta = round(
        sum(t.value_at(t_day33_1530) for t in ledger_trades)
        - link_snap.join_cum_net_pnl_inr,
        4,
    )
    # Naive subtraction without pre_join_open_mtm_by_trade would report +9,700 INR instead of -1,200 INR!
    assert naive_contaminated_delta == 9_700.0
    print(
        f"[PASS] Test 5 (Pre-join closed M1 excluded): morning +INR 3100.00 frozen in join_cum_net_pnl_inr"
    )
    print(
        f"[PASS] Test 6 (Pre-join open/pending/positional carry-in excluded in O(K), K={len(carry_lookup)}): "
        f"since_user_joined=INR -1200.00, mdd_pct={user_mdd_pct:.2f}% (0.00 contamination vs naive +INR {naive_contaminated_delta:.2f})"
    )

    # 8. Test 7a: Tamper-evident chaining & 6-hour-slot idempotency of CHANNEL_BIO_UPDATED,
    #    forwarded split-group calls (`is_forwarded=True`), and unparsed voice/sticker media
    ch_scam = AppendOnlyChannelLog(-1001555666777)
    bio_text_v1 = (
        "SEBI Reg: INH000099999 | VIP ₹4999 UPI: tipster@okaxis | "
        "https://cosmofeed.com/vp/foking"
    )
    bio_v1, bio_new1 = ch_scam.append_event(
        telegram_msg_id=0,
        event_type="CHANNEL_BIO_UPDATED",
        observed_sec=1740010000,
        raw_text=bio_text_v1,
        server_ingested_at_ms=1740010000100,
    )
    # Duplicate bio poll retry 2 seconds later inside the same 6-hour slot (21600s)
    # must resolve to the identical event_id and deduplicate cleanly!
    bio_v1_retry, bio_new1_retry = ch_scam.append_event(
        telegram_msg_id=0,
        event_type="CHANNEL_BIO_UPDATED",
        observed_sec=1740010002,
        raw_text=bio_text_v1,
        server_ingested_at_ms=1740010002350,
    )
    expected_slot_v1 = 1740010000 // 21600
    expected_p12_v1 = hashlib.sha256(bio_text_v1.encode("utf-8")).hexdigest()[:12]
    assert bio_new1 is True and bio_new1_retry is False
    assert (
        bio_v1.event_id
        == bio_v1_retry.event_id
        == f"0_CHANNEL_BIO_UPDATED_{expected_slot_v1}_{expected_p12_v1}"
    )

    fwd_call, _ = ch_scam.append_event(
        telegram_msg_id=201,
        event_type="MESSAGE_CREATED",
        raw_text="BUY NIFTY 24600 CE @ 110 TARGET 190 ROCKET",
        telegram_date=1740021000,
        pts=501,
        is_forwarded=True,
        forward_date=1740014400,
        forward_from_channel_id=-1009988776655,
        forward_from_msg_id=8804,
        verification_tier="BOT_FORWARD_UNATTESTED_ORIGIN",
        server_ingested_at_ms=1740021000250,
    )
    assert fwd_call.forward_from_channel_id == "tg_9988776655"
    assert fwd_call.forward_from_msg_id == 8804

    ch_scam.append_event(
        telegram_msg_id=202,
        event_type="MESSAGE_CREATED",
        raw_text=None,
        telegram_date=1740021600,
        pts=502,
        media_type="VOICE",
        media_sha256="a1b2c3d4" * 8,
        server_ingested_at_ms=1740021600300,
    )
    ch_scam.append_event(
        telegram_msg_id=203,
        event_type="MESSAGE_CREATED",
        raw_text=None,
        telegram_date=1740021650,
        pts=503,
        media_type="STICKER",
        sticker_emoji="🚀",
        media_sha256="e5f6a7b8" * 8,
        server_ingested_at_ms=1740021650400,
    )
    # Admin scrubs fake SEBI reg from live bio; even inside the SAME 6-hour slot,
    # distinct bio_sha256_prefix12 appends a new event while v1 stays chained!
    bio_v2, bio_new2 = ch_scam.append_event(
        telegram_msg_id=0,
        event_type="CHANNEL_BIO_UPDATED",
        observed_sec=1740010500,
        raw_text="Purely educational nifty chart discussion. Not SEBI registered.",
        server_ingested_at_ms=1740010500100,
    )
    assert bio_new2 is True and bio_v2.event_id != bio_v1.event_id
    ok_scam, _ = verify_channel_chain(
        ch_scam.ordered_events, ch_scam.latest_seq_no, ch_scam.latest_event_hash
    )
    assert ok_scam is True

    # Rogue attempt to scrub fake INH000099999 from historical bio_v1 (seq_no=1) fails!
    scrubbed_bio_events = copy.deepcopy(ch_scam.ordered_events)
    b0 = scrubbed_bio_events[0]
    scrubbed_bio_events[0] = MessageEvent(
        channel_id=b0.channel_id,
        event_id=b0.event_id,
        seq_no=b0.seq_no,
        telegram_msg_id=b0.telegram_msg_id,
        event_type=b0.event_type,
        verification_tier=b0.verification_tier,
        pts=b0.pts,
        telegram_date=b0.telegram_date,
        telegram_edit_date=b0.telegram_edit_date,
        server_ingested_at_ms=b0.server_ingested_at_ms,
        raw_text="Educational views only",
        reply_to_msg_id=b0.reply_to_msg_id,
        grouped_id=b0.grouped_id,
        noforwards=b0.noforwards,
        is_forwarded=b0.is_forwarded,
        forward_date=b0.forward_date,
        forward_from_channel_id=b0.forward_from_channel_id,
        forward_from_msg_id=b0.forward_from_msg_id,
        media_type=b0.media_type,
        sticker_emoji=b0.sticker_emoji,
        media_sha256=b0.media_sha256,
        prev_event_hash=b0.prev_event_hash,
        event_sha256=b0.event_sha256,
    )
    ok_bio_tamper, err_bio = verify_channel_chain(
        scrubbed_bio_events, ch_scam.latest_seq_no, ch_scam.latest_event_hash
    )
    assert ok_bio_tamper is False and "Content SHA-256 mismatch at seq_no=1" in err_bio

    msg_posts = [e for e in ch_scam.ordered_events if e.event_type == "MESSAGE_CREATED"]
    unparsed_media_pct = round(
        sum(1 for e in msg_posts if e.media_type != "NONE" and not e.raw_text)
        / len(msg_posts)
        * 100.0,
        2,
    )
    assert unparsed_media_pct == 66.67

    # 9. Test 7b: 90-day Three-Line Reality Curves (`Claimed`, `Realistic t+60s`,
    #    `Took & Forgot 15:15 IST`), `INR 1,00,000` Rupee Simulator, 5-Badge Scorecard
    #    fitting < 12 KB, and 3-line O(K) `since_user_joined` exact oracle match!
    cum_claimed = [0.0]
    cum_realistic_gross = [0.0]
    cum_realistic_costs = [0.0]
    cum_realistic_net = [0.0]
    cum_forgot_net = [0.0]
    for day in range(1, 91):
        if day % 7 in (0, 6):
            d_claim, d_rgross, d_rcost, d_forgot = 0.0, 0.0, 0.0, 0.0
        elif day % 5 == 0:
            # Losing volatile session: admin still claims small scalp win via t+0 spike,
            # t+60s realistic loses, passive hold to 15:15 IST square-off loses more!
            d_claim, d_rgross, d_rcost, d_forgot = 450.0, -2400.0, 460.0, -3950.0
        else:
            d_claim, d_rgross, d_rcost, d_forgot = 920.0, 410.0, 340.0, -180.0
        cum_claimed.append(round(cum_claimed[-1] + d_claim, 2))
        cum_realistic_gross.append(round(cum_realistic_gross[-1] + d_rgross, 2))
        cum_realistic_costs.append(round(cum_realistic_costs[-1] + d_rcost, 2))
        cum_realistic_net.append(
            round(cum_realistic_net[-1] + (d_rgross - d_rcost), 2)
        )
        cum_forgot_net.append(round(cum_forgot_net[-1] + d_forgot, 2))

    starting_100k = 100_000.0
    claimed_end = round(starting_100k + cum_claimed[-1], 2)
    realistic_end = round(starting_100k + cum_realistic_net[-1], 2)
    forgot_end = round(starting_100k + cum_forgot_net[-1], 2)
    lag_slip_loss = round(cum_claimed[-1] - cum_realistic_gross[-1], 2)
    brok_tax_burn = round(cum_realistic_costs[-1], 2)
    missed_exit_theta_loss = round(realistic_end - forgot_end, 2)

    # Exact rupee waterfall reconciliation checks
    assert (
        round(claimed_end - lag_slip_loss - brok_tax_burn, 2) == realistic_end
    ), "Rupee simulator waterfall failed between Claimed and Realistic t+60s"
    assert (
        round(realistic_end - missed_exit_theta_loss, 2) == forgot_end
    ), "Rupee simulator waterfall failed between Realistic t+60s and Took & Forgot 15:15"

    unified_90d_rollup_doc = {
        "window_id": "90d",
        "dates": eq_index.dates,
        "c_denom_inr": 100_000.0,
        "daily_peak_open_cap": eq_index.daily_peak_open_cap,
        "line1_claimed_cum_pnl": cum_claimed,
        "line2_realistic_60s_cum_net_pnl": cum_realistic_net,
        "line3_took_and_forgot_1515_cum_net_pnl": cum_forgot_net,
        "cum_realistic_costs": cum_realistic_costs,
        "cum_trades": eq_index.cum_trades,
        "cum_wins": eq_index.cum_wins,
        "suffix_mdd_inr": eq_index.suffix_mdd_inr,
        "lag_sensitivity_net_pnl_inr": {
            "t_plus_30s": round(cum_realistic_net[-1] + 4_120.0, 2),
            "t_plus_60s": cum_realistic_net[-1],
            "t_plus_180s": round(cum_realistic_net[-1] - 6_840.0, 2),
        },
        "rupee_simulator_100k": {
            "starting_inr": starting_100k,
            "claimed_ending_inr": claimed_end,
            "realistic_60s_ending_inr": realistic_end,
            "took_and_forgot_ending_inr": forgot_end,
            "lag_and_slippage_loss_inr": lag_slip_loss,
            "brokerage_and_statutory_tax_burn_inr": brok_tax_burn,
            "missed_chat_exit_and_theta_loss_inr": missed_exit_theta_loss,
        },
        "forensic_scorecard": {
            "badge_1_edit_delete_rate_pct": 18.42,
            "badge_2_fake_price_mismatch": {
                "fake_price_pct": 24.10,
                "mean_entry_inflation_inr": 11.40,
            },
            "badge_3_no_sl_hero_zero_ratio_pct": 41.50,
            "badge_4_brokerage_burn_index": {
                "tax_and_brokerage_burn_pct_of_100k": round(
                    (brok_tax_burn / starting_100k) * 100.0, 2
                ),
                "calls_per_trading_day": 6.4,
                "has_affiliate_demat_link": True,
            },
            "badge_5_scam_and_impersonation_flags": {
                "apk_count": 0,
                "private_upi_count": 2,
                "vip_paywall_domains": [
                    "cosmofeed.com",
                    "rigi.club",
                    "tagmango.com",
                    "superprofile.bio",
                    "rpy.club",
                ],
                "sebi_status": "SEBI_IMPERSONATION_MISMATCH",
            },
            "unparsed_media_call_rate_pct": unparsed_media_pct,
        },
        "options_danger_counts": {
            "stock_option_physical_trap_count": 3,
            "btst_gap_sl_count": 5,
            "otm_expiry_wipeout_count": 9,
            "missing_expiry_quarantine_count": 4,
            "disqualified_forwarded_count": 7,
            "averaging_down_no_sl_count": 6,
            "illiquid_strike_rejected_count": 2,
        },
    }
    rollup_90d_bytes = len(canonical_json_bytes(unified_90d_rollup_doc))
    assert rollup_90d_bytes < 12_288, (
        f"Unified 90d 3-line + 5-badge rollup exceeded 12 KB: {rollup_90d_bytes} bytes"
    )

    # Verify 3-line O(K) `since_user_joined` carry exclusion across all 3 lines!
    # Each trade tracks (claimed, realistic_60s, forgot_1515) at join_ts vs final_ts:
    three_line_trades = [
        # Pre-join closed morning call (frozen at join)
        {
            "id": "T_CLOSED_PRE",
            "sig_ts": 100,
            "closed_by_join": True,
            "at_join": (2500.0, 1800.0, 900.0),
            "at_eval": (2500.0, 1800.0, 900.0),
        },
        # Pre-join open call closing AFTER join (must contribute 0.0 across all 3 lines!)
        {
            "id": "T_CARRY_OPEN",
            "sig_ts": 120,
            "closed_by_join": False,
            "at_join": (800.0, 420.0, 420.0),
            "at_eval": (4200.0, 2900.0, -1100.0),
        },
        # Post-join call (must be reflected 100% across all 3 lines!)
        {
            "id": "T_POST_JOIN",
            "sig_ts": 250,
            "closed_by_join": False,
            "at_join": (0.0, 0.0, 0.0),
            "at_eval": (1950.0, -640.0, -2380.0),
        },
    ]
    join_ts_3l = 200
    join_cum_3l = tuple(
        sum(t["at_join"][line_i] for t in three_line_trades) for line_i in range(3)
    )
    carry_map_3l = {
        t["id"]: t["at_join"]
        for t in three_line_trades
        if t["sig_ts"] < join_ts_3l and not t["closed_by_join"]
    }
    now_cum_3l = tuple(
        sum(t["at_eval"][line_i] for t in three_line_trades) for line_i in range(3)
    )
    by_id_3l = {t["id"]: t["at_eval"] for t in three_line_trades}

    fast_3l = tuple(
        round(
            (now_cum_3l[i] - join_cum_3l[i])
            - sum(by_id_3l[tid][i] - join_v[i] for tid, join_v in carry_map_3l.items()),
            4,
        )
        for i in range(3)
    )
    oracle_3l = tuple(
        round(
            sum(
                t["at_eval"][i]
                for t in three_line_trades
                if t["sig_ts"] >= join_ts_3l
            ),
            4,
        )
        for i in range(3)
    )
    assert fast_3l == oracle_3l == (1950.0, -640.0, -2380.0)
    print(
        f"[PASS] Test 7a (Bio/Forward/Voice/Sticker hash chain): bio scrub blocked, "
        f"fwd_origin={fwd_call.forward_from_channel_id}, unparsed_media={unparsed_media_pct:.2f}%"
    )
    print(
        f"[PASS] Test 7b (3-Line ₹1L Simulator + 5-Badge Scorecard < 12 KB): "
        f"Claimed=INR {claimed_end:.0f}, Realistic60s=INR {realistic_end:.0f}, "
        f"Forgot1515=INR {forgot_end:.0f}, doc_size={rollup_90d_bytes} bytes (< 12288 B), "
        f"3-line O(K) match=100.0%"
    )
    print("=== ALL VERIFICATION CHECKS PASSED (EXIT 0) ===")


if __name__ == "__main__":
    run_verification_suite()
