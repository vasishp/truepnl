#!/usr/bin/env python3
"""Live HTTP latency, error-rate, and <=12 KiB rollup benchmark for TrueP&L BFF."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time
from typing import Any

import httpx

import truepnl_contracts as c
from truepnl_telegram import MAX_ROLLUP_BYTES, serialize_rollup_compact

REQUIRED_SCREENSHOTS: tuple[str, ...] = (
    "01_landing_channels.png",
    "02_jackpot_audit_3line.png",
    "03_alpha_ra_benchmark.png",
    "04_tamper_proof_drawer.png",
    "05a_qib_embargo_1130.png",
    "05b_qib_unlocked_1600.png",
    "06_qr_link_modal.png",
    "07_bot_check_verdicts.png",
    "08_mobile_390px_audit.png",
)


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = max(0, min(len(sorted_vals) - 1, int(pct * len(sorted_vals)) - 1))
    return round(sorted_vals[idx], 3)


def run_live_http_benchmark(api_base_url: str, output_path: Path) -> dict[str, Any]:
    with httpx.Client(base_url=api_base_url, timeout=10.0) as client:
        health_resp = client.get("/api/v1/health")
        if health_resp.status_code != 200:
            raise RuntimeError(f"Health probe failed: HTTP {health_resp.status_code}")
        health = health_resp.json()
        if not (
            health.get("ok") is True
            and health.get("seeded_channels") == 4
            and health.get("schema_version") == c.SCHEMA_VERSION
        ):
            raise RuntimeError(f"Unexpected health payload: {health}")

        # Warm-up pass
        warm_audit = client.get("/api/v1/channels/tg_1987654321/audit")
        if warm_audit.status_code != 200:
            raise RuntimeError(f"Warm audit failed: HTTP {warm_audit.status_code}")

        # Benchmark 1: 50 sequential GET /api/v1/channels/tg_1987654321/audit calls (< 120 ms p95)
        audit_latencies_ms: list[float] = []
        audit_errors = 0
        sample_audit_payload: dict[str, Any] = {}
        for _ in range(50):
            t0 = time.perf_counter()
            resp = client.get("/api/v1/channels/tg_1987654321/audit")
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            if resp.status_code != 200:
                audit_errors += 1
                continue
            body = resp.json()
            if body.get("status") != "POPULATED_AUDIT" or len(body.get("trades", [])) < 10:
                audit_errors += 1
                continue
            sample_audit_payload = body
            audit_latencies_ms.append(elapsed_ms)

        audit_latencies_ms.sort()
        audit_p50_ms = _percentile(audit_latencies_ms, 0.50)
        audit_p95_ms = _percentile(audit_latencies_ms, 0.95)
        audit_max_ms = round(max(audit_latencies_ms) if audit_latencies_ms else 0.0, 3)

        if audit_errors != 0 or len(audit_latencies_ms) != 50:
            raise AssertionError(f"/audit benchmark recorded {audit_errors} error(s)")
        if audit_p95_ms >= 120.0:
            raise AssertionError(
                f"/audit p95 latency {audit_p95_ms:.2f} ms exceeded 120.0 ms ceiling"
            )

        # Benchmark 2: Live POST /api/v1/bot/forward-check (< 5,000 ms budget, 20 timed calls)
        bot_req_json = {
            "raw_text": "BUY NIFTY 31MAR 24500 CE CMP 140 SL 115 TGT 148",
            "forward_date_ist": "2026-03-31T10:15:00+05:30",
            "source_channel_title": "Nifty Jackpot King VIP",
        }
        client.post("/api/v1/bot/forward-check", json=bot_req_json)
        bot_latencies_ms: list[float] = []
        bot_errors = 0
        for _ in range(20):
            t0 = time.perf_counter()
            b_resp = client.post("/api/v1/bot/forward-check", json=bot_req_json)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            if b_resp.status_code != 200:
                bot_errors += 1
                continue
            b_body = b_resp.json()
            if b_body.get("verdict") != "SETTLED_3LINE_VERDICT":
                bot_errors += 1
                continue
            bot_latencies_ms.append(elapsed_ms)

        bot_latencies_ms.sort()
        bot_p50_ms = _percentile(bot_latencies_ms, 0.50)
        bot_p95_ms = _percentile(bot_latencies_ms, 0.95)
        if bot_errors != 0 or len(bot_latencies_ms) != 20:
            raise AssertionError(f"/bot/forward-check recorded {bot_errors} error(s)")
        if bot_p95_ms >= 5000.0:
            raise AssertionError(
                f"/bot/forward-check p95 {bot_p95_ms:.2f} ms exceeded 5000.0 ms ceiling"
            )

        # Benchmark 3: Compact 90d 3-line + 1L + 5-badge rollup size <= 12,288 bytes
        compact_rollup_doc = {
            "channel_id": sample_audit_payload["channel_id"],
            "window": sample_audit_payload["window"],
            "latest_chain_head_sha256": sample_audit_payload["latest_chain_head_sha256"],
            "worm_merkle_root_sha256": sample_audit_payload["worm_merkle_root_sha256"],
            "rupee_simulator_100k": sample_audit_payload["rupee_simulator_100k"],
            "series": sample_audit_payload["series"],
            "forensic_5_badges": sample_audit_payload["forensic_5_badges"],
            "unparsed_media": sample_audit_payload["unparsed_media"],
            "danger_counts": sample_audit_payload["danger_counts"],
        }
        rollup_bytes = serialize_rollup_compact(compact_rollup_doc)
        rollup_size_bytes = len(rollup_bytes)
        if rollup_size_bytes > MAX_ROLLUP_BYTES:
            raise AssertionError(
                f"Rollup bytes {rollup_size_bytes} > {MAX_ROLLUP_BYTES}"
            )

    summary: dict[str, Any] = {
        "verified_at_utc": datetime.now(timezone.utc).isoformat(),
        "api_base_url": api_base_url,
        "health": health,
        "http_benchmarks": {
            "audit_50_requests": {
                "count": 50,
                "errors": audit_errors,
                "p50_ms": audit_p50_ms,
                "p95_ms": audit_p95_ms,
                "max_ms": audit_max_ms,
                "budget_p95_ms": 120.0,
                "limiter": "SQLite rollup read + O(K) carry adjustment + Pydantic serialization",
                "pass": True,
            },
            "bot_forward_check_20_requests": {
                "count": 20,
                "errors": bot_errors,
                "p50_ms": bot_p50_ms,
                "p95_ms": bot_p95_ms,
                "budget_p95_ms": 5000.0,
                "limiter": "Deterministic Stage 0 + fixture intent extraction + 1m candle slice",
                "pass": True,
            },
            "rollup_document_budget": {
                "channel_id": "tg_1987654321",
                "serialized_bytes": rollup_size_bytes,
                "budget_max_bytes": MAX_ROLLUP_BYTES,
                "pass": True,
            },
        },
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def finalize_e2e_evidence(output_path: Path) -> dict[str, Any]:
    if not output_path.exists():
        raise FileNotFoundError(f"Missing {output_path}")
    summary: dict[str, Any] = json.loads(output_path.read_text(encoding="utf-8"))
    artifacts_dir = output_path.parent

    cwv_path = artifacts_dir / "cwv_mobile_metrics.json"
    if not cwv_path.exists():
        raise FileNotFoundError(f"Missing CWV telemetry file {cwv_path}")
    cwv_metrics = json.loads(cwv_path.read_text(encoding="utf-8"))
    cwv_path.unlink(missing_ok=True)

    screenshots: list[dict[str, Any]] = []
    for name in REQUIRED_SCREENSHOTS:
        shot_path = artifacts_dir / name
        if not shot_path.exists() or shot_path.stat().st_size <= 1024:
            raise AssertionError(f"Missing or empty required screenshot: {shot_path}")
        screenshots.append({"filename": name, "bytes": shot_path.stat().st_size})

    summary["core_web_vitals_and_mobile"] = cwv_metrics
    summary["screenshots"] = screenshots
    summary["overall_status"] = "GO"
    output_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="TrueP&L HTTP & E2E Evidence Verifier")
    parser.add_argument("--api-url", default="http://127.0.0.1:8080")
    parser.add_argument(
        "--output",
        default="apps/web/e2e/artifacts/verification_summary.json",
    )
    parser.add_argument("--finalize-evidence", action="store_true")
    args = parser.parse_args()

    out_path = Path(args.output).resolve()
    if args.finalize_evidence:
        final_doc = finalize_e2e_evidence(out_path)
        print(
            f"[verify-truepnl] Evidence verified: {len(final_doc['screenshots'])} screenshots, "
            f"LCP={final_doc['core_web_vitals_and_mobile']['lcp_ms']}ms, "
            f"CLS={final_doc['core_web_vitals_and_mobile']['cls']}, "
            f"INP={final_doc['core_web_vitals_and_mobile']['inp_ms']}ms"
        )
        return 0

    bench = run_live_http_benchmark(args.api_url, out_path)
    aud = bench["http_benchmarks"]["audit_50_requests"]
    bot = bench["http_benchmarks"]["bot_forward_check_20_requests"]
    rol = bench["http_benchmarks"]["rollup_document_budget"]
    print(
        f"[verify-truepnl] HTTP benchmark PASS: /audit p95={aud['p95_ms']}ms (<120ms), "
        f"/bot/forward-check p95={bot['p95_ms']}ms (<5000ms), "
        f"rollup={rol['serialized_bytes']}B (<={rol['budget_max_bytes']}B)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
