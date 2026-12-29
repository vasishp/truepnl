from __future__ import annotations

from pathlib import Path
import json

import pytest
from pydantic import ValidationError

import truepnl_contracts as c


SCHEMAS_DIR = Path(__file__).resolve().parents[1] / "schemas"
PARITY_FIXTURES_PATH = SCHEMAS_DIR / "parity_samples.json"


def test_six_hour_slot_integer_division() -> None:
    assert c.compute_six_hour_slot(0) == 0
    assert c.compute_six_hour_slot(21599) == 0
    assert c.compute_six_hour_slot(21600) == 1
    assert c.compute_six_hour_slot(1743919800) == 1743919800 // 21600
    # Ensure slot is never multiplied back by 21600
    assert c.compute_six_hour_slot(1743919800) < 1_000_000


def test_channel_id_normalization_and_validation() -> None:
    assert c.normalize_channel_id(-1001987654321) == "tg_1987654321"
    assert c.normalize_channel_id("-1001845120987") == "tg_1845120987"
    assert c.normalize_channel_id("tg_1770043210") == "tg_1770043210"
    assert c.normalize_channel_id(1600000001) == "tg_1600000001"
    with pytest.raises(ValueError):
        c.normalize_channel_id(0)
    with pytest.raises(ValueError):
        c.normalize_channel_id("tg_123")  # fewer than 5 digits


def test_deterministic_event_signal_and_trade_ids() -> None:
    assert c.build_event_id(1001, "MESSAGE_CREATED") == "1001_MESSAGE_CREATED_0"
    assert (
        c.build_event_id(1002, "MESSAGE_EDITED", telegram_edit_date=1743500100)
        == "1002_MESSAGE_EDITED_1743500100"
    )
    assert c.build_event_id(1002, "MESSAGE_DELETED") == "1002_MESSAGE_DELETED_0"
    assert c.build_event_id(0, "AUDIT_GAP_DETECTED", pts=1085) == "0_AUDIT_GAP_DETECTED_1085"

    bio_eid = c.build_event_id(
        0,
        "CHANNEL_BIO_UPDATED",
        observed_utc_sec=1743480000,
        raw_text="SEBI Reg RA INH000008421 | UPI: alphadesk.ra@validhdfc",
    )
    expected_slot = 1743480000 // 21600
    assert bio_eid.startswith(f"0_CHANNEL_BIO_UPDATED_{expected_slot}_")
    assert len(bio_eid.split("_")[-1]) == 12

    assert c.build_signal_id(1001, 1) == "1001_v1"
    assert c.build_trade_id("tg_1987654321", 1001, 1) == "trd_tg_1987654321_1001_v1"


def test_bns356_forbidden_patterns_and_statutory_disclaimer() -> None:
    # Statutory disclaimer contains "fraud-detection", which MUST be permitted
    assert "fraud-detection" in c.STATUTORY_DISCLAIMER_TEXT
    assert c.find_bns356_violations(c.STATUTORY_DISCLAIMER_TEXT) == []
    assert c.find_bns356_violations("Independent fraud-audit telemetry report.") == []

    # Subjective epithets and standalone "fraud" MUST be flagged
    forbidden_samples = [
        "This tipster is a scammer.",
        "Known scammers running VIP rooms.",
        "Report this fraudster immediately.",
        "Criminal conduct on Telegram.",
        "Crook admin deleted calls.",
        "Thief took subscription money.",
        "Classic conman funnel.",
        "Exposed fake advisor channel.",
        "Admin caught lying about SL.",
        "Pure securities fraud in chat.",
    ]
    for sample in forbidden_samples:
        violations = c.find_bns356_violations(sample)
        assert len(violations) >= 1, f"Expected violation on: {sample}"


def test_bot_check_presets_cover_blueprint_and_real_corpus_bns356_clean() -> None:
    assert len(c.BOT_CHECK_PRESETS) >= 10
    core = [p for p in c.BOT_CHECK_PRESETS if p.group == "CORE_BLUEPRINT"]
    corpus = [p for p in c.BOT_CHECK_PRESETS if p.group == "REAL_CORPUS"]
    assert len(core) == 4
    assert len(corpus) >= 6

    all_raw_texts = "\n".join(p.raw_text for p in c.BOT_CHECK_PRESETS)
    assert "NIFTY 25300 ce Buy above 115 TARGET: paid SL: paid" in all_raw_texts
    assert "SENSEX 82800 CE ABOVE - 400 TRG - 420/450/470+++ SL - PIAD WAIT FOR LEVEL" in all_raw_texts
    assert "FOR BEST ACCOUNT HANDLING SERVICE DM - https://wa.me/919000000000" in all_raw_texts
    assert "HEROMOTORS" in all_raw_texts
    assert "180 TO 310 ALL TARGET DONE JACKPOT TRADE #DEMO TRADE" in all_raw_texts
    assert "Conviction Delivery Idea BUY INDUSINDBK CMP 1015.25 SL 974 TGT 1098.65" in all_raw_texts

    for preset in c.BOT_CHECK_PRESETS:
        assert c.find_bns356_violations(preset.label) == []
        assert c.find_bns356_violations(preset.description) == []


def test_exported_json_schemas_and_parity_samples_exist_and_validate() -> None:
    expected_schema_files = [
        "StatutoryCostBreakdown.schema.json",
        "RupeeSimulator100k.schema.json",
        "ThreeLineSeriesPoint.schema.json",
        "ForensicScorecard5Badges.schema.json",
        "UnparsedMediaTelemetry.schema.json",
        "ChannelSummaryCard.schema.json",
        "AuditedTradeRow.schema.json",
        "ChannelAuditApiResponse.schema.json",
        "ArchivedEventProofItem.schema.json",
        "TradeTamperAndCostProof.schema.json",
        "BotForwardCheckRequest.schema.json",
        "BotQuickCheckResponse.schema.json",
        "SanitizedChannelOption.schema.json",
        "QrSessionStatusResponse.schema.json",
        "RawTelegramEvent.schema.json",
        "MarketBar.schema.json",
        "SebiRegistryEntry.schema.json",
        "SeedChannelBundle.schema.json",
        "TradeLedgerRecord.schema.json",
        "BotCheckPreset.schema.json",
    ]
    for fname in expected_schema_files:
        fpath = SCHEMAS_DIR / fname
        assert fpath.is_file(), f"Missing exported JSON schema: {fname}"
        loaded = json.loads(fpath.read_text(encoding="utf-8"))
        assert isinstance(loaded, dict) and ("properties" in loaded or "oneOf" in loaded or "anyOf" in loaded or "$defs" in loaded)

    assert PARITY_FIXTURES_PATH.is_file(), "Missing parity_samples.json for TS Zod cross-validation"
    samples = json.loads(PARITY_FIXTURES_PATH.read_text(encoding="utf-8"))
    # Round-trip validate all Python Pydantic models from parity_samples.json
    c.ChannelSummaryCard.model_validate(samples["channel_summary_card"])
    c.validate_channel_audit_response(samples["audit_populated"])
    c.validate_channel_audit_response(samples["audit_empty"])
    c.TradeTamperAndCostProof.model_validate(samples["trade_proof"])
    c.BotForwardCheckRequest.model_validate(samples["bot_request"])
    c.validate_bot_quick_check_response(samples["bot_settled"])
    c.validate_bot_quick_check_response(samples["bot_embargoed"])
    c.validate_bot_quick_check_response(samples["bot_scam"])
    for q_key in ("qr_awaiting", "qr_scanned", "qr_bound", "qr_expired", "qr_flood"):
        c.validate_qr_session_status(samples[q_key])

    with pytest.raises(ValidationError):
        bad = dict(samples["channel_summary_card"])
        bad["channel_id"] = "invalid_channel"
        c.ChannelSummaryCard.model_validate(bad)
