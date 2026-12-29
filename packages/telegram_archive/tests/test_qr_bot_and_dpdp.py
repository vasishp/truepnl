"""TDD tests for QR coordinator statechart, KMS envelope, 16-shard leases, DPDP unlink, and BotOriginParser."""

from __future__ import annotations

import pytest

from truepnl_contracts import validate_qr_session_status
from truepnl_telegram import (
    BotOriginParser,
    CloudKmsEnvelope,
    LocalTestKmsEnvelope,
    QrAuthCoordinator,
    ShardLeaseManager,
    SqliteAppendOnlyStore,
    StaleFencingTokenError,
    WebhookAuthError,
)


def test_local_and_cloud_kms_aes256_gcm_envelope_roundtrip() -> None:
    local_kms = LocalTestKmsEnvelope()
    secret_session = "1BVtsOHwBu0_mock_telethon_string_session_payload_xyz"
    bundle = local_kms.encrypt_session(
        user_id="usr_1",
        plaintext_session=secret_session,
        assigned_shard_id=7,
    )
    assert bundle.ciphertext_b64 != secret_session
    assert bundle.assigned_shard_id == 7
    decrypted = local_kms.decrypt_session(user_id="usr_1", bundle=bundle)
    assert decrypted == secret_session

    # Wrong user_id AAD must fail AES-GCM authentication tag verification!
    with pytest.raises(Exception):
        local_kms.decrypt_session(user_id="usr_attacker", bundle=bundle)

    # CloudKmsEnvelope with injected mock KMS client
    class MockGcpKmsClient:
        def encrypt(self, *, request: dict[str, object]) -> object:
            pt = request["plaintext"]
            assert isinstance(pt, bytes)

            class Resp:
                ciphertext = b"KMSWRAP:" + pt[::-1]
                name = str(request["name"]) + "/cryptoKeyVersions/1"

            return Resp()

        def decrypt(self, *, request: dict[str, object]) -> object:
            ct = request["ciphertext"]
            assert isinstance(ct, bytes) and ct.startswith(b"KMSWRAP:")

            class Resp:
                plaintext = ct[len(b"KMSWRAP:") :][::-1]

            return Resp()

    cloud_kms = CloudKmsEnvelope(
        key_resource_name="projects/truepnl-prod/locations/asia-south1/keyRings/user-auth/cryptoKeys/session-kek",
        kms_client=MockGcpKmsClient(),
    )
    c_bundle = cloud_kms.encrypt_session(
        user_id="usr_cloud_9",
        plaintext_session=secret_session,
        assigned_shard_id=3,
    )
    assert cloud_kms.decrypt_session(user_id="usr_cloud_9", bundle=c_bundle) == secret_session


def test_16_shard_lease_manager_heartbeat_ttl_and_10s_drain_cooldown() -> None:
    mgr = ShardLeaseManager()
    shard = mgr.shard_for_channel("tg_1987654321")
    assert 0 <= shard < 16

    t0 = 1_740_000_000_000
    lease1 = mgr.acquire_or_takeover(shard_id=shard, worker_id="pod-a", now_ms=t0)
    assert lease1.fencing_token == 1
    assert lease1.expires_at_ms == t0 + 90_000
    # Fresh unowned shard has no prior socket to drain
    assert mgr.is_socket_drain_complete(shard, now_ms=t0) is True

    # Heartbeat at +30s extends TTL to +120s
    hb = mgr.heartbeat(
        shard_id=shard, worker_id="pod-a", fencing_token=1, now_ms=t0 + 30_000
    )
    assert hb.expires_at_ms == t0 + 120_000

    # Competing pod-b cannot steal active non-expired lease
    with pytest.raises(PermissionError):
        mgr.acquire_or_takeover(shard_id=shard, worker_id="pod-b", now_ms=t0 + 50_000)

    # After 90s TTL expiry (t0 + 120_001), pod-b takes over with monotonic fencing_token=2
    # AND mandatory 10,000 ms socket-drain cooldown!
    t_takeover = t0 + 120_001
    lease2 = mgr.acquire_or_takeover(
        shard_id=shard, worker_id="pod-b", now_ms=t_takeover
    )
    assert lease2.fencing_token == 2
    assert lease2.ready_to_connect_at_ms == t_takeover + 10_000
    assert mgr.is_socket_drain_complete(shard, now_ms=t_takeover + 5_000) is False
    assert mgr.is_socket_drain_complete(shard, now_ms=t_takeover + 10_000) is True

    # Zombie pod-a write with stale fencing_token=1 is rejected!
    with pytest.raises(StaleFencingTokenError):
        mgr.validate_fencing_token(shard_id=shard, fencing_token=1)
    mgr.validate_fencing_token(shard_id=shard, fencing_token=2)


def test_qr_statechart_simulation_quarantine_count_and_dpdp_4step_unlink() -> None:
    store = SqliteAppendOnlyStore(":memory:")
    # Seed channel events including 1 historical backfill edit > 15s (quarantined)
    store.upsert_channel_metadata(
        channel_id="tg_1987654321",
        title="Nifty Jackpot King VIP",
        handle="@nifty_jackpot_king_vip",
        noforwards_default=True,
    )
    store.append_event(
        channel_id="tg_1987654321",
        telegram_msg_id=901,
        event_type="MESSAGE_CREATED",
        raw_text="BUY NIFTY 24500 CE @ 110",
        telegram_date=1740000000,
        telegram_edit_date=1740000600,  # +600s > 15s on HISTORICAL_BACKFILL_UNWITNESSED!
        verification_tier="HISTORICAL_BACKFILL_UNWITNESSED",
        server_ingested_at_ms=1740100000000,
    )
    store.append_event(
        channel_id="tg_1987654321",
        telegram_msg_id=902,
        event_type="MESSAGE_CREATED",
        raw_text="BUY NIFTY 24600 CE @ 120",
        telegram_date=1740001000,
        telegram_edit_date=1740001008,  # +8s <= 15s typo grace -> not quarantined
        verification_tier="HISTORICAL_BACKFILL_UNWITNESSED",
        server_ingested_at_ms=1740100000100,
    )

    coord = QrAuthCoordinator(archive_store=store, env="local")

    # Reject missing DPDP consent
    with pytest.raises(ValueError, match="DPDP"):
        coord.start_session(dpdp_consent_accepted=False)  # type: ignore[arg-type]

    start = coord.start_session(dpdp_consent_accepted=True, user_id="usr_dpdp_1")
    validate_qr_session_status(start.status.model_dump())
    assert start.status.state == "AWAITING_SCAN"
    assert start.status.qr_login_uri.startswith("tg://login?token=")
    assert 1 <= start.status.expires_in_sec <= 30

    # Illegal transition: cannot bind before scanning
    with pytest.raises(ValueError, match="SCANNED_PICK_CHANNEL"):
        coord.bind_channel(start.qr_session_id, "tg_1987654321")

    # Simulate scan -> SCANNED_PICK_CHANNEL (strictly PeerChannel options, zero DMs)
    scanned = coord.get_session_status(
        start.qr_session_id, simulate_step="SCANNED_PICK_CHANNEL"
    )
    validate_qr_session_status(scanned.model_dump())
    assert scanned.state == "SCANNED_PICK_CHANNEL"
    assert any(c.channel_id == "tg_1987654321" for c in scanned.channels)

    # Bind channel -> BOUND with quarantined_backfill_edits_count == 1
    bound = coord.bind_channel(
        start.qr_session_id,
        "tg_1987654321",
        joined_at_ist="2026-04-06T11:30:00+05:30",
    )
    validate_qr_session_status(bound.model_dump())
    assert bound.state == "BOUND"
    assert bound.channel_id == "tg_1987654321"
    assert bound.quarantined_backfill_edits_count == 1
    assert store.get_encrypted_session("usr_dpdp_1") is not None
    assert "tg_1987654321" in store.list_active_user_linked_channels("usr_dpdp_1")

    # Also verify EXPIRED and FLOOD_WAIT_ERROR simulation branches
    s_exp = coord.start_session(dpdp_consent_accepted=True, user_id="usr_exp")
    st_exp = coord.get_session_status(s_exp.qr_session_id, simulate_step="EXPIRED")
    assert st_exp.state == "EXPIRED"

    s_fw = coord.start_session(dpdp_consent_accepted=True, user_id="usr_fw")
    st_fw = coord.get_session_status(
        s_fw.qr_session_id, simulate_step="FLOOD_WAIT_ERROR"
    )
    assert st_fw.state == "FLOOD_WAIT_ERROR"
    assert st_fw.retry_after_sec > 0

    # Cloud mode must ignore ?simulate_step= overrides!
    cloud_coord = QrAuthCoordinator(archive_store=store, env="cloud")
    s_cloud = cloud_coord.start_session(dpdp_consent_accepted=True, user_id="usr_c")
    st_cloud = cloud_coord.get_session_status(
        s_cloud.qr_session_id, simulate_step="SCANNED_PICK_CHANNEL"
    )
    assert st_cloud.state == "AWAITING_SCAN"

    # Atomic 4-step DPDP unlink_and_erase
    unlink_resp = coord.unlink_and_erase(
        channel_id="tg_1987654321", user_id="usr_dpdp_1"
    )
    assert unlink_resp.unlinked is True
    assert unlink_resp.mtproto_logged_out is True
    assert unlink_resp.dek_destroyed is True
    assert unlink_resp.channel_chain_preserved is True

    assert store.get_encrypted_session("usr_dpdp_1") is None
    assert "tg_1987654321" not in store.list_active_user_linked_channels("usr_dpdp_1")
    # Broadcast message_events hash chain remains intact!
    head_after = store.verify_channel_integrity("tg_1987654321")
    assert head_after.latest_seq_no == 2

    # Idempotent re-bind + re-unlink on same channel must succeed and advance fencing_token
    s_rebind = coord.start_session(dpdp_consent_accepted=True, user_id="usr_dpdp_2")
    coord.get_session_status(s_rebind.qr_session_id, simulate_step="SCANNED_PICK_CHANNEL")
    rebound = coord.bind_channel(s_rebind.qr_session_id, "tg_1987654321")
    assert rebound.state == "BOUND"
    unlink_resp_2 = coord.unlink_and_erase(
        channel_id="tg_1987654321", user_id="usr_dpdp_2"
    )
    assert unlink_resp_2.unlinked is True


def test_bot_origin_parser_secret_hmac_and_bot_api_7_origins() -> None:
    parser = BotOriginParser(expected_secret="super_secret_bot_webhook_token_123")

    channel_update = {
        "update_id": 9001,
        "message": {
            "message_id": 44,
            "date": 1774932300,
            "text": "BUY NIFTY 31MAR 24500 CE CMP 140 SL 115 TGT 148",
            "forward_origin": {
                "type": "channel",
                "date": 1774932300,
                "chat": {
                    "id": -1001987654321,
                    "title": "Nifty Jackpot King VIP",
                    "username": "nifty_jackpot_king_vip",
                    "type": "channel",
                },
                "message_id": 1008,
            },
        },
    }

    with pytest.raises(WebhookAuthError):
        parser.parse_webhook_update(channel_update, secret_token_header=None)
    with pytest.raises(WebhookAuthError):
        parser.parse_webhook_update(channel_update, secret_token_header="wrong_secret")

    parsed_ch = parser.parse_webhook_update(
        channel_update, secret_token_header="super_secret_bot_webhook_token_123"
    )
    assert parsed_ch.verification_tier == "BOT_FORWARD_SPOT_CHECK"
    assert parsed_ch.source_channel_id == "tg_1987654321"
    assert parsed_ch.source_channel_title == "Nifty Jackpot King VIP"
    assert parsed_ch.source_msg_id == 1008
    req_ch = parsed_ch.to_forward_check_request()
    assert req_ch.raw_text == "BUY NIFTY 31MAR 24500 CE CMP 140 SL 115 TGT 148"

    # MessageOriginHiddenUser & MessageOriginChat -> BOT_FORWARD_UNATTESTED_ORIGIN
    hidden_user_update = {
        "update_id": 9002,
        "message": {
            "message_id": 45,
            "date": 1774932400,
            "text": "BUY SENSEX 82800 CE ABOVE 400",
            "forward_origin": {
                "type": "hidden_user",
                "date": 1774932350,
                "sender_user_name": "VIP Tipster",
            },
        },
    }
    parsed_hu = parser.parse_webhook_update(
        hidden_user_update, secret_token_header="super_secret_bot_webhook_token_123"
    )
    assert parsed_hu.verification_tier == "BOT_FORWARD_UNATTESTED_ORIGIN"
    assert parsed_hu.source_channel_id is None
    assert parsed_hu.origin_type == "hidden_user"

    chat_origin_update = {
        "update_id": 9003,
        "message": {
            "message_id": 46,
            "date": 1774932500,
            "caption": "BUY HDFCBANK 31MAR 1700 CE CMP 22 SL 12 TGT 40",
            "photo": [{"file_id": "abc"}],
            "forward_origin": {
                "type": "chat",
                "date": 1774932450,
                "sender_chat": {
                    "id": -40012345,
                    "title": "Unverified Discussion Group",
                    "type": "group",
                },
            },
        },
    }
    parsed_chat = parser.parse_webhook_update(
        chat_origin_update, secret_token_header="super_secret_bot_webhook_token_123"
    )
    assert parsed_chat.verification_tier == "BOT_FORWARD_UNATTESTED_ORIGIN"
    assert parsed_chat.origin_type == "chat"
    assert parsed_chat.media_type == "PHOTO"
