"""RFC 6962 domain-separated Merkle WORM anchors, chain verifier, and <= 12 KiB compact rollups."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
import hashlib
from typing import Any

from truepnl_contracts import GENESIS_HASH, MerkleSiblingItem
from .normalizer import (
    ArchivedMessageEvent,
    canonical_json_bytes,
    compute_event_sha256,
    normalize_channel_id,
)

LEAF_PREFIX: bytes = b"\x00"
NODE_PREFIX: bytes = b"\x01"
MAX_ROLLUP_BYTES: int = 12_288


class TamperVerificationError(ValueError):
    """Raised whenever SHA-256 hash-chain continuity or Merkle WORM verification fails."""


def verify_channel_chain(
    events: Sequence[ArchivedMessageEvent],
    expected_latest_seq_no: int,
    expected_latest_hash: str,
    *,
    raise_on_error: bool = False,
) -> tuple[bool, str]:
    """Verify contiguous sequence numbers, previous-hash links, and SHA-256 digests."""
    expected_prev = GENESIS_HASH
    for idx, evt in enumerate(events, start=1):
        if evt.seq_no != idx:
            msg = f"Sequence gap at position {idx}: found seq_no={evt.seq_no}"
            if raise_on_error:
                raise TamperVerificationError(msg)
            return False, msg
        if evt.prev_event_hash != expected_prev:
            msg = (
                f"Broken prev_event_hash at seq_no={evt.seq_no}: "
                f"expected {expected_prev[:12]}..., got {evt.prev_event_hash[:12]}..."
            )
            if raise_on_error:
                raise TamperVerificationError(msg)
            return False, msg
        recomputed = compute_event_sha256(evt.canonical_body())
        if recomputed != evt.event_sha256:
            msg = (
                f"Content SHA-256 mismatch at seq_no={evt.seq_no}: "
                f"stored {evt.event_sha256[:12]}..., recomputed {recomputed[:12]}..."
            )
            if raise_on_error:
                raise TamperVerificationError(msg)
            return False, msg
        expected_prev = evt.event_sha256

    if len(events) != expected_latest_seq_no:
        msg = f"Event count {len(events)} != expected_latest_seq_no {expected_latest_seq_no}"
        if raise_on_error:
            raise TamperVerificationError(msg)
        return False, msg
    if expected_prev != expected_latest_hash:
        msg = (
            f"Head hash mismatch: tail {expected_prev[:12]}... != "
            f"expected {expected_latest_hash[:12]}..."
        )
        if raise_on_error:
            raise TamperVerificationError(msg)
        return False, msg
    return True, "OK"


@dataclass(frozen=True)
class ChannelDailyTip:
    """Sorted channel leaf tip anchored into the daily RFC 6962 WORM Merkle tree."""

    channel_id: str
    date_ist: str
    latest_seq_no: int
    latest_event_hash: str

    def leaf_hash(self) -> str:
        payload = {
            "channel_id": normalize_channel_id(self.channel_id),
            "date_ist": self.date_ist,
            "latest_event_hash": self.latest_event_hash,
            "latest_seq_no": int(self.latest_seq_no),
        }
        return hashlib.sha256(LEAF_PREFIX + canonical_json_bytes(payload)).hexdigest()


def hash_internal_node(left_hex: str, right_hex: str) -> str:
    """RFC 6962 0x01-prefixed internal Merkle node hash preventing tree-splicing."""
    return hashlib.sha256(
        NODE_PREFIX + bytes.fromhex(left_hex) + bytes.fromhex(right_hex)
    ).hexdigest()


class DailyMerkleAnchor:
    """RFC 6962 domain-separated Merkle tree over sorted channel daily tips."""

    def __init__(self, date_ist: str, tips: Sequence[ChannelDailyTip]) -> None:
        if not tips:
            raise ValueError("Merkle tree requires at least one channel tip")
        self.date_ist = date_ist
        self.sorted_tips = sorted(
            (
                ChannelDailyTip(
                    channel_id=normalize_channel_id(t.channel_id),
                    date_ist=t.date_ist,
                    latest_seq_no=t.latest_seq_no,
                    latest_event_hash=t.latest_event_hash,
                )
                for t in tips
            ),
            key=lambda t: t.channel_id,
        )
        self.index_by_channel = {
            tip.channel_id: idx for idx, tip in enumerate(self.sorted_tips)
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
        self.root_hash: str = self.levels[-1][0]

    def generate_proof(self, channel_id: int | str) -> list[MerkleSiblingItem]:
        """Generate O(log C) inclusion proof matching TradeTamperAndCostProof.merkle_siblings."""
        norm_cid = normalize_channel_id(channel_id)
        if norm_cid not in self.index_by_channel:
            raise KeyError(f"Channel {norm_cid} not present in Merkle anchor {self.date_ist}")
        idx = self.index_by_channel[norm_cid]
        proof: list[MerkleSiblingItem] = []
        for level in self.levels[:-1]:
            if idx % 2 == 0:
                if idx + 1 < len(level):
                    proof.append(MerkleSiblingItem(position="RIGHT", hash_hex=level[idx + 1]))
            else:
                proof.append(MerkleSiblingItem(position="LEFT", hash_hex=level[idx - 1]))
            idx //= 2
        return proof


def verify_merkle_proof(
    tip: ChannelDailyTip,
    siblings: Sequence[MerkleSiblingItem],
    anchored_root_hash: str,
    *,
    raise_on_error: bool = False,
) -> bool:
    """Verify a channel tip against the WORM-anchored daily Merkle root."""
    acc = tip.leaf_hash()
    for step in siblings:
        if step.position == "RIGHT":
            acc = hash_internal_node(acc, step.hash_hex)
        elif step.position == "LEFT":
            acc = hash_internal_node(step.hash_hex, acc)
        else:
            raise ValueError(f"Invalid sibling position: {step.position}")
    valid = acc == anchored_root_hash
    if not valid and raise_on_error:
        raise TamperVerificationError(
            f"Merkle WORM verification failed for {tip.channel_id} on {tip.date_ist}: "
            f"computed root {acc[:16]}... != anchored root {anchored_root_hash[:16]}..."
        )
    return valid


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
    """Single-document compact rollup index with O(log D) segment-tree drawdown queries."""

    def __init__(
        self,
        base_capital_inr: float,
        daily_deltas: Sequence[DailyLedgerDelta],
    ) -> None:
        self.base_capital_inr = float(base_capital_inr)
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
            self.cum_gross_pnl[i] = round(self.cum_gross_pnl[i - 1] + d.gross_pnl_inr, 4)
            self.cum_costs[i] = round(self.cum_costs[i - 1] + d.costs_inr, 4)
            self.cum_net_pnl[i] = round(self.cum_net_pnl[i - 1] + net, 4)
            self.daily_peak_open_cap[i] = round(d.daily_peak_open_cap_inr, 4)
            self.cum_trades[i] = self.cum_trades[i - 1] + d.trades_closed
            self.cum_wins[i] = self.cum_wins[i - 1] + d.winning_trades

        n_pts = self.num_days + 1
        self.suffix_min_cum_pnl = [0.0] * n_pts
        self.suffix_mdd_inr = [0.0] * n_pts
        self.suffix_min_cum_pnl[n_pts - 1] = self.cum_net_pnl[n_pts - 1]
        for idx in range(n_pts - 2, -1, -1):
            self.suffix_min_cum_pnl[idx] = min(
                self.cum_net_pnl[idx], self.suffix_min_cum_pnl[idx + 1]
            )
            drop = self.cum_net_pnl[idx] - self.suffix_min_cum_pnl[idx]
            self.suffix_mdd_inr[idx] = round(
                max(drop, self.suffix_mdd_inr[idx + 1]), 4
            )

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


def serialize_rollup_compact(rollup_payload: dict[str, Any]) -> bytes:
    """Serialize compact 3-line + 5-badge rollup and enforce <= 12,288 bytes (12 KiB)."""
    encoded = canonical_json_bytes(rollup_payload)
    if len(encoded) > MAX_ROLLUP_BYTES:
        raise ValueError(
            f"Serialized rollup size {len(encoded)} bytes exceeds budget {MAX_ROLLUP_BYTES} bytes"
        )
    return encoded
