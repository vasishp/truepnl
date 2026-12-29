"""Deterministic infrastructure policy and Firestore security rule evaluator for TruePnL."""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
import sys
from typing import Any

from infra.manifest_checks import (
    InfraPolicyViolation,
    validate_cloudrun_and_deploy,
    validate_dockerfiles,
    validate_firestore_indexes,
)
from infra.rules_ast import FirestoreRulesProgram, RulesSyntaxError, parse_firestore_rules
from infra.rules_eval import SimulatedRequest, evaluate_firestore_request


INFRA_DIR = Path(__file__).resolve().parent

REQUIRED_COLLECTION_PATHS: dict[str, str] = {
    "users": "/users/user_alice",
    "channel_links": "/users/user_alice/channel_links/tg_1987654321",
    "secrets": "/users/user_alice/secrets/mtproto_session",
    "shard_leases": "/shard_leases/shard_00",
    "daily_merkle_roots": "/daily_merkle_roots/2026-04-06",
    "channels": "/channels/tg_1987654321",
    "rollups": "/channels/tg_1987654321/rollups/90d",
    "message_events": "/channels/tg_1987654321/message_events/1001_MESSAGE_CREATED_0",
    "signals": "/channels/tg_1987654321/signals/1001_v1",
    "trades": "/channels/tg_1987654321/trades/trd_tg_1987654321_1001_v1",
}

# 2026-04-06T15:45:00+05:30 in Unix epoch seconds
EMBARGO_1545_IST_EPOCH = 1775470500


@dataclass(frozen=True)
class InfraBundle:
    firestore_rules: str
    firestore_indexes: str
    dockerfiles: dict[str, str]
    cloudrun_manifests: dict[str, str]
    deploy_script: str


def load_default_bundle(infra_root: Path = INFRA_DIR) -> InfraBundle:
    docker_dir = infra_root / "docker"
    cloudrun_dir = infra_root / "cloudrun"
    return InfraBundle(
        firestore_rules=(infra_root / "firestore.rules").read_text(encoding="utf-8"),
        firestore_indexes=(infra_root / "firestore.indexes.json").read_text(encoding="utf-8"),
        dockerfiles={
            name: (docker_dir / name).read_text(encoding="utf-8")
            for name in ("Dockerfile.api", "Dockerfile.ingestor", "Dockerfile.web")
        },
        cloudrun_manifests={
            name: (cloudrun_dir / name).read_text(encoding="utf-8")
            for name in (
                "truepnl-web.yaml",
                "truepnl-api.yaml",
                "truepnl-ingestor-pool.yaml",
                "truepnl-reconciler-job.yaml",
                "iam-archive-writer-role.yaml",
            )
        },
        deploy_script=(cloudrun_dir / "deploy_asia_south1.sh").read_text(encoding="utf-8"),
    )


def _active_db_state() -> dict[str, dict[str, Any]]:
    return {
        "/users/user_alice": {"uid": "user_alice", "account_status": "ACTIVE"},
        "/users/user_alice/channel_links/tg_1987654321": {
            "channel_id": "tg_1987654321",
            "status": "ACTIVE",
        },
    }


def validate_firestore_rules(rules_source: str) -> FirestoreRulesProgram:
    try:
        program = parse_firestore_rules(rules_source)
    except RulesSyntaxError as exc:
        raise InfraPolicyViolation(f"firestore.rules syntax error: {exc}") from exc

    if program.version != "2":
        raise InfraPolicyViolation(f"firestore.rules must set rules_version = '2', got {program.version!r}")

    concrete_patterns = {m.full_pattern for m in program.matches if "{document=**}" not in m.full_pattern}
    for col_name, sample_path in REQUIRED_COLLECTION_PATHS.items():
        full_doc = f"/databases/(default)/documents{sample_path}"
        matched_specific = [
            m for m in program.matches
            if "{document=**}" not in m.full_pattern
            and len(m.full_pattern.strip("/").split("/")) == len(full_doc.strip("/").split("/"))
            and col_name in m.full_pattern.split("/")
        ]
        if not matched_specific:
            raise InfraPolicyViolation(
                f"firestore.rules missing explicit match block for collection {col_name!r} (patterns={sorted(concrete_patterns)})"
            )

    db_active = _active_db_state()
    settled_doc = {
        "embargo_until": EMBARGO_1545_IST_EPOCH,
        "noforwards": False,
        "execution_status": "CLOSED",
    }

    # (a) Every client create, update, delete, write attempt across all 10 collections + unmatched path must DENY.
    all_paths = list(REQUIRED_COLLECTION_PATHS.values()) + ["/unmatched_collection/random_doc"]
    for doc_path in all_paths:
        for write_op in ("create", "update", "delete", "write"):
            verdict = evaluate_firestore_request(
                program,
                SimulatedRequest(
                    path=doc_path,
                    operation=write_op,
                    auth_uid="user_alice",
                    request_time_sec=EMBARGO_1545_IST_EPOCH + 3600,
                    resource_data=settled_doc,
                    db_documents=db_active,
                ),
            )
            if verdict != "DENY":
                raise InfraPolicyViolation(
                    f"Client {write_op} on {doc_path} evaluated {verdict}, expected DENY"
                )

    # (b) Secrets and shard_leases must block all client reads even for signed-in owner post-embargo.
    for internal_col in ("secrets", "shard_leases"):
        for read_op in ("get", "list", "read"):
            verdict = evaluate_firestore_request(
                program,
                SimulatedRequest(
                    path=REQUIRED_COLLECTION_PATHS[internal_col],
                    operation=read_op,
                    auth_uid="user_alice",
                    request_time_sec=EMBARGO_1545_IST_EPOCH + 3600,
                    resource_data=settled_doc,
                    db_documents=db_active,
                ),
            )
            if verdict != "DENY":
                raise InfraPolicyViolation(
                    f"Client {read_op} on {internal_col} evaluated {verdict}, expected DENY"
                )

    # (c) Pre-15:45 IST embargo reads (11:30 IST and 15:44:59 IST) and missing embargo_until must DENY.
    for embargoed_col in ("message_events", "signals", "trades"):
        target_path = REQUIRED_COLLECTION_PATHS[embargoed_col]
        for pre_embargo_ts in (EMBARGO_1545_IST_EPOCH - 15300, EMBARGO_1545_IST_EPOCH - 1):
            verdict = evaluate_firestore_request(
                program,
                SimulatedRequest(
                    path=target_path,
                    operation="get",
                    auth_uid="user_alice",
                    request_time_sec=pre_embargo_ts,
                    resource_data=settled_doc,
                    db_documents=db_active,
                ),
            )
            if verdict != "DENY":
                raise InfraPolicyViolation(
                    f"Pre-15:45 IST read on {embargoed_col} at ts={pre_embargo_ts} evaluated {verdict}, expected DENY"
                )

        missing_embargo_verdict = evaluate_firestore_request(
            program,
            SimulatedRequest(
                path=target_path,
                operation="get",
                auth_uid="user_alice",
                request_time_sec=EMBARGO_1545_IST_EPOCH + 60,
                resource_data={"noforwards": False, "execution_status": "CLOSED"},
                db_documents=db_active,
            ),
        )
        if missing_embargo_verdict != "DENY":
            raise InfraPolicyViolation(
                f"Read on {embargoed_col} missing embargo_until evaluated {missing_embargo_verdict}, expected DENY"
            )

        post_embargo_verdict = evaluate_firestore_request(
            program,
            SimulatedRequest(
                path=target_path,
                operation="get",
                auth_uid="user_alice",
                request_time_sec=EMBARGO_1545_IST_EPOCH,
                resource_data=settled_doc,
                db_documents=db_active,
            ),
        )
        if post_embargo_verdict != "ALLOW":
            raise InfraPolicyViolation(
                f"Authorized post-15:45 IST read on {embargoed_col} evaluated {post_embargo_verdict}, expected ALLOW"
            )

    # (d) noforwards == true on message_events must DENY even after 15:45 IST.
    noforwards_verdict = evaluate_firestore_request(
        program,
        SimulatedRequest(
            path=REQUIRED_COLLECTION_PATHS["message_events"],
            operation="get",
            auth_uid="user_alice",
            request_time_sec=EMBARGO_1545_IST_EPOCH + 600,
            resource_data={**settled_doc, "noforwards": True},
            db_documents=db_active,
        ),
    )
    if noforwards_verdict != "DENY":
        raise InfraPolicyViolation("Read on message_events with noforwards==true evaluated ALLOW, expected DENY")

    # (e) Non-CLOSED trades (OPEN_MTM) must DENY even if embargo_until were past.
    open_trade_verdict = evaluate_firestore_request(
        program,
        SimulatedRequest(
            path=REQUIRED_COLLECTION_PATHS["trades"],
            operation="get",
            auth_uid="user_alice",
            request_time_sec=EMBARGO_1545_IST_EPOCH + 600,
            resource_data={**settled_doc, "execution_status": "OPEN_MTM"},
            db_documents=db_active,
        ),
    )
    if open_trade_verdict != "DENY":
        raise InfraPolicyViolation("Read on trades with execution_status!='CLOSED' evaluated ALLOW, expected DENY")

    # (f) Revoked or unlinked user must DENY on channel collections.
    revoked_db = {
        "/users/user_alice/channel_links/tg_1987654321": {
            "channel_id": "tg_1987654321",
            "status": "REVOKED",
        }
    }
    for channel_col in ("channels", "rollups", "message_events", "signals", "trades"):
        revoked_verdict = evaluate_firestore_request(
            program,
            SimulatedRequest(
                path=REQUIRED_COLLECTION_PATHS[channel_col],
                operation="get",
                auth_uid="user_alice",
                request_time_sec=EMBARGO_1545_IST_EPOCH + 600,
                resource_data=settled_doc,
                db_documents=revoked_db,
            ),
        )
        if revoked_verdict != "DENY":
            raise InfraPolicyViolation(
                f"Revoked channel link read on {channel_col} evaluated {revoked_verdict}, expected DENY"
            )

    return program


def verify_bundle(bundle: InfraBundle) -> dict[str, Any]:
    program = validate_firestore_rules(bundle.firestore_rules)
    validate_firestore_indexes(bundle.firestore_indexes)
    validate_dockerfiles(bundle.dockerfiles)
    extra_texts = {
        "firestore.rules": bundle.firestore_rules,
        "firestore.indexes.json": bundle.firestore_indexes,
        **bundle.dockerfiles,
    }
    validate_cloudrun_and_deploy(bundle.cloudrun_manifests, bundle.deploy_script, extra_texts=extra_texts)
    return {
        "ok": True,
        "collections_verified": len(REQUIRED_COLLECTION_PATHS),
        "match_blocks": len(program.matches),
        "dockerfiles_verified": len(bundle.dockerfiles),
        "manifests_verified": len(bundle.cloudrun_manifests),
        "ist_scheduler_crons": 6,
    }


def main() -> int:
    summary = verify_bundle(load_default_bundle())
    if summary.get("ok") is not True:
        return 1
    print(
        f"[PASS] TruePnL infra policy verification succeeded: "
        f"collections={summary['collections_verified']}, "
        f"dockerfiles={summary['dockerfiles_verified']}, "
        f"manifests={summary['manifests_verified']}, "
        f"crons={summary['ist_scheduler_crons']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
