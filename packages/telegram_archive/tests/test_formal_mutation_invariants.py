"""Formal mutation proofs and protocol boundary checks for TrueP&L Telegram archive."""

from __future__ import annotations

import hashlib
import pytest

from truepnl_contracts import assert_bns356_compliant
from truepnl_telegram import (
    ChannelDailyTip,
    DailyMerkleAnchor,
    FirestoreNativeAppendOnlyStore,
    LEAF_PREFIX,
    NODE_PREFIX,
    SimulatedThreeLineTrade,
    SqliteAppendOnlyStore,
    TamperVerificationError,
    ZeroDmFirewall,
    canonical_json_bytes,
    capture_3line_cohort_snapshot,
    classify_mtproto_media,
    configure_zero_dm_client,
    create_archive_store,
    evaluate_since_joined_3line_o_k,
    verify_channel_chain,
    verify_merkle_proof,
)


def test_formal_mutation_1_hash_chain_detects_every_field_tamper() -> None:
    store = SqliteAppendOnlyStore(":memory:")
    e1, _ = store.append_event(
        channel_id="tg_1987654321",
        telegram_msg_id=101,
        event_type="MESSAGE_CREATED",
        raw_text="BUY NIFTY 31MAR 24500 CE CMP 140 SL 115 TGT 148",
        telegram_date=1774932300,
        pts=10,
        noforwards=True,
        is_forwarded=False,
        media_type="NONE",
        server_ingested_at_ms=1774932300500,
    )
    e2, _ = store.append_event(
        channel_id="tg_1987654321",
        telegram_msg_id=102,
        event_type="MESSAGE_CREATED",
        raw_text=None,
        telegram_date=1774932360,
        pts=11,
        noforwards=True,
        is_forwarded=True,
        forward_date=1774931000,
        forward_from_channel_id="tg_1845120987",
        forward_from_msg_id=77,
        media_type="STICKER",
        sticker_emoji="🚀",
        server_ingested_at_ms=1774932360500,
    )
    head = store.verify_channel_integrity("tg_1987654321")

    # Mutate each security-critical field in memory and prove verify_channel_chain fails!
    mutations = [
        e2.model_copy(update={"is_forwarded": False}),
        e2.model_copy(update={"forward_from_msg_id": 78}),
        e2.model_copy(update={"media_type": "NONE"}),
        e2.model_copy(update={"sticker_emoji": "🎯"}),
        e2.model_copy(update={"noforwards": False}),
        e2.model_copy(update={"verification_tier": "HISTORICAL_BACKFILL_UNWITNESSED"}),
        e2.model_copy(update={"prev_event_hash": "f" * 64}),
    ]
    for mutated_e2 in mutations:
        with pytest.raises(TamperVerificationError):
            verify_channel_chain(
                [e1, mutated_e2],
                head.latest_seq_no,
                head.latest_event_hash,
                raise_on_error=True,
            )


def test_formal_mutation_2_rfc6962_second_preimage_domain_separation() -> None:
    assert LEAF_PREFIX == b"\x00"
    assert NODE_PREFIX == b"\x01"
    assert LEAF_PREFIX != NODE_PREFIX

    t1 = ChannelDailyTip("tg_1987654321", "2026-04-03", 10, "a" * 64)
    t2 = ChannelDailyTip("tg_1845120987", "2026-04-03", 8, "b" * 64)
    anchor = DailyMerkleAnchor("2026-04-03", [t1, t2])
    siblings = anchor.generate_proof("tg_1987654321")

    # Without 0x00 prefix on leaf, verification must fail
    unprefixed_leaf = hashlib.sha256(
        canonical_json_bytes(
            {
                "channel_id": t1.channel_id,
                "date_ist": t1.date_ist,
                "latest_event_hash": t1.latest_event_hash,
                "latest_seq_no": t1.latest_seq_no,
            }
        )
    ).hexdigest()
    assert unprefixed_leaf != t1.leaf_hash()

    # Mutated sibling hash raises TamperVerificationError
    bad_siblings = [siblings[0].model_copy(update={"hash_hex": "0" * 64})]
    with pytest.raises(TamperVerificationError):
        verify_merkle_proof(t1, bad_siblings, anchor.root_hash, raise_on_error=True)


def test_formal_mutation_3_prejoin_carry_leak_detected_immediately() -> None:
    pre_open = SimulatedThreeLineTrade(
        trade_id="trd_tg_1987654321_10_v1",
        signal_ts_ms=1_000,
        mtm_3line_timeline={1_000: (0.0, -40.0, -40.0), 5_000: (4000.0, 3200.0, 2100.0)},
    )
    post_join = SimulatedThreeLineTrade(
        trade_id="trd_tg_1987654321_11_v1",
        signal_ts_ms=3_000,
        mtm_3line_timeline={3_000: (0.0, -40.0, -40.0), 5_000: (800.0, -500.0, -900.0)},
    )
    all_trades = [pre_open, post_join]
    snap = capture_3line_cohort_snapshot(
        user_id="u1",
        channel_id="tg_1987654321",
        joined_at_ist="2026-03-15T11:42:00+05:30",
        joined_at_ms=2_000,
        all_trades=all_trades,
    )
    cum_now = (4800.0, 2700.0, 1200.0)
    exact = evaluate_since_joined_3line_o_k(
        channel_cum_3line_now=cum_now,
        link_record=snap,
        carry_trade_values_now={pre_open.trade_id: pre_open.value_3line_at(5_000)},
    )
    assert exact == (800.0, -500.0, -900.0)

    # Deliberately break pre_join_open_3line_by_trade (simulating naive subtraction bug):
    broken_snap = snap.model_copy(update={"pre_join_open_3line_by_trade": {}})
    leaked = evaluate_since_joined_3line_o_k(
        channel_cum_3line_now=cum_now,
        link_record=broken_snap,
        carry_trade_values_now={},
    )
    assert leaked != exact  # Proves carry map is load-bearing!


def test_noforwards_proof_masking_and_bns356_compliance() -> None:
    store = create_archive_store(env="local", sqlite_path=":memory:")
    evt_prot, _ = store.append_event(
        channel_id="tg_1987654321",
        telegram_msg_id=701,
        event_type="MESSAGE_CREATED",
        raw_text="VIP SECRET CALL BUY NIFTY 24500 CE",
        noforwards=True,
        server_ingested_at_ms=1774932300000,
    )
    proof_masked = evt_prot.to_proof_item(mask_noforwards=True)
    assert proof_masked.is_text_masked_for_noforwards is True
    assert "24500" not in (proof_masked.raw_text_or_masked or "")
    assert_bns356_compliant(proof_masked.raw_text_or_masked or "")

    evt_pub, _ = store.append_event(
        channel_id="tg_1845120987",
        telegram_msg_id=702,
        event_type="MESSAGE_CREATED",
        raw_text="PUBLIC CALL BUY NIFTY 24500 CE",
        noforwards=False,
        server_ingested_at_ms=1774932300000,
    )
    proof_pub = evt_pub.to_proof_item(mask_noforwards=True)
    assert proof_pub.is_text_masked_for_noforwards is False
    assert proof_pub.raw_text_or_masked == "PUBLIC CALL BUY NIFTY 24500 CE"

    cloud_store = create_archive_store(env="cloud")
    assert isinstance(cloud_store, FirestoreNativeAppendOnlyStore)


def test_mtproto_tl_object_firewall_and_media_classifier() -> None:
    class MockSession:
        save_entities: bool = True

    class MockClient:
        def __init__(self) -> None:
            self.session = MockSession()

    client = MockClient()
    configure_zero_dm_client(client)
    assert client.session.save_entities is False

    class PeerUser:
        user_id = 42

    class PeerChannel:
        channel_id = 1987654321

    class MsgWithUser:
        peer_id = PeerUser()

    class MsgWithChannel:
        peer_id = PeerChannel()

    class UpdateNewChannelMessage:
        def __init__(self, msg: object) -> None:
            self.message = msg

    fw = ZeroDmFirewall(allowed_channel_ids=["tg_1987654321"])
    assert fw.filter_raw_update(UpdateNewChannelMessage(MsgWithUser())).accepted is False
    assert fw.filter_raw_update(UpdateNewChannelMessage(MsgWithChannel())).accepted is True

    # Media classification across VOICE, VIDEO_NOTE, STICKER, PHOTO, POLL, WEB_PAGE
    assert classify_mtproto_media({"_": "MessageMediaPhoto"}) == ("PHOTO", None)
    assert classify_mtproto_media({"_": "MessageMediaPoll"}) == ("POLL", None)
    assert classify_mtproto_media({"_": "MessageMediaWebPage"}) == ("WEB_PAGE", None)
    assert classify_mtproto_media(
        {
            "_": "MessageMediaDocument",
            "document": {"attributes": [{"_": "DocumentAttributeAudio", "voice": True}]},
        }
    ) == ("VOICE", None)
    assert classify_mtproto_media(
        {
            "_": "MessageMediaDocument",
            "document": {
                "attributes": [{"_": "DocumentAttributeVideo", "round_message": True}]
            },
        }
    ) == ("VIDEO_NOTE", None)
    assert classify_mtproto_media(
        {
            "_": "MessageMediaDocument",
            "document": {"attributes": [{"_": "DocumentAttributeSticker", "alt": "🚀"}]},
        }
    ) == ("STICKER", "🚀")
