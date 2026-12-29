"""Deterministic policy, AST simulation, and negative mutation tests for TruePnL infra."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import subprocess
import sys

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from infra.manifest_checks import (
    InfraPolicyViolation,
    validate_cloudrun_and_deploy,
    validate_dockerfiles,
    validate_firestore_indexes,
)
from infra.rules_ast import parse_firestore_rules
from infra.rules_eval import SimulatedRequest, evaluate_firestore_request
from infra.verify_infra import (
    EMBARGO_1545_IST_EPOCH,
    INFRA_DIR,
    REQUIRED_COLLECTION_PATHS,
    load_default_bundle,
    validate_firestore_rules,
    verify_bundle,
)


@pytest.fixture(scope="module")
def bundle():
    return load_default_bundle()


def test_complete_infra_bundle_passes_verification(bundle) -> None:
    summary = verify_bundle(bundle)
    assert summary == {
        "ok": True,
        "collections_verified": 10,
        "match_blocks": 11,
        "dockerfiles_verified": 3,
        "manifests_verified": 5,
        "ist_scheduler_crons": 6,
    }


def test_cli_verify_infra_exits_zero() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "infra.verify_infra"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "[PASS] TruePnL infra policy verification succeeded" in proc.stdout


@pytest.mark.parametrize("collection_name,doc_path", sorted(REQUIRED_COLLECTION_PATHS.items()))
@pytest.mark.parametrize("write_op", ["create", "update", "delete", "write"])
def test_every_client_mutation_evaluates_deny(bundle, collection_name: str, doc_path: str, write_op: str) -> None:
    program = parse_firestore_rules(bundle.firestore_rules)
    verdict = evaluate_firestore_request(
        program,
        SimulatedRequest(
            path=doc_path,
            operation=write_op,
            auth_uid="user_alice",
            request_time_sec=EMBARGO_1545_IST_EPOCH + 7200,
            resource_data={
                "embargo_until": EMBARGO_1545_IST_EPOCH,
                "noforwards": False,
                "execution_status": "CLOSED",
            },
            db_documents={
                "/users/user_alice/channel_links/tg_1987654321": {"status": "ACTIVE"},
            },
        ),
    )
    assert verdict == "DENY", f"Expected DENY on {collection_name} ({doc_path}) for {write_op}"


@pytest.mark.parametrize("internal_col", ["secrets", "shard_leases"])
@pytest.mark.parametrize("read_op", ["get", "list", "read"])
def test_secrets_and_shard_leases_block_all_client_reads(bundle, internal_col: str, read_op: str) -> None:
    program = parse_firestore_rules(bundle.firestore_rules)
    verdict = evaluate_firestore_request(
        program,
        SimulatedRequest(
            path=REQUIRED_COLLECTION_PATHS[internal_col],
            operation=read_op,
            auth_uid="user_alice",
            request_time_sec=EMBARGO_1545_IST_EPOCH + 7200,
            resource_data={"embargo_until": EMBARGO_1545_IST_EPOCH},
            db_documents={
                "/users/user_alice/channel_links/tg_1987654321": {"status": "ACTIVE"},
            },
        ),
    )
    assert verdict == "DENY"


@pytest.mark.parametrize("embargo_col", ["message_events", "signals", "trades"])
def test_pre_1545_ist_embargo_reads_deny_and_post_1545_reads_allow(bundle, embargo_col: str) -> None:
    program = parse_firestore_rules(bundle.firestore_rules)
    db_docs = {"/users/user_alice/channel_links/tg_1987654321": {"status": "ACTIVE"}}
    doc_data = {
        "embargo_until": EMBARGO_1545_IST_EPOCH,
        "noforwards": False,
        "execution_status": "CLOSED",
    }

    # 11:30 IST and 15:35 IST (before 15:45 IST embargo lift) must DENY.
    for offset_before_sec in (15300, 600, 1):
        denied = evaluate_firestore_request(
            program,
            SimulatedRequest(
                path=REQUIRED_COLLECTION_PATHS[embargo_col],
                operation="get",
                auth_uid="user_alice",
                request_time_sec=EMBARGO_1545_IST_EPOCH - offset_before_sec,
                resource_data=doc_data,
                db_documents=db_docs,
            ),
        )
        assert denied == "DENY"

    # Exactly at 15:45:00 IST for closed linked non-noforwards doc must ALLOW.
    allowed = evaluate_firestore_request(
        program,
        SimulatedRequest(
            path=REQUIRED_COLLECTION_PATHS[embargo_col],
            operation="get",
            auth_uid="user_alice",
            request_time_sec=EMBARGO_1545_IST_EPOCH,
            resource_data=doc_data,
            db_documents=db_docs,
        ),
    )
    assert allowed == "ALLOW"


def test_noforwards_true_and_unclosed_trades_evaluate_deny(bundle) -> None:
    program = parse_firestore_rules(bundle.firestore_rules)
    db_docs = {"/users/user_alice/channel_links/tg_1987654321": {"status": "ACTIVE"}}

    noforwards_read = evaluate_firestore_request(
        program,
        SimulatedRequest(
            path=REQUIRED_COLLECTION_PATHS["message_events"],
            operation="get",
            auth_uid="user_alice",
            request_time_sec=EMBARGO_1545_IST_EPOCH + 3600,
            resource_data={"embargo_until": EMBARGO_1545_IST_EPOCH, "noforwards": True},
            db_documents=db_docs,
        ),
    )
    assert noforwards_read == "DENY"

    open_mtm_trade_read = evaluate_firestore_request(
        program,
        SimulatedRequest(
            path=REQUIRED_COLLECTION_PATHS["trades"],
            operation="get",
            auth_uid="user_alice",
            request_time_sec=EMBARGO_1545_IST_EPOCH + 3600,
            resource_data={
                "embargo_until": EMBARGO_1545_IST_EPOCH,
                "execution_status": "OPEN_MTM",
            },
            db_documents=db_docs,
        ),
    )
    assert open_mtm_trade_read == "DENY"


def test_owner_isolation_and_daily_merkle_root_auth(bundle) -> None:
    program = parse_firestore_rules(bundle.firestore_rules)
    other_user_read = evaluate_firestore_request(
        program,
        SimulatedRequest(
            path="/users/user_alice",
            operation="get",
            auth_uid="user_bob",
            request_time_sec=EMBARGO_1545_IST_EPOCH,
            resource_data={"uid": "user_alice"},
            db_documents={},
        ),
    )
    assert other_user_read == "DENY"

    unauth_merkle_read = evaluate_firestore_request(
        program,
        SimulatedRequest(
            path=REQUIRED_COLLECTION_PATHS["daily_merkle_roots"],
            operation="get",
            auth_uid=None,
            request_time_sec=EMBARGO_1545_IST_EPOCH,
            resource_data={"merkle_root": "0" * 64},
            db_documents={},
        ),
    )
    assert unauth_merkle_read == "DENY"

    signed_in_merkle_read = evaluate_firestore_request(
        program,
        SimulatedRequest(
            path=REQUIRED_COLLECTION_PATHS["daily_merkle_roots"],
            operation="get",
            auth_uid="user_alice",
            request_time_sec=EMBARGO_1545_IST_EPOCH,
            resource_data={"merkle_root": "0" * 64},
            db_documents={},
        ),
    )
    assert signed_in_merkle_read == "ALLOW"


@pytest.mark.parametrize("occ_idx", range(11))
def test_negative_mutation_allow_write_true_on_any_match_block_fails(bundle, occ_idx: int) -> None:
    target = "allow create, update, delete: if false;"
    parts = bundle.firestore_rules.split(target)
    assert len(parts) == 12, "Expected 11 match blocks (10 collections + 1 catch-all) with explicit deny-write"
    mutated_rules = (
        target.join(parts[: occ_idx + 1])
        + "allow create, update, delete: if true;"
        + target.join(parts[occ_idx + 1 :])
    )
    with pytest.raises(InfraPolicyViolation, match="expected DENY"):
        validate_firestore_rules(mutated_rules)


def test_negative_mutation_secrets_or_shard_leases_read_true_fails(bundle) -> None:
    target = "allow read: if false;"
    parts = bundle.firestore_rules.split(target)
    assert len(parts) >= 3
    for idx in (0, 1):
        mutated = (
            target.join(parts[: idx + 1])
            + "allow read: if isSignedIn();"
            + target.join(parts[idx + 1 :])
        )
        with pytest.raises(InfraPolicyViolation, match="expected DENY"):
            validate_firestore_rules(mutated)


def test_negative_mutation_dropping_is_past_embargo_fails_immediately(bundle) -> None:
    target = "&& isPastEmbargo()"
    parts = bundle.firestore_rules.split(target)
    assert len(parts) == 4, "Expected isPastEmbargo() on message_events, signals, and trades"
    for idx in range(3):
        mutated_rules = target.join(parts[: idx + 1]) + target.join(parts[idx + 1 :])
        with pytest.raises(InfraPolicyViolation, match="Pre-15:45 IST read"):
            validate_firestore_rules(mutated_rules)


def test_negative_mutation_dropping_noforwards_or_closed_guard_fails(bundle) -> None:
    mutated_noforwards = bundle.firestore_rules.replace(
        "&& resource.data.noforwards == false", ""
    )
    with pytest.raises(InfraPolicyViolation, match="noforwards==true"):
        validate_firestore_rules(mutated_noforwards)

    mutated_closed = bundle.firestore_rules.replace(
        "&& resource.data.execution_status == 'CLOSED'", ""
    )
    with pytest.raises(InfraPolicyViolation, match="execution_status!='CLOSED'"):
        validate_firestore_rules(mutated_closed)


def test_negative_mutation_removing_next_standalone_or_nonroot_user_fails(bundle) -> None:
    # Removing NEXT_STANDALONE=1 altogether or only from builder stage must fail immediately.
    removed_all = bundle.dockerfiles["Dockerfile.web"].replace("NEXT_STANDALONE=1", "NEXT_STANDALONE=0")
    with pytest.raises(InfraPolicyViolation, match="NEXT_STANDALONE=1"):
        validate_dockerfiles({**bundle.dockerfiles, "Dockerfile.web": removed_all})

    removed_builder_only = bundle.dockerfiles["Dockerfile.web"].replace("NEXT_STANDALONE=1", "NEXT_STANDALONE=0", 1)
    with pytest.raises(InfraPolicyViolation, match="NEXT_STANDALONE=1"):
        validate_dockerfiles({**bundle.dockerfiles, "Dockerfile.web": removed_builder_only})

    for df_name in ("Dockerfile.api", "Dockerfile.ingestor", "Dockerfile.web"):
        no_user = bundle.dockerfiles[df_name].replace("USER nonroot", "")
        with pytest.raises(InfraPolicyViolation, match="non-root USER"):
            validate_dockerfiles({**bundle.dockerfiles, df_name: no_user})

    root_api = bundle.dockerfiles["Dockerfile.api"].replace("USER nonroot", "USER root")
    with pytest.raises(InfraPolicyViolation, match="non-root USER"):
        validate_dockerfiles({**bundle.dockerfiles, "Dockerfile.api": root_api})

    http_ingestor = bundle.dockerfiles["Dockerfile.ingestor"] + "\nEXPOSE 8080\n"
    with pytest.raises(InfraPolicyViolation, match="must not EXPOSE port"):
        validate_dockerfiles({**bundle.dockerfiles, "Dockerfile.ingestor": http_ingestor})


def test_negative_mutation_collection_group_hotspot_fails(bundle) -> None:
    bad_indexes = bundle.firestore_indexes.replace('"COLLECTION"', '"COLLECTION_GROUP"', 1)
    with pytest.raises(InfraPolicyViolation, match="COLLECTION"):
        validate_firestore_indexes(bad_indexes)


def test_negative_mutation_plaintext_secret_or_bad_region_or_iam_delete_fails(bundle) -> None:
    leaked_api = bundle.cloudrun_manifests["truepnl-api.yaml"].replace(
        'valueFrom:\n                secretKeyRef:\n                  name: telegram-bot-webhook-secret\n                  key: "1"',
        'value: "super-secret-plaintext-token"',
    )
    assert leaked_api != bundle.cloudrun_manifests["truepnl-api.yaml"]
    with pytest.raises(InfraPolicyViolation, match="plaintext 'value:'"):
        validate_cloudrun_and_deploy(
            {**bundle.cloudrun_manifests, "truepnl-api.yaml": leaked_api},
            bundle.deploy_script,
        )

    leaked_socks5 = bundle.deploy_script + "\n# socks5://proxyuser:proxypass@103.21.58.10:1080\n"
    with pytest.raises(InfraPolicyViolation, match="plaintext credential"):
        validate_cloudrun_and_deploy(bundle.cloudrun_manifests, leaked_socks5)

    wrong_region_web = bundle.cloudrun_manifests["truepnl-web.yaml"].replace(
        "asia-south1", "us-central1"
    )
    with pytest.raises(InfraPolicyViolation, match="us-central1"):
        validate_cloudrun_and_deploy(
            {**bundle.cloudrun_manifests, "truepnl-web.yaml": wrong_region_web},
            bundle.deploy_script,
        )

    delete_iam = bundle.cloudrun_manifests["iam-archive-writer-role.yaml"] + "  - datastore.entities.delete\n"
    with pytest.raises(InfraPolicyViolation, match="forbidden mutation permissions"):
        validate_cloudrun_and_deploy(
            {**bundle.cloudrun_manifests, "iam-archive-writer-role.yaml": delete_iam},
            bundle.deploy_script,
        )

    update_iam = bundle.cloudrun_manifests["iam-archive-writer-role.yaml"] + "  - datastore.entities.update\n"
    with pytest.raises(InfraPolicyViolation, match="forbidden mutation permissions"):
        validate_cloudrun_and_deploy(
            {**bundle.cloudrun_manifests, "iam-archive-writer-role.yaml": update_iam},
            bundle.deploy_script,
        )

    missing_cron_script = bundle.deploy_script.replace('"15 15 * * 1-5"', '"0 16 * * 1-5"')
    with pytest.raises(InfraPolicyViolation, match="15:15 IST"):
        validate_cloudrun_and_deploy(bundle.cloudrun_manifests, missing_cron_script)


def test_deploy_script_is_executable_and_all_infra_files_free_of_em_dashes() -> None:
    deploy_sh = INFRA_DIR / "cloudrun" / "deploy_asia_south1.sh"
    assert deploy_sh.exists()
    assert deploy_sh.stat().st_mode & 0o111, "deploy_asia_south1.sh must be executable"

    for path in sorted(INFRA_DIR.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            text = path.read_text(encoding="utf-8")
            assert "\u2014" not in text and "\u2013" not in text, f"Found em/en dash in {path}"
