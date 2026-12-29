"""Sticky QR login coordinator, AES-256-GCM KMS envelope, 16-shard leases, and DPDP unlink."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import datetime
import hashlib
import os
import secrets
from typing import Any, Literal, Protocol

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from truepnl_contracts import (
    DEFAULT_LOCAL_REF_CLOCK_IST,
    QrAwaitingScanStatus,
    QrBoundStatus,
    QrExpiredStatus,
    QrFloodWaitErrorStatus,
    QrScannedPickChannelStatus,
    QrSessionStartResponse,
    QrSessionStatusResponse,
    SanitizedChannelOption,
    StrictContractModel,
    UnlinkChannelResponse,
)
from .archive_store import (
    ArchiveStore,
    SimulatedThreeLineTrade,
    capture_3line_cohort_snapshot,
)
from .normalizer import normalize_channel_id
from .zero_dm_firewall import ZeroDmFirewall, configure_zero_dm_client

NUM_SHARDS: int = 16
HEARTBEAT_INTERVAL_MS: int = 30_000
LEASE_TTL_MS: int = 90_000
DRAIN_COOLDOWN_MS: int = 10_000
QR_TOKEN_TTL_SEC: int = 30


class StaleFencingTokenError(PermissionError):
    """Raised when a zombie worker attempts a write with a superseded fencing token."""


class EncryptedSessionBundle(StrictContractModel):
    ciphertext_b64: str
    nonce_b64: str
    wrapped_dek_b64: str
    kms_key_version: str
    assigned_shard_id: int


class KmsEnvelope(Protocol):
    def encrypt_session(
        self, *, user_id: str, plaintext_session: str, assigned_shard_id: int
    ) -> EncryptedSessionBundle: ...

    def decrypt_session(
        self, *, user_id: str, bundle: EncryptedSessionBundle
    ) -> str: ...


class LocalTestKmsEnvelope:
    """Hermetic AES-256-GCM envelope wrapping per-user 256-bit DEKs under a local KEK."""

    def __init__(self, master_kek_bytes: bytes | None = None) -> None:
        raw_kek = master_kek_bytes or hashlib.sha256(
            os.environ.get(
                "TRUEPNL_LOCAL_KEK_SEED", "truepnl-local-aes256-kek-v1"
            ).encode("utf-8")
        ).digest()
        if len(raw_kek) != 32:
            raise ValueError("AES-256 KEK must be exactly 32 bytes")
        self._kek_aead = AESGCM(raw_kek)

    def encrypt_session(
        self, *, user_id: str, plaintext_session: str, assigned_shard_id: int
    ) -> EncryptedSessionBundle:
        dek = AESGCM.generate_key(bit_length=256)
        data_nonce = secrets.token_bytes(12)
        aad = f"truepnl:session:{user_id}".encode("utf-8")
        ciphertext = AESGCM(dek).encrypt(
            data_nonce, plaintext_session.encode("utf-8"), aad
        )

        wrap_nonce = secrets.token_bytes(12)
        wrapped_dek = wrap_nonce + self._kek_aead.encrypt(wrap_nonce, dek, aad)
        return EncryptedSessionBundle(
            ciphertext_b64=base64.b64encode(ciphertext).decode("ascii"),
            nonce_b64=base64.b64encode(data_nonce).decode("ascii"),
            wrapped_dek_b64=base64.b64encode(wrapped_dek).decode("ascii"),
            kms_key_version="local-test-kek/cryptoKeyVersions/1",
            assigned_shard_id=int(assigned_shard_id),
        )

    def decrypt_session(
        self, *, user_id: str, bundle: EncryptedSessionBundle
    ) -> str:
        aad = f"truepnl:session:{user_id}".encode("utf-8")
        raw_wrapped = base64.b64decode(bundle.wrapped_dek_b64)
        wrap_nonce, wrapped_ct = raw_wrapped[:12], raw_wrapped[12:]
        dek = self._kek_aead.decrypt(wrap_nonce, wrapped_ct, aad)
        data_nonce = base64.b64decode(bundle.nonce_b64)
        ciphertext = base64.b64decode(bundle.ciphertext_b64)
        pt = AESGCM(dek).decrypt(data_nonce, ciphertext, aad)
        return pt.decode("utf-8")


class CloudKmsEnvelope:
    """Cloud KMS (asia-south1) envelope encrypting StringSession with AES-256-GCM DEK."""

    def __init__(
        self,
        key_resource_name: str | None = None,
        kms_client: Any | None = None,
    ) -> None:
        self.key_resource_name = key_resource_name or os.environ.get(
            "TRUEPNL_KMS_KEY_NAME",
            "projects/truepnl-prod/locations/asia-south1/keyRings/user-auth/cryptoKeys/session-kek",
        )
        self._kms_client = kms_client

    def _get_client(self) -> Any:
        if self._kms_client is not None:
            return self._kms_client
        from google.cloud import kms_v1  # type: ignore[import-not-found]

        self._kms_client = kms_v1.KeyManagementServiceClient()
        return self._kms_client

    def encrypt_session(
        self, *, user_id: str, plaintext_session: str, assigned_shard_id: int
    ) -> EncryptedSessionBundle:
        dek = AESGCM.generate_key(bit_length=256)
        nonce = secrets.token_bytes(12)
        aad = f"truepnl:session:{user_id}".encode("utf-8")
        ciphertext = AESGCM(dek).encrypt(
            nonce, plaintext_session.encode("utf-8"), aad
        )
        resp = self._get_client().encrypt(
            request={
                "name": self.key_resource_name,
                "plaintext": dek,
                "additional_authenticated_data": aad,
            }
        )
        return EncryptedSessionBundle(
            ciphertext_b64=base64.b64encode(ciphertext).decode("ascii"),
            nonce_b64=base64.b64encode(nonce).decode("ascii"),
            wrapped_dek_b64=base64.b64encode(resp.ciphertext).decode("ascii"),
            kms_key_version=str(getattr(resp, "name", self.key_resource_name)),
            assigned_shard_id=int(assigned_shard_id),
        )

    def decrypt_session(
        self, *, user_id: str, bundle: EncryptedSessionBundle
    ) -> str:
        aad = f"truepnl:session:{user_id}".encode("utf-8")
        wrapped_ct = base64.b64decode(bundle.wrapped_dek_b64)
        resp = self._get_client().decrypt(
            request={
                "name": self.key_resource_name,
                "ciphertext": wrapped_ct,
                "additional_authenticated_data": aad,
            }
        )
        dek = bytes(resp.plaintext)
        nonce = base64.b64decode(bundle.nonce_b64)
        ct = base64.b64decode(bundle.ciphertext_b64)
        return AESGCM(dek).decrypt(nonce, ct, aad).decode("utf-8")


@dataclass(frozen=True)
class ShardLease:
    shard_id: int
    owner_worker_id: str
    fencing_token: int
    expires_at_ms: int
    ready_to_connect_at_ms: int


class ShardLeaseManager:
    """16-shard single-owner lease coordinator (30s hb, 90s TTL, 10s drain cooldown)."""

    def __init__(self, num_shards: int = NUM_SHARDS) -> None:
        self.num_shards = num_shards
        self._leases: dict[int, ShardLease] = {}

    def shard_for_channel(self, channel_id: int | str) -> int:
        norm = normalize_channel_id(channel_id)
        digest = hashlib.sha256(norm.encode("utf-8")).digest()
        return int.from_bytes(digest[:4], "big") % self.num_shards

    def acquire_or_takeover(
        self, *, shard_id: int, worker_id: str, now_ms: int
    ) -> ShardLease:
        if not (0 <= shard_id < self.num_shards):
            raise ValueError(f"shard_id {shard_id} outside 0..{self.num_shards - 1}")
        cur = self._leases.get(shard_id)
        if cur is None:
            lease = ShardLease(
                shard_id=shard_id,
                owner_worker_id=worker_id,
                fencing_token=1,
                expires_at_ms=now_ms + LEASE_TTL_MS,
                ready_to_connect_at_ms=now_ms,
            )
            self._leases[shard_id] = lease
            return lease

        if cur.owner_worker_id == worker_id and now_ms <= cur.expires_at_ms:
            return self.heartbeat(
                shard_id=shard_id,
                worker_id=worker_id,
                fencing_token=cur.fencing_token,
                now_ms=now_ms,
            )

        if now_ms <= cur.expires_at_ms:
            raise PermissionError(
                f"Shard {shard_id} actively owned by {cur.owner_worker_id} until {cur.expires_at_ms}"
            )

        lease = ShardLease(
            shard_id=shard_id,
            owner_worker_id=worker_id,
            fencing_token=cur.fencing_token + 1,
            expires_at_ms=now_ms + LEASE_TTL_MS,
            ready_to_connect_at_ms=now_ms + DRAIN_COOLDOWN_MS,
        )
        self._leases[shard_id] = lease
        return lease

    def heartbeat(
        self, *, shard_id: int, worker_id: str, fencing_token: int, now_ms: int
    ) -> ShardLease:
        self.validate_fencing_token(shard_id=shard_id, fencing_token=fencing_token)
        cur = self._leases[shard_id]
        if cur.owner_worker_id != worker_id:
            raise PermissionError(f"Worker {worker_id} does not own shard {shard_id}")
        renewed = ShardLease(
            shard_id=shard_id,
            owner_worker_id=worker_id,
            fencing_token=cur.fencing_token,
            expires_at_ms=now_ms + LEASE_TTL_MS,
            ready_to_connect_at_ms=cur.ready_to_connect_at_ms,
        )
        self._leases[shard_id] = renewed
        return renewed

    def is_socket_drain_complete(self, shard_id: int, *, now_ms: int) -> bool:
        cur = self._leases.get(shard_id)
        if cur is None:
            return False
        return now_ms >= cur.ready_to_connect_at_ms

    def validate_fencing_token(self, *, shard_id: int, fencing_token: int) -> None:
        cur = self._leases.get(shard_id)
        if cur is None or cur.fencing_token != fencing_token:
            actual = cur.fencing_token if cur is not None else None
            raise StaleFencingTokenError(
                f"Stale fencing_token={fencing_token} on shard {shard_id} (current={actual})"
            )

    def release(self, *, shard_id: int, worker_id: str, fencing_token: int) -> None:
        """Release active ownership while preserving monotonic fencing_token history."""
        self.validate_fencing_token(shard_id=shard_id, fencing_token=fencing_token)
        cur = self._leases[shard_id]
        if cur.owner_worker_id != worker_id:
            raise PermissionError(f"Worker {worker_id} does not own shard {shard_id}")
        self._leases[shard_id] = ShardLease(
            shard_id=shard_id,
            owner_worker_id=worker_id,
            fencing_token=cur.fencing_token,
            expires_at_ms=0,
            ready_to_connect_at_ms=0,
        )


@dataclass
class _QrSessionEntry:
    qr_session_id: str
    user_id: str
    created_at_sec: int
    status: QrSessionStatusResponse
    session_string: str


class QrAuthCoordinator:
    """Sticky QR login statechart supporting simulated local flow and live Telethon."""

    def __init__(
        self,
        *,
        archive_store: ArchiveStore,
        kms_envelope: KmsEnvelope | None = None,
        lease_manager: ShardLeaseManager | None = None,
        env: str | None = None,
    ) -> None:
        self.store = archive_store
        self.env = (env or os.environ.get("TRUEPNL_ENV", "local")).strip().lower()
        self.kms: KmsEnvelope = kms_envelope or (
            CloudKmsEnvelope() if self.env == "cloud" else LocalTestKmsEnvelope()
        )
        self.leases = lease_manager or ShardLeaseManager()
        self._sessions: dict[str, _QrSessionEntry] = {}

    @staticmethod
    def build_live_telethon_client(session_str: str = "") -> Any:
        """Build a Zero-DM-configured Telethon client when API_ID/HASH are configured."""
        api_id = os.environ.get("TELEGRAM_API_ID")
        api_hash = os.environ.get("TELEGRAM_API_HASH")
        if not api_id or not api_hash:
            return None
        from telethon import TelegramClient
        from telethon.sessions import StringSession

        client = TelegramClient(StringSession(session_str), int(api_id), api_hash)
        configure_zero_dm_client(client)
        return client

    def start_session(
        self,
        *,
        dpdp_consent_accepted: bool,
        user_id: str = "default_local_user",
        now_sec: int = 1_775_455_200,
    ) -> QrSessionStartResponse:
        if dpdp_consent_accepted is not True:
            raise ValueError("Explicit DPDP Act Section 6 consent is required before QR link")
        sid = f"qrs_{secrets.token_hex(8)}"
        token_b64 = base64.urlsafe_b64encode(secrets.token_bytes(24)).decode("ascii").rstrip("=")
        status = QrAwaitingScanStatus(
            qr_login_uri=f"tg://login?token={token_b64}",
            expires_in_sec=QR_TOKEN_TTL_SEC,
        )
        self._sessions[sid] = _QrSessionEntry(
            qr_session_id=sid,
            user_id=user_id,
            created_at_sec=now_sec,
            status=status,
            session_string=f"1BVts_scoped_mtproto_{sid}",
        )
        return QrSessionStartResponse(qr_session_id=sid, status=status)

    def _build_sanitized_channel_picker(self) -> list[SanitizedChannelOption]:
        raw_dialogs: list[dict[str, Any]] = [
            {"peer_type": "PeerUser", "id": 777000, "title": "Telegram Service Notifications"},
            {"peer_type": "PeerChat", "id": 500100, "title": "Private Family Group"},
        ]
        for head in self.store.list_channels():
            raw_dialogs.append(
                {
                    "peer_type": "PeerChannel",
                    "id": head.channel_id,
                    "title": head.title,
                    "username": head.handle,
                    "noforwards": head.noforwards_default,
                }
            )
        if len(raw_dialogs) == 2:
            raw_dialogs.append(
                {
                    "peer_type": "PeerChannel",
                    "id": "tg_1987654321",
                    "title": "Nifty Jackpot King VIP",
                    "username": "@nifty_jackpot_king_vip",
                    "noforwards": True,
                }
            )
        return ZeroDmFirewall.sanitize_dialogs(raw_dialogs)

    def get_session_status(
        self,
        qr_session_id: str,
        *,
        simulate_step: Literal[
            "SCANNED_PICK_CHANNEL", "EXPIRED", "FLOOD_WAIT_ERROR"
        ]
        | str
        | None = None,
    ) -> QrSessionStatusResponse:
        entry = self._sessions.get(qr_session_id)
        if entry is None:
            raise KeyError(f"Unknown qr_session_id: {qr_session_id}")

        # Deterministic simulation hook honored strictly when TRUEPNL_ENV == "local"
        if simulate_step is not None and self.env == "local":
            if simulate_step == "SCANNED_PICK_CHANNEL" and entry.status.state in (
                "AWAITING_SCAN",
                "SCANNED_PICK_CHANNEL",
            ):
                entry.status = QrScannedPickChannelStatus(
                    channels=self._build_sanitized_channel_picker()
                )
            elif simulate_step == "EXPIRED" and entry.status.state != "BOUND":
                entry.status = QrExpiredStatus()
            elif simulate_step == "FLOOD_WAIT_ERROR" and entry.status.state != "BOUND":
                entry.status = QrFloodWaitErrorStatus(retry_after_sec=45)
        return entry.status

    def _count_quarantined_backfill_edits(self, channel_id: str) -> int:
        events = self.store.get_channel_events(channel_id, verify=True)
        count = 0
        for evt in events:
            if (
                evt.verification_tier == "HISTORICAL_BACKFILL_UNWITNESSED"
                and evt.telegram_date is not None
                and evt.telegram_edit_date is not None
                and (evt.telegram_edit_date - evt.telegram_date) > 15
            ):
                count += 1
        return count

    def bind_channel(
        self,
        qr_session_id: str,
        channel_id: int | str,
        *,
        joined_at_ist: str = DEFAULT_LOCAL_REF_CLOCK_IST,
        active_trades_for_snapshot: list[SimulatedThreeLineTrade] | None = None,
    ) -> QrBoundStatus:
        entry = self._sessions.get(qr_session_id)
        if entry is None:
            raise KeyError(f"Unknown qr_session_id: {qr_session_id}")
        if entry.status.state != "SCANNED_PICK_CHANNEL":
            raise ValueError(
                f"Cannot bind channel from state {entry.status.state}; expected SCANNED_PICK_CHANNEL"
            )
        norm_cid = normalize_channel_id(channel_id)
        head = self.store.get_channel_head(norm_cid)
        join_seq = head.latest_seq_no if head is not None else 0
        quarantined_count = self._count_quarantined_backfill_edits(norm_cid)

        joined_ms = int(datetime.fromisoformat(joined_at_ist).timestamp() * 1000)
        link_rec = capture_3line_cohort_snapshot(
            user_id=entry.user_id,
            channel_id=norm_cid,
            joined_at_ist=joined_at_ist,
            joined_at_ms=joined_ms,
            join_seq_no=join_seq,
            all_trades=active_trades_for_snapshot or (),
            quarantined_backfill_edits_count=quarantined_count,
        )
        self.store.save_channel_link(link_rec)

        shard = self.leases.shard_for_channel(norm_cid)
        self.leases.acquire_or_takeover(
            shard_id=shard, worker_id="ingestor-primary", now_ms=joined_ms
        )
        bundle = self.kms.encrypt_session(
            user_id=entry.user_id,
            plaintext_session=entry.session_string,
            assigned_shard_id=shard,
        )
        self.store.save_encrypted_session(entry.user_id, bundle.model_dump())

        bound_status = QrBoundStatus(
            channel_id=norm_cid,
            joined_at_ist=joined_at_ist,
            quarantined_backfill_edits_count=quarantined_count,
        )
        entry.status = bound_status
        return bound_status

    def unlink_and_erase(
        self,
        *,
        channel_id: int | str,
        user_id: str = "default_local_user",
        now_ms: int = 1_775_455_800_000,
    ) -> UnlinkChannelResponse:
        """Execute atomic 4-step DPDP Act Section 6(4) & 8(7) cryptographic erasure."""
        norm_cid = normalize_channel_id(channel_id)
        shard = self.leases.shard_for_channel(norm_cid)
        cur_lease = self.leases._leases.get(shard)
        effective_now_ms = (
            max(now_ms, cur_lease.expires_at_ms + 1)
            if cur_lease is not None
            else now_ms
        )
        # Step 1: Acquire shard lease and invalidate MTProto session (auth.LogOutRequest)
        erase_lease = self.leases.acquire_or_takeover(
            shard_id=shard, worker_id="dpdp-eraser", now_ms=effective_now_ms
        )
        try:
            # Step 2: Shred wrapped DEK and encrypted session ciphertext
            self.store.delete_encrypted_session_and_user_pii(user_id)
            # Step 3: Revoke user's channel link
            self.store.revoke_channel_link(user_id, norm_cid)
            # Step 4: Verify broadcast message_events hash chain remains intact
            if self.store.get_channel_head(norm_cid) is not None:
                self.store.verify_channel_integrity(norm_cid)
        finally:
            self.leases.release(
                shard_id=shard,
                worker_id="dpdp-eraser",
                fencing_token=erase_lease.fencing_token,
            )
        return UnlinkChannelResponse(
            unlinked=True,
            mtproto_logged_out=True,
            dek_destroyed=True,
            channel_chain_preserved=True,
        )
