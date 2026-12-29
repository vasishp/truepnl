"""TDD tests for channel/event normalization, Zero-DM Firewall, and pts state machine."""

from __future__ import annotations

import unicodedata
import pytest

from truepnl_telegram import (
    PtsStateMachine,
    ZeroDmFirewall,
    build_event_id,
    compute_six_hour_slot,
    normalize_channel_id,
    normalize_text_nfc,
)


def test_normalize_channel_id_variants() -> None:
    assert normalize_channel_id(-1001987654321) == "tg_1987654321"
    assert normalize_channel_id("-1001987654321") == "tg_1987654321"
    assert normalize_channel_id(1987654321) == "tg_1987654321"
    assert normalize_channel_id("tg_1987654321") == "tg_1987654321"

    with pytest.raises(ValueError):
        normalize_channel_id(0)
    with pytest.raises(ValueError):
        normalize_channel_id(-555)


def test_deterministic_build_event_id_all_5_types() -> None:
    assert build_event_id(1001, "MESSAGE_CREATED") == "1001_MESSAGE_CREATED_0"
    assert (
        build_event_id(1002, "MESSAGE_EDITED", telegram_edit_date=1740027400)
        == "1002_MESSAGE_EDITED_1740027400"
    )
    assert build_event_id(1002, "MESSAGE_DELETED") == "1002_MESSAGE_DELETED_0"
    assert (
        build_event_id(0, "AUDIT_GAP_DETECTED", pts=1085)
        == "0_AUDIT_GAP_DETECTED_1085"
    )

    bio = "SEBI Reg: INH000099999 | VIP UPI: tipster@okaxis"
    slot = compute_six_hour_slot(1740010000)
    assert slot == 1740010000 // 21600
    bio_id_1 = build_event_id(
        0, "CHANNEL_BIO_UPDATED", observed_utc_sec=1740010000, raw_text=bio
    )
    bio_id_2 = build_event_id(
        0, "CHANNEL_BIO_UPDATED", observed_utc_sec=1740010002, raw_text=bio
    )
    assert bio_id_1 == bio_id_2
    assert bio_id_1.startswith(f"0_CHANNEL_BIO_UPDATED_{slot}_")
    assert len(bio_id_1.split("_")[-1]) == 12


def test_nfc_normalization_hinglish_rupee() -> None:
    nfd = "BUY NIFTY 24500 CE @ ₹120 SL ₹95 TGT ₹170 cafe\u0301 रॉकेट कॉल"
    nfc = "BUY NIFTY 24500 CE @ ₹120 SL ₹95 TGT ₹170 caf\u00e9 रॉकेट कॉल"
    assert nfd != nfc
    assert normalize_text_nfc(nfd) == normalize_text_nfc(nfc) == nfc


def test_zero_dm_firewall_drops_peer_user_and_peer_chat_before_deserialization() -> None:
    firewall = ZeroDmFirewall(allowed_channel_ids={"tg_1987654321"})

    class ExplodingPayload:
        @property
        def message_text(self) -> str:
            raise AssertionError("Private DM payload must never be deserialized!")

    dm_update = {
        "_": "UpdateNewMessage",
        "peer_type": "PeerUser",
        "user_id": 99887766,
        "lazy_body": ExplodingPayload(),
    }
    group_update = {
        "_": "UpdateNewMessage",
        "peer_type": "PeerChat",
        "chat_id": 445566,
        "lazy_body": ExplodingPayload(),
    }
    short_dm = {"_": "UpdateShortMessage", "user_id": 123456}
    unallowed_channel = {
        "_": "UpdateNewChannelMessage",
        "peer_type": "PeerChannel",
        "channel_id": 1845120987,
    }
    allowed_channel = {
        "_": "UpdateNewChannelMessage",
        "peer_type": "PeerChannel",
        "channel_id": -1001987654321,
    }
    allowed_delete = {
        "_": "UpdateDeleteChannelMessages",
        "channel_id": 1987654321,
        "messages": [1002],
        "pts": 1043,
        "pts_count": 1,
    }

    assert firewall.filter_raw_update(dm_update).accepted is False
    assert firewall.filter_raw_update(group_update).accepted is False
    assert firewall.filter_raw_update(short_dm).accepted is False
    assert firewall.filter_raw_update(unallowed_channel).accepted is False

    ok_new = firewall.filter_raw_update(allowed_channel)
    assert ok_new.accepted is True
    assert ok_new.channel_id == "tg_1987654321"

    ok_del = firewall.filter_raw_update(allowed_delete)
    assert ok_del.accepted is True
    assert ok_del.channel_id == "tg_1987654321"

    assert firewall.dropped_peer_user_count == 2
    assert firewall.dropped_peer_chat_count == 1
    assert firewall.dropped_unallowed_channel_count == 1
    assert firewall.accepted_channel_update_count == 2


def test_zero_dm_firewall_sanitize_dialogs_strips_users_and_chats() -> None:
    raw_dialogs = [
        {"peer_type": "PeerUser", "id": 111222, "title": "Mom Private DM"},
        {"peer_type": "PeerChat", "id": 333444, "title": "Family Basic Group"},
        {
            "peer_type": "PeerChannel",
            "id": -1001987654321,
            "title": "Nifty Jackpot King VIP",
            "username": "nifty_jackpot_king_vip",
            "noforwards": True,
        },
        {
            "peer_type": "PeerChannel",
            "id": 1845120987,
            "title": "Alpha Quant Index Desk",
            "username": None,
            "noforwards": False,
        },
    ]
    sanitized = ZeroDmFirewall.sanitize_dialogs(raw_dialogs)
    assert len(sanitized) == 2
    assert sanitized[0].channel_id == "tg_1987654321"
    assert sanitized[0].handle == "@nifty_jackpot_king_vip"
    assert sanitized[0].noforwards is True
    assert sanitized[1].channel_id == "tg_1845120987"
    assert sanitized[1].handle is None


def test_pts_state_machine_transitions_and_audit_gap() -> None:
    sm = PtsStateMachine()
    cid = "tg_1987654321"

    # Initial seed pts = 100
    sm.initialize_channel_pts(cid, 100)

    # 1. in_order: 100 + 1 == 101
    d1 = sm.evaluate_pts(cid, incoming_pts=101, pts_count=1)
    assert d1.transition == "in_order"
    assert sm.get_local_pts(cid) == 101

    # 2. duplicate_replay: incoming 101 when local_pts is already 101
    d2 = sm.evaluate_pts(cid, incoming_pts=101, pts_count=1)
    assert d2.transition == "duplicate_replay"
    assert sm.get_local_pts(cid) == 101

    # 3. gap_triggers_channel_diff: local_pts=101, incoming=105, count=1
    d3 = sm.evaluate_pts(cid, incoming_pts=105, pts_count=1)
    assert d3.transition == "gap_triggers_channel_diff"
    assert d3.from_pts == 101
    assert d3.incoming_pts == 105

    # 4. diff_too_long_emits_audit_gap
    d4, gap_events = sm.handle_channel_difference_too_long(
        cid,
        new_pts=1085,
        observed_at_ist="2026-02-20T14:10:00+05:30",
        observed_at_ms=1740031000000,
        missing_deleted_msg_ids=[1002],
    )
    assert d4.transition == "diff_too_long_emits_audit_gap"
    assert sm.get_local_pts(cid) == 1085
    assert [e.event_id for e in gap_events] == [
        "0_AUDIT_GAP_DETECTED_1085",
        "1002_MESSAGE_DELETED_0",
    ]
    assert gap_events[1].verification_tier == "GAP_RECOVERED_BACKFILL"
