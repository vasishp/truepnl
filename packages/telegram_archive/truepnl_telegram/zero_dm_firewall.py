"""Socket-layer Zero-DM Firewall and per-channel MTProto pts state machine."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from truepnl_contracts import RawTelegramEvent, SanitizedChannelOption
from .normalizer import build_event_id, normalize_channel_id

ALLOWED_CHANNEL_UPDATE_TYPES: frozenset[str] = frozenset(
    {
        "UpdateNewChannelMessage",
        "UpdateEditChannelMessage",
        "UpdateDeleteChannelMessages",
        "updateNewChannelMessage",
        "updateEditChannelMessage",
        "updateDeleteChannelMessages",
    }
)

PRIVATE_USER_UPDATE_TYPES: frozenset[str] = frozenset(
    {
        "UpdateShortMessage",
        "UpdateUserStatus",
        "UpdateUserTyping",
        "UpdateUserName",
        "UpdateUserPhone",
        "UpdateReadHistoryInbox",
        "UpdateReadHistoryOutbox",
        "UpdateDeleteMessages",
    }
)

BASIC_CHAT_UPDATE_TYPES: frozenset[str] = frozenset(
    {
        "UpdateShortChatMessage",
        "UpdateChatParticipants",
        "UpdateChatParticipantAdd",
        "UpdateChatUserTyping",
    }
)

PtsTransitionKind = Literal[
    "in_order",
    "duplicate_replay",
    "gap_triggers_channel_diff",
    "diff_too_long_emits_audit_gap",
]


@dataclass(frozen=True)
class FilterDecision:
    accepted: bool
    reason: Literal[
        "accepted_channel_update",
        "dropped_peer_user",
        "dropped_peer_chat",
        "dropped_unallowed_channel",
        "dropped_non_channel_update",
    ]
    channel_id: str | None = None


@dataclass(frozen=True)
class PtsDecision:
    channel_id: str
    transition: PtsTransitionKind
    from_pts: int
    incoming_pts: int
    pts_count: int


def configure_zero_dm_client(client: Any) -> None:
    """Disable entity caching on a Telethon client session to block contact storage."""
    session = getattr(client, "session", None)
    if session is not None and hasattr(session, "save_entities"):
        session.save_entities = False


class ZeroDmFirewall:
    """Drops PeerUser and PeerChat updates at the raw update boundary prior to deserialization."""

    def __init__(self, allowed_channel_ids: Iterable[int | str] | None = None) -> None:
        self._allowed: set[str] | None = (
            {normalize_channel_id(cid) for cid in allowed_channel_ids}
            if allowed_channel_ids is not None
            else None
        )
        self.dropped_peer_user_count: int = 0
        self.dropped_peer_chat_count: int = 0
        self.dropped_unallowed_channel_count: int = 0
        self.dropped_other_count: int = 0
        self.accepted_channel_update_count: int = 0

    def allow_channel(self, channel_id: int | str) -> str:
        norm = normalize_channel_id(channel_id)
        if self._allowed is None:
            self._allowed = {norm}
        else:
            self._allowed.add(norm)
        return norm

    def revoke_channel(self, channel_id: int | str) -> None:
        norm = normalize_channel_id(channel_id)
        if self._allowed is not None:
            self._allowed.discard(norm)

    def filter_raw_update(self, raw_update: Any) -> FilterDecision:
        """Inspect only top-level constructor & peer header without touching message body."""
        if isinstance(raw_update, dict):
            ctor = str(raw_update.get("_", ""))
            peer_type = str(raw_update.get("peer_type", ""))
            raw_cid = raw_update.get("channel_id")
        else:
            ctor = type(raw_update).__name__
            peer_type = ""
            raw_cid = getattr(raw_update, "channel_id", None)
            if raw_cid is None:
                # Inspect message.peer_id header only if ctor is an allowed channel update
                if ctor in ALLOWED_CHANNEL_UPDATE_TYPES:
                    msg_hdr = getattr(raw_update, "message", None)
                    peer_id = getattr(msg_hdr, "peer_id", None)
                    peer_type = type(peer_id).__name__ if peer_id is not None else ""
                    raw_cid = getattr(peer_id, "channel_id", None)

        if peer_type == "PeerUser" or ctor in PRIVATE_USER_UPDATE_TYPES:
            self.dropped_peer_user_count += 1
            return FilterDecision(accepted=False, reason="dropped_peer_user")

        if peer_type == "PeerChat" or ctor in BASIC_CHAT_UPDATE_TYPES:
            self.dropped_peer_chat_count += 1
            return FilterDecision(accepted=False, reason="dropped_peer_chat")

        if ctor == "UpdateNewMessage":
            # Non-channel UpdateNewMessage is always 1-to-1 DM or basic group
            if isinstance(raw_update, dict) and "chat_id" in raw_update:
                self.dropped_peer_chat_count += 1
                return FilterDecision(accepted=False, reason="dropped_peer_chat")
            self.dropped_peer_user_count += 1
            return FilterDecision(accepted=False, reason="dropped_peer_user")

        if ctor not in ALLOWED_CHANNEL_UPDATE_TYPES or raw_cid is None:
            self.dropped_other_count += 1
            return FilterDecision(accepted=False, reason="dropped_non_channel_update")

        norm_cid = normalize_channel_id(raw_cid)
        if self._allowed is not None and norm_cid not in self._allowed:
            self.dropped_unallowed_channel_count += 1
            return FilterDecision(
                accepted=False,
                reason="dropped_unallowed_channel",
                channel_id=norm_cid,
            )

        self.accepted_channel_update_count += 1
        return FilterDecision(
            accepted=True,
            reason="accepted_channel_update",
            channel_id=norm_cid,
        )

    @staticmethod
    def sanitize_dialogs(raw_dialogs: Iterable[Any]) -> list[SanitizedChannelOption]:
        """Strip PeerUser and PeerChat dialogs in memory, returning only PeerChannel options."""
        sanitized: list[SanitizedChannelOption] = []
        seen: set[str] = set()
        for item in raw_dialogs:
            if isinstance(item, dict):
                peer_type = str(item.get("peer_type", ""))
                is_channel = peer_type == "PeerChannel" or bool(item.get("is_channel"))
                raw_id = item.get("id") or item.get("channel_id")
                title = str(item.get("title") or "").strip()
                username = item.get("username") or item.get("handle")
                noforwards = bool(item.get("noforwards", False))
            else:
                entity = getattr(item, "entity", item)
                e_cls = type(entity).__name__
                is_channel = bool(getattr(item, "is_channel", False)) or e_cls == "Channel"
                raw_id = getattr(entity, "id", None)
                title = str(getattr(entity, "title", "") or "").strip()
                username = getattr(entity, "username", None)
                noforwards = bool(getattr(entity, "noforwards", False))

            if not is_channel or raw_id is None or not title:
                continue
            norm_cid = normalize_channel_id(raw_id)
            if norm_cid in seen:
                continue
            seen.add(norm_cid)
            clean_handle: str | None = None
            if isinstance(username, str) and username.strip():
                u = username.strip().lstrip("@")
                clean_handle = f"@{u}"
            sanitized.append(
                SanitizedChannelOption(
                    channel_id=norm_cid,
                    title=title,
                    handle=clean_handle,
                    noforwards=noforwards,
                )
            )
        return sanitized


class PtsStateMachine:
    """Deterministic per-channel MTProto pts sequence evaluator and gap detector."""

    def __init__(self) -> None:
        self._local_pts: dict[str, int] = {}

    def initialize_channel_pts(self, channel_id: int | str, initial_pts: int) -> None:
        if initial_pts < 0:
            raise ValueError(f"initial_pts must be >= 0, got {initial_pts}")
        self._local_pts[normalize_channel_id(channel_id)] = int(initial_pts)

    def get_local_pts(self, channel_id: int | str) -> int | None:
        return self._local_pts.get(normalize_channel_id(channel_id))

    def evaluate_pts(
        self, channel_id: int | str, incoming_pts: int, pts_count: int = 1
    ) -> PtsDecision:
        norm_cid = normalize_channel_id(channel_id)
        if incoming_pts <= 0 or pts_count < 0:
            raise ValueError(
                f"Invalid pts frame: incoming_pts={incoming_pts}, pts_count={pts_count}"
            )
        current = self._local_pts.get(norm_cid)
        if current is None:
            self._local_pts[norm_cid] = incoming_pts
            return PtsDecision(
                channel_id=norm_cid,
                transition="in_order",
                from_pts=incoming_pts - pts_count,
                incoming_pts=incoming_pts,
                pts_count=pts_count,
            )

        expected = current + pts_count
        if expected == incoming_pts:
            self._local_pts[norm_cid] = incoming_pts
            return PtsDecision(
                channel_id=norm_cid,
                transition="in_order",
                from_pts=current,
                incoming_pts=incoming_pts,
                pts_count=pts_count,
            )
        if expected > incoming_pts:
            return PtsDecision(
                channel_id=norm_cid,
                transition="duplicate_replay",
                from_pts=current,
                incoming_pts=incoming_pts,
                pts_count=pts_count,
            )
        return PtsDecision(
            channel_id=norm_cid,
            transition="gap_triggers_channel_diff",
            from_pts=current,
            incoming_pts=incoming_pts,
            pts_count=pts_count,
        )

    def handle_channel_difference_too_long(
        self,
        channel_id: int | str,
        *,
        new_pts: int,
        observed_at_ist: str,
        observed_at_ms: int,
        missing_deleted_msg_ids: Sequence[int] = (),
        noforwards: bool = False,
    ) -> tuple[PtsDecision, list[RawTelegramEvent]]:
        """Emit explicit 0_AUDIT_GAP_DETECTED_{new_pts} plus probed MESSAGE_DELETED tombstones."""
        norm_cid = normalize_channel_id(channel_id)
        prev_pts = self._local_pts.get(norm_cid, 0)
        self._local_pts[norm_cid] = int(new_pts)

        decision = PtsDecision(
            channel_id=norm_cid,
            transition="diff_too_long_emits_audit_gap",
            from_pts=prev_pts,
            incoming_pts=new_pts,
            pts_count=max(0, new_pts - prev_pts),
        )
        events: list[RawTelegramEvent] = [
            RawTelegramEvent(
                channel_id=norm_cid,
                event_id=build_event_id(0, "AUDIT_GAP_DETECTED", pts=new_pts),
                telegram_msg_id=0,
                event_type="AUDIT_GAP_DETECTED",
                server_ingested_at_ist=observed_at_ist,
                server_ingested_at_ms=observed_at_ms,
                pts=new_pts,
                verification_tier="GAP_RECOVERED_BACKFILL",
                ingestion_tier="TIER_C_SCOPED_VIP_MTPROTO",
                noforwards=noforwards,
                raw_text=f"MTProto channelDifferenceTooLong gap from pts={prev_pts} to pts={new_pts}",
            )
        ]
        for msg_id in missing_deleted_msg_ids:
            events.append(
                RawTelegramEvent(
                    channel_id=norm_cid,
                    event_id=build_event_id(int(msg_id), "MESSAGE_DELETED"),
                    telegram_msg_id=int(msg_id),
                    event_type="MESSAGE_DELETED",
                    server_ingested_at_ist=observed_at_ist,
                    server_ingested_at_ms=observed_at_ms,
                    pts=None,
                    verification_tier="GAP_RECOVERED_BACKFILL",
                    ingestion_tier="TIER_C_SCOPED_VIP_MTPROTO",
                    noforwards=noforwards,
                )
            )
        return decision, events
