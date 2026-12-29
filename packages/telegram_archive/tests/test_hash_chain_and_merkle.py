"""TDD & formal tamper verification tests for SHA-256 hash chain, bio scrubs, and RFC 6962 Merkle WORM."""

from __future__ import annotations

import hashlib
import math
from pathlib import Path
import sqlite3
import unicodedata
import pytest

from truepnl_contracts import load_seed_channel_bundles
from truepnl_telegram import (
    ChannelDailyTip,
    DailyMerkleAnchor,
    FirestoreNativeAppendOnlyStore,
    SqliteAppendOnlyStore,
    TamperVerificationError,
    verify_merkle_proof,
)


def test_sqlite_append_only_chain_idempotency_and_seed_bundles(tmp_path: Path) -> None:
    db_path = tmp_path / "archive.sqlite"
    store = SqliteAppendOnlyStore(db_path)

    nfd_call = unicodedata.normalize(
        "NFD", "BUY NIFTY 24500 CE @ ₹120 SL ₹95 TGT ₹170 रॉकेट कॉल"
    )
    nfc_call = unicodedata.normalize(
        "NFC", "BUY NIFTY 24500 CE @ ₹120 SL ₹95 TGT ₹170 रॉकेट कॉल"
    )

    e1, created1 = store.append_event(
        channel_id=-1001987654321,
        telegram_msg_id=1001,
        event_type="MESSAGE_CREATED",
        raw_text=nfd_call,
        telegram_date=1740023710,
        pts=1040,
        noforwards=True,
        grouped_id="98765432101234567",
        server_ingested_at_ms=1740023710420,
    )
    e1_dup, created1_dup = store.append_event(
        channel_id="tg_1987654321",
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

    store.append_event(
        channel_id="tg_1987654321",
        telegram_msg_id=1002,
        event_type="MESSAGE_CREATED",
        raw_text="BUY BANKNIFTY 51200 PE @ ₹310 SL ₹260 TGT ₹420",
        telegram_date=1740025100,
        pts=1041,
        reply_to_msg_id=1001,
        noforwards=True,
        server_ingested_at_ms=1740025100315,
    )
    e_edit, _ = store.append_event(
        channel_id="tg_1987654321",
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

    del1, del_new1 = store.append_event(
        channel_id="tg_1987654321",
        telegram_msg_id=1002,
        event_type="MESSAGE_DELETED",
        pts=1043,
        server_ingested_at_ms=1740028000112,
    )
    _, del_new2 = store.append_event(
        channel_id="tg_1987654321",
        telegram_msg_id=1002,
        event_type="MESSAGE_DELETED",
        pts=1043,
        server_ingested_at_ms=1740028003890,
    )
    assert del_new1 is True and del_new2 is False
    assert del1.event_id == "1002_MESSAGE_DELETED_0"

    gap_evt, gap_new = store.append_event(
        channel_id="tg_1987654321",
        telegram_msg_id=0,
        event_type="AUDIT_GAP_DETECTED",
        pts=1085,
        verification_tier="GAP_RECOVERED_BACKFILL",
        server_ingested_at_ms=1740031000000,
    )
    assert gap_new is True and gap_evt.event_id == "0_AUDIT_GAP_DETECTED_1085"

    head = store.verify_channel_integrity("tg_1987654321")
    assert head.latest_seq_no == 5
    assert head.has_stream_gap_warning is True


def test_adversarial_db_mutation_and_deletion_raise_tamper_error(tmp_path: Path) -> None:
    db_path = tmp_path / "tamper.sqlite"
    store = SqliteAppendOnlyStore(db_path)
    store.append_event(
        channel_id="tg_1987654321",
        telegram_msg_id=1001,
        event_type="MESSAGE_CREATED",
        raw_text="BUY NIFTY 24500 CE @ 120 SL 95 TGT 170",
        telegram_date=1740023710,
        pts=1040,
        server_ingested_at_ms=1740023710420,
    )
    store.append_event(
        channel_id="tg_1987654321",
        telegram_msg_id=1002,
        event_type="MESSAGE_CREATED",
        raw_text="BUY BANKNIFTY 51200 PE @ 310 SL 260 TGT 420",
        telegram_date=1740025100,
        pts=1041,
        server_ingested_at_ms=1740025100315,
    )
    store.append_event(
        channel_id="tg_1987654321",
        telegram_msg_id=1003,
        event_type="MESSAGE_CREATED",
        raw_text="EXIT ALL AT 255",
        telegram_date=1740026000,
        pts=1042,
        server_ingested_at_ms=1740026000000,
    )

    # Test 3a: Mutate 1 character of raw_text in seq_no=2 directly in SQLite
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "UPDATE message_events SET raw_text = ? WHERE channel_id = ? AND seq_no = 2",
            ("BUY BANKNIFTY 51200 PE @ 210 SL 260 TGT 420", "tg_1987654321"),
        )
        conn.commit()

    with pytest.raises(TamperVerificationError, match="SHA-256 mismatch"):
        store.verify_channel_integrity("tg_1987654321")

    # Restore text, then Test 3b: Delete losing seq_no=2 row directly in SQLite
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "DELETE FROM message_events WHERE channel_id = ? AND seq_no = 2",
            ("tg_1987654321",),
        )
        conn.commit()

    with pytest.raises(TamperVerificationError, match="Sequence gap"):
        store.verify_channel_integrity("tg_1987654321")


def test_rfc6962_merkle_worm_and_rogue_admin_chain_rewrite() -> None:
    primary_store = SqliteAppendOnlyStore(":memory:")
    for cid_num in range(1987654321, 1987654326):
        primary_store.append_event(
            channel_id=cid_num,
            telegram_msg_id=500,
            event_type="MESSAGE_CREATED",
            raw_text="BUY NIFTY 24500 CE @ 120 SL 95 TGT 170",
            telegram_date=1740023710,
            pts=101,
            server_ingested_at_ms=1740023710420,
        )
    primary_store.append_event(
        channel_id="tg_1987654321",
        telegram_msg_id=501,
        event_type="MESSAGE_CREATED",
        raw_text="LOSING TRADE SL HIT -5000",
        telegram_date=1740025000,
        pts=102,
        server_ingested_at_ms=1740025000000,
    )

    tips = [
        ChannelDailyTip(
            channel_id=h.channel_id,
            date_ist="2026-02-20",
            latest_seq_no=h.latest_seq_no,
            latest_event_hash=h.latest_event_hash,
        )
        for h in primary_store.list_channels()
    ]
    assert len(tips) == 5  # Odd count tests lone-node promotion
    anchor = DailyMerkleAnchor("2026-02-20", tips)
    primary_store.save_daily_merkle_anchor("2026-02-20", anchor)

    for tip in tips:
        siblings = anchor.generate_proof(tip.channel_id)
        assert len(siblings) <= math.ceil(math.log2(len(tips)))
        assert all(s.position in ("LEFT", "RIGHT") for s in siblings)
        assert verify_merkle_proof(tip, siblings, anchor.root_hash) is True

    # Test 3c: Rogue Admin purges losing msg 501 and recomputes a locally valid 1-event chain
    rogue_store = SqliteAppendOnlyStore(":memory:")
    rogue_store.append_event(
        channel_id="tg_1987654321",
        telegram_msg_id=500,
        event_type="MESSAGE_CREATED",
        raw_text="BUY NIFTY 24500 CE @ 120 SL 95 TGT 170",
        telegram_date=1740023710,
        pts=101,
        server_ingested_at_ms=1740023710420,
    )
    rogue_head = rogue_store.verify_channel_integrity("tg_1987654321")
    assert rogue_head.latest_seq_no == 1  # Locally valid!

    # Copy WORM anchor from locked GCS bucket into rogue store check: must fail!
    rogue_store.save_daily_merkle_anchor("2026-02-20", anchor)
    with pytest.raises(TamperVerificationError, match="Merkle"):
        rogue_store.verify_against_merkle_anchor("tg_1987654321", "2026-02-20")


def test_bio_6h_idempotency_forward_chaining_media_and_bio_scrub_detection(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "bio.sqlite"
    store = SqliteAppendOnlyStore(db_path)
    bio_v1_text = (
        "SEBI Reg: INH000099999 | VIP ₹4999 UPI: tipster@okaxis | "
        "https://cosmofeed.com/vp/foking"
    )
    b1, c1 = store.append_event(
        channel_id=-1001555666777,
        telegram_msg_id=0,
        event_type="CHANNEL_BIO_UPDATED",
        observed_utc_sec=1740010000,
        raw_text=bio_v1_text,
        server_ingested_at_ms=1740010000100,
    )
    b1_retry, c1_retry = store.append_event(
        channel_id="tg_1555666777",
        telegram_msg_id=0,
        event_type="CHANNEL_BIO_UPDATED",
        observed_utc_sec=1740010002,
        raw_text=bio_v1_text,
        server_ingested_at_ms=1740010002350,
    )
    slot = 1740010000 // 21600
    p12 = hashlib.sha256(bio_v1_text.encode("utf-8")).hexdigest()[:12]
    assert c1 is True and c1_retry is False
    assert b1.event_id == b1_retry.event_id == f"0_CHANNEL_BIO_UPDATED_{slot}_{p12}"

    fwd_evt, _ = store.append_event(
        channel_id="tg_1555666777",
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
    assert fwd_evt.forward_from_channel_id == "tg_9988776655"
    assert fwd_evt.forward_from_msg_id == 8804

    store.append_event(
        channel_id="tg_1555666777",
        telegram_msg_id=202,
        event_type="MESSAGE_CREATED",
        raw_text=None,
        telegram_date=1740021600,
        pts=502,
        media_type="VOICE",
        media_sha256="a1b2c3d4" * 8,
        server_ingested_at_ms=1740021600300,
    )
    store.append_event(
        channel_id="tg_1555666777",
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
    b2, c2 = store.append_event(
        channel_id="tg_1555666777",
        telegram_msg_id=0,
        event_type="CHANNEL_BIO_UPDATED",
        observed_utc_sec=1740010500,
        raw_text="Purely educational nifty chart discussion. Not SEBI registered.",
        server_ingested_at_ms=1740010500100,
    )
    assert c2 is True and b2.event_id != b1.event_id
    store.verify_channel_integrity("tg_1555666777")

    # Scrub 1 char of fake SEBI reg in seq_no=1 -> must raise TamperVerificationError!
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "UPDATE message_events SET raw_text = ? WHERE channel_id = ? AND seq_no = 1",
            (bio_v1_text.replace("INH000099999", "INH000099998"), "tg_1555666777"),
        )
        conn.commit()
    with pytest.raises(TamperVerificationError):
        store.verify_channel_integrity("tg_1555666777")


def test_firestore_native_adapter_parity_with_seed_channels() -> None:
    fs_store = FirestoreNativeAppendOnlyStore()
    bundles = load_seed_channel_bundles()
    for cid, bundle in bundles.items():
        fs_store.upsert_channel_metadata(
            channel_id=cid,
            title=bundle.title,
            handle=bundle.handle,
            noforwards_default=bundle.noforwards_default,
        )
        for raw_evt in bundle.events:
            _, created = fs_store.append_raw_event(raw_evt)
            assert created is True
            _, dup = fs_store.append_raw_event(raw_evt)
            assert dup is False
        head = fs_store.verify_channel_integrity(cid)
        assert head.latest_seq_no == len(bundle.events)
