"""Dependency-free validators for Dockerfiles, Cloud Run manifests, IAM roles, and secrets."""

from __future__ import annotations

from dataclasses import dataclass
import json
import re
from typing import Any


class InfraPolicyViolation(AssertionError):
    """Raised when any infrastructure, security rule, or region policy check fails."""


@dataclass(frozen=True)
class DockerStage:
    base_image: str
    alias: str | None
    instructions: tuple[tuple[str, str, int], ...]


_SENSITIVE_ENV_TOKENS = (
    "SECRET",
    "TOKEN",
    "PASSWORD",
    "PASSWD",
    "API_KEY",
    "API_HASH",
    "API_ID",
    "PRIVATE_KEY",
    "CREDENTIAL",
    "SOCKS5_URL",
    "SOCKS5_PASS",
)

_PLAINTEXT_SECRET_PATTERNS = (
    re.compile(r"AIza[0-9A-Za-z_-]{35}"),
    re.compile(r"ya29\.[0-9A-Za-z_-]{20,}"),
    re.compile(r"\bsk-[A-Za-z0-9]{20,}\b"),
    re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b"),
    re.compile(r"socks5h?://[^/\s:@]+:[^/\s@]+@"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
)

_FORBIDDEN_REGIONS = (
    "us-central1",
    "us-east1",
    "us-west1",
    "europe-west1",
    "asia-east1",
    "asia-northeast1",
    "asia-southeast1",
    "asia-south2",
)

_REQUIRED_IST_CRONS: dict[str, tuple[str, str]] = {
    "09:14": ("14 9 * * 1-5", "master-sync"),
    "15:00": ("0 15 * * 1-5", "pending-cutoff"),
    "15:15": ("15 15 * * 1-5", "intraday-squareoff"),
    "15:29": ("29 15 * * 1-5", "expiry-settlement"),
    "15:31": ("31 15 * * 1-5", "eod-rollup"),
    "00:05": ("5 0 * * *", "worm-anchor"),
}

_UNSLOP_BANNED_WORDS = re.compile(
    r"\b(crucial|delve|enhance|foster|landscape|pivotal|showcase|testament|underscore|vibrant|leverage|utilize)\b",
    re.IGNORECASE,
)

_BNS356_BANNED_PATTERNS = (
    re.compile(r"\bscammer(s)?\b", re.IGNORECASE),
    re.compile(r"\bfraudster(s)?\b", re.IGNORECASE),
    re.compile(r"\bcriminal(s)?\b", re.IGNORECASE),
    re.compile(r"\bcrook(s)?\b", re.IGNORECASE),
    re.compile(r"\bthief\b", re.IGNORECASE),
    re.compile(r"\bconman\b", re.IGNORECASE),
    re.compile(r"\bfake advisor\b", re.IGNORECASE),
    re.compile(r"\bcaught lying\b", re.IGNORECASE),
    re.compile(r"\bfraud\b(?!-detection|-audit)", re.IGNORECASE),
)


def parse_dockerfile_stages(source: str) -> list[DockerStage]:
    logical_lines: list[tuple[str, int]] = []
    buf = ""
    start_line = 1
    for line_no, raw in enumerate(source.splitlines(), start=1):
        stripped = raw.strip()
        if not buf:
            start_line = line_no
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.endswith("\\"):
            buf += stripped[:-1].strip() + " "
        else:
            buf += stripped
            logical_lines.append((buf.strip(), start_line))
            buf = ""
    if buf.strip():
        logical_lines.append((buf.strip(), start_line))

    stages: list[DockerStage] = []
    cur_base: str | None = None
    cur_alias: str | None = None
    cur_insts: list[tuple[str, str, int]] = []

    for text, lno in logical_lines:
        parts = text.split(None, 1)
        verb = parts[0].upper()
        rest = parts[1] if len(parts) > 1 else ""
        if verb == "FROM":
            if cur_base is not None:
                stages.append(DockerStage(cur_base, cur_alias, tuple(cur_insts)))
            cur_insts = []
            tokens = rest.split()
            tokens = [t for t in tokens if not t.startswith("--platform=")]
            if not tokens:
                raise InfraPolicyViolation(f"Malformed FROM instruction on line {lno}")
            cur_base = tokens[0]
            cur_alias = tokens[2] if len(tokens) >= 3 and tokens[1].upper() == "AS" else None
        else:
            if cur_base is None:
                raise InfraPolicyViolation(f"Instruction {verb} before FROM on line {lno}")
            cur_insts.append((verb, rest, lno))

    if cur_base is not None:
        stages.append(DockerStage(cur_base, cur_alias, tuple(cur_insts)))
    return stages


def _extract_env_pairs(env_arg: str) -> dict[str, str]:
    pairs: dict[str, str] = {}
    for m in re.finditer(r'([A-Za-z_][A-Za-z0-9_]*)\s*=\s*("[^"]*"|\'[^\']*\'|\S+)', env_arg):
        val = m.group(2)
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        pairs[m.group(1)] = val
    if not pairs:
        parts = env_arg.split(None, 1)
        if len(parts) == 2:
            pairs[parts[0]] = parts[1].strip("\"'")
    return pairs


def validate_firestore_indexes(indexes_json_text: str) -> None:
    try:
        payload: dict[str, Any] = json.loads(indexes_json_text)
    except json.JSONDecodeError as exc:
        raise InfraPolicyViolation(f"Invalid firestore.indexes.json: {exc}") from exc

    indexes = payload.get("indexes", [])
    if not isinstance(indexes, list) or not indexes:
        raise InfraPolicyViolation("firestore.indexes.json must define composite indexes")

    saw_seq_no_asc = False
    saw_signal_ts_desc_signals = False
    saw_signal_ts_desc_trades = False

    for idx in indexes:
        scope = idx.get("queryScope")
        if scope != "COLLECTION":
            raise InfraPolicyViolation(
                f"Hotspot violation: index on {idx.get('collectionGroup')} has queryScope={scope!r}, expected 'COLLECTION'"
            )
        cg = idx.get("collectionGroup")
        for fld in idx.get("fields", []):
            if cg == "message_events" and fld.get("fieldPath") == "seq_no" and fld.get("order") == "ASCENDING":
                saw_seq_no_asc = True
            if cg == "signals" and fld.get("fieldPath") == "signal_ts" and fld.get("order") == "DESCENDING":
                saw_signal_ts_desc_signals = True
            if cg == "trades" and fld.get("fieldPath") == "signal_ts" and fld.get("order") == "DESCENDING":
                saw_signal_ts_desc_trades = True

    for override in payload.get("fieldOverrides", []):
        for sub_idx in override.get("indexes", []):
            if sub_idx.get("queryScope") != "COLLECTION":
                raise InfraPolicyViolation(
                    f"Field override on {override.get('collectionGroup')}.{override.get('fieldPath')} "
                    f"must use queryScope='COLLECTION'"
                )

    if not saw_seq_no_asc:
        raise InfraPolicyViolation("Missing COLLECTION-scoped seq_no ASCENDING index on message_events")
    if not (saw_signal_ts_desc_signals and saw_signal_ts_desc_trades):
        raise InfraPolicyViolation("Missing COLLECTION-scoped signal_ts DESCENDING index on signals/trades")


def validate_dockerfiles(dockerfiles: dict[str, str]) -> None:
    required = {"Dockerfile.api", "Dockerfile.ingestor", "Dockerfile.web"}
    missing = required - set(dockerfiles)
    if missing:
        raise InfraPolicyViolation(f"Missing required Dockerfiles: {sorted(missing)}")

    for name, content in dockerfiles.items():
        stages = parse_dockerfile_stages(content)
        if len(stages) < 2:
            raise InfraPolicyViolation(f"{name} must be multi-stage (>= 2 FROM stages), got {len(stages)}")
        final_stage = stages[-1]
        users = [arg.strip() for verb, arg, _ in final_stage.instructions if verb == "USER"]
        if not users or users[-1] not in ("nonroot", "appuser"):
            raise InfraPolicyViolation(
                f"{name} final stage must run as non-root USER ('nonroot' or 'appuser'), got {users!r}"
            )

    api_stages = parse_dockerfile_stages(dockerfiles["Dockerfile.api"])
    if not all(s.base_image == "python:3.12-slim" for s in api_stages):
        raise InfraPolicyViolation("Dockerfile.api must use python:3.12-slim")
    api_final = api_stages[-1]
    api_envs: dict[str, str] = {}
    for verb, arg, _ in api_final.instructions:
        if verb == "ENV":
            api_envs.update(_extract_env_pairs(arg))
    if api_envs.get("PORT") != "8080":
        raise InfraPolicyViolation("Dockerfile.api must set ENV PORT=8080")
    if not any(verb == "EXPOSE" and "8080" in arg.split() for verb, arg, _ in api_final.instructions):
        raise InfraPolicyViolation("Dockerfile.api must EXPOSE 8080")
    if not any(verb in ("CMD", "ENTRYPOINT") and "truepnl_api.main:app" in arg for verb, arg, _ in api_final.instructions):
        raise InfraPolicyViolation("Dockerfile.api must launch truepnl_api.main:app")

    ing_stages = parse_dockerfile_stages(dockerfiles["Dockerfile.ingestor"])
    if not all(s.base_image == "python:3.12-slim" for s in ing_stages):
        raise InfraPolicyViolation("Dockerfile.ingestor must use python:3.12-slim")
    for stage in ing_stages:
        for verb, arg, lno in stage.instructions:
            if verb == "EXPOSE":
                raise InfraPolicyViolation(
                    f"Dockerfile.ingestor is a non-HTTP Worker Pool and must not EXPOSE port ({arg} on line {lno})"
                )
            if verb in ("CMD", "ENTRYPOINT") and ("uvicorn" in arg or "--port" in arg):
                raise InfraPolicyViolation("Dockerfile.ingestor must not bind an HTTP listener")

    web_stages = parse_dockerfile_stages(dockerfiles["Dockerfile.web"])
    if not all(s.base_image == "node:22-alpine" for s in web_stages):
        raise InfraPolicyViolation("Dockerfile.web must use node:22-alpine")

    saw_standalone_before_build = False
    for stage in web_stages:
        standalone_set = False
        for verb, arg, _ in stage.instructions:
            if verb == "ENV" and _extract_env_pairs(arg).get("NEXT_STANDALONE") == "1":
                standalone_set = True
            if verb == "RUN" and "npm" in arg and "build" in arg and standalone_set:
                saw_standalone_before_build = True
    if not saw_standalone_before_build:
        raise InfraPolicyViolation(
            "Dockerfile.web must set ENV NEXT_STANDALONE=1 prior to running npm build"
        )
    web_final = web_stages[-1]
    web_envs: dict[str, str] = {}
    for verb, arg, _ in web_final.instructions:
        if verb == "ENV":
            web_envs.update(_extract_env_pairs(arg))
    if web_envs.get("PORT") != "8080" or not any(verb == "EXPOSE" and "8080" in arg.split() for verb, arg, _ in web_final.instructions):
        raise InfraPolicyViolation("Dockerfile.web runtime stage must configure PORT=8080 and EXPOSE 8080")


def _check_manifest_env_secrets(manifest_name: str, text: str) -> None:
    lines = text.splitlines()
    for i, line in enumerate(lines):
        m = re.match(r"^(\s*)-\s*name:\s*([A-Za-z_][A-Za-z0-9_]*)\s*$", line)
        if not m:
            continue
        indent = len(m.group(1))
        env_name = m.group(2)
        block_lines: list[str] = []
        j = i + 1
        while j < len(lines):
            raw_j = lines[j]
            if raw_j.strip() and not raw_j.strip().startswith("#"):
                cur_indent = len(raw_j) - len(raw_j.lstrip(" "))
                if cur_indent <= indent:
                    break
                block_lines.append(raw_j.strip())
            j += 1
        block_joined = "\n".join(block_lines)
        is_sensitive = any(tok in env_name.upper() for tok in _SENSITIVE_ENV_TOKENS)
        if is_sensitive:
            if re.search(r"^value\s*:", block_joined, re.MULTILINE):
                raise InfraPolicyViolation(
                    f"{manifest_name}: sensitive env var {env_name} uses plaintext 'value:' instead of secretKeyRef"
                )
            if "secretKeyRef:" not in block_joined:
                raise InfraPolicyViolation(
                    f"{manifest_name}: sensitive env var {env_name} must mount via secretKeyRef"
                )


def validate_cloudrun_and_deploy(
    manifests: dict[str, str],
    deploy_sh_text: str,
    extra_texts: dict[str, str] | None = None,
) -> None:
    required_manifests = {
        "truepnl-web.yaml",
        "truepnl-api.yaml",
        "truepnl-ingestor-pool.yaml",
        "truepnl-reconciler-job.yaml",
        "iam-archive-writer-role.yaml",
    }
    missing = required_manifests - set(manifests)
    if missing:
        raise InfraPolicyViolation(f"Missing Cloud Run / IAM manifests: {sorted(missing)}")

    all_checked = dict(manifests)
    all_checked["deploy_asia_south1.sh"] = deploy_sh_text
    if extra_texts:
        all_checked.update(extra_texts)

    for fname, content in all_checked.items():
        if "\u2014" in content or "\u2013" in content:
            raise InfraPolicyViolation(f"{fname} contains forbidden em/en dash characters")
        bad_word = _UNSLOP_BANNED_WORDS.search(content)
        if bad_word:
            raise InfraPolicyViolation(f"{fname} contains banned unslop filler word {bad_word.group(0)!r}")
        for bns_pat in _BNS356_BANNED_PATTERNS:
            bns_hit = bns_pat.search(content)
            if bns_hit:
                raise InfraPolicyViolation(f"{fname} violates BNS 356 telemetry policy ({bns_hit.group(0)!r})")
        for pat in _PLAINTEXT_SECRET_PATTERNS:
            hit = pat.search(content)
            if hit:
                raise InfraPolicyViolation(f"{fname} contains suspected plaintext credential matching {pat.pattern}")
        for bad_region in _FORBIDDEN_REGIONS:
            if bad_region in content:
                raise InfraPolicyViolation(f"{fname} references non-Mumbai region {bad_region!r}")

    for mname in ("truepnl-web.yaml", "truepnl-api.yaml", "truepnl-ingestor-pool.yaml", "truepnl-reconciler-job.yaml"):
        mtext = manifests[mname]
        if "cloud.googleapis.com/location: asia-south1" not in mtext:
            raise InfraPolicyViolation(f"{mname} must pin cloud.googleapis.com/location: asia-south1")
        if "asia-south1-docker.pkg.dev/" not in mtext:
            raise InfraPolicyViolation(f"{mname} must pull images from asia-south1-docker.pkg.dev")
        _check_manifest_env_secrets(mname, mtext)

    if "kind: Service" not in manifests["truepnl-web.yaml"] or "name: truepnl-web" not in manifests["truepnl-web.yaml"]:
        raise InfraPolicyViolation("truepnl-web.yaml must define Cloud Run Service truepnl-web")

    api_yaml = manifests["truepnl-api.yaml"]
    if "kind: Service" not in api_yaml or "name: truepnl-api" not in api_yaml:
        raise InfraPolicyViolation("truepnl-api.yaml must define Cloud Run Service truepnl-api")
    if not re.search(r"-\s*name:\s*TRUEPNL_ENV\s*\n\s*value:\s*[\"']?cloud[\"']?", api_yaml):
        raise InfraPolicyViolation("truepnl-api.yaml must set TRUEPNL_ENV=cloud")
    if "locations/asia-south1/keyRings/user-auth/cryptoKeys/session-kek" not in api_yaml:
        raise InfraPolicyViolation("truepnl-api.yaml must reference asia-south1 Cloud KMS session-kek")

    ing_yaml = manifests["truepnl-ingestor-pool.yaml"]
    if "kind: WorkerPool" not in ing_yaml or "name: truepnl-ingestor" not in ing_yaml:
        raise InfraPolicyViolation("truepnl-ingestor-pool.yaml must define Cloud Run WorkerPool truepnl-ingestor")
    if "containerPort:" in ing_yaml or re.search(r"^\s*ports\s*:", ing_yaml, re.MULTILINE):
        raise InfraPolicyViolation("truepnl-ingestor-pool.yaml must not expose HTTP containerPort")
    if "run.googleapis.com/network-interfaces" not in ing_yaml or "run.googleapis.com/vpc-access-egress: all-traffic" not in ing_yaml:
        raise InfraPolicyViolation("truepnl-ingestor-pool.yaml must enable Direct VPC Egress all-traffic")
    if "truepnl-mumbai-nat-ipv4" not in ing_yaml or "indian-isp-socks5-proxy-pool" not in ing_yaml:
        raise InfraPolicyViolation("truepnl-ingestor-pool.yaml must wire Cloud NAT static IPv4 and ISP SOCKS5 secret")

    rec_yaml = manifests["truepnl-reconciler-job.yaml"]
    if "kind: Job" not in rec_yaml or "name: truepnl-reconciler" not in rec_yaml:
        raise InfraPolicyViolation("truepnl-reconciler-job.yaml must define Cloud Run Job truepnl-reconciler")
    if "Asia/Kolkata" not in rec_yaml or '--time-zone="Asia/Kolkata"' not in deploy_sh_text:
        raise InfraPolicyViolation("Reconciler schedules must enforce Asia/Kolkata timezone")

    for label_ist, (cron_expr, mode_slug) in _REQUIRED_IST_CRONS.items():
        if cron_expr not in rec_yaml:
            raise InfraPolicyViolation(f"truepnl-reconciler-job.yaml missing {label_ist} IST cron {cron_expr!r}")
        if f'"{cron_expr}"' not in deploy_sh_text or f'"{mode_slug}"' not in deploy_sh_text:
            raise InfraPolicyViolation(f"deploy_asia_south1.sh missing {label_ist} IST scheduler job ({cron_expr}, {mode_slug})")

    iam_yaml = manifests["iam-archive-writer-role.yaml"]
    perms = re.findall(r"^\s*-\s*([a-zA-Z0-9_.*]+)\s*$", iam_yaml, re.MULTILINE)
    if not perms:
        raise InfraPolicyViolation("iam-archive-writer-role.yaml must list includedPermissions")
    required_perms = {"datastore.entities.create", "datastore.entities.get", "datastore.entities.list"}
    if not required_perms.issubset(set(perms)):
        raise InfraPolicyViolation(f"archiveWriter missing required permissions: {required_perms - set(perms)}")
    forbidden_perms = {"datastore.entities.delete", "datastore.entities.update", "datastore.*"}
    overlap = forbidden_perms & set(perms)
    if overlap:
        raise InfraPolicyViolation(f"archiveWriter custom role includes forbidden mutation permissions: {sorted(overlap)}")
