"""Additional edge-case tests: Devanagari Hindi tips, AUDIT_GAP_DETECTED, 15:29 expiry settle,
ungrounded number rejection, cancel/modify transitions, and Vertex vs API-key client selection.
"""

from __future__ import annotations

import pytest
import truepnl_contracts as c

from truepnl_parser import (
    DeterministicFixtureExtractor,
    TradeLifecycleFSM,
    VertexGeminiTextExtractor,
    parse_heuristic_message,
)


def _mk_event(
    channel_id: str,
    msg_id: int,
    event_type: c.MessageEventType,
    sec: float,
    *,
    raw_text: str | None = "",
    reply_to: int | None = None,
) -> c.RawTelegramEvent:
    ev_id = c.build_event_id(msg_id, event_type, observed_utc_sec=int(sec), raw_text=raw_text)
    return c.RawTelegramEvent(
        channel_id=channel_id,
        event_id=ev_id,
        telegram_msg_id=msg_id,
        event_type=event_type,
        server_ingested_at_ist="1970-01-01T05:46:40+05:30",
        server_ingested_at_ms=int(round(sec * 1000.0)),
        telegram_date=int(sec),
        reply_to_msg_id=reply_to,
        raw_text=raw_text,
    )


def test_devanagari_hindi_and_hinglish_mixed_parsing() -> None:
    env = parse_heuristic_message("निफ्टी 07APR 24500 CE खरीदें CMP 118 SL 92 TGT 150/175")
    assert env.intent == "NEW_CALL"
    assert env.signal is not None
    assert env.signal.raw_underlying == "NIFTY"
    assert env.signal.direction == "BUY"
    assert env.signal.strike == 24500.0
    assert env.signal.option_type == "CE"
    assert env.signal.contract_expiry == "2026-04-07"
    assert env.signal.entry_low == 118.0
    assert env.signal.stop_loss == 92.0
    assert env.signal.targets == [150.0, 175.0]

    bnf_env = parse_heuristic_message("बैंकनिफ्टी APR MONTHLY 51500 PE बेचें CMP 240 SL 285 TGT 170")
    assert bnf_env.intent == "NEW_CALL"
    assert bnf_env.signal is not None
    assert bnf_env.signal.raw_underlying == "BANKNIFTY"
    assert bnf_env.signal.direction == "SELL"
    assert bnf_env.signal.expiry_scope == "MONTHLY"


def test_audit_gap_1529_expiry_settle_cancel_and_ungrounded_rejection() -> None:
    chan = "tg_1987654321"
    extractor = DeterministicFixtureExtractor()
    fsm = TradeLifecycleFSM(chan, extractor=extractor)

    # 1. AUDIT_GAP_DETECTED sets has_stream_gap_warning=True
    gap_evt = c.RawTelegramEvent(
        channel_id=chan,
        event_id="0_AUDIT_GAP_DETECTED_1085",
        telegram_msg_id=0,
        event_type="AUDIT_GAP_DETECTED",
        server_ingested_at_ist="2026-04-02T11:00:00+05:30",
        server_ingested_at_ms=1775107800000,
        pts=1085,
    )
    r_gap = fsm.process_event(gap_evt)
    assert r_gap.action_taken == "AUDIT_GAP_DETECTED"
    assert fsm.get_forensic_telemetry().has_stream_gap_warning is True

    # 2. Ungrounded hallucinated number rejected
    r_ungrounded = fsm.process_event(
        _mk_event(chan, 801, "MESSAGE_CREATED", 1000.0, raw_text="BUY NIFTY 07APR 24500 CE CMP 120 SL 95 TGT 160"),
        {
            "intent": "NEW_CALL",
            "signal": {
                "raw_underlying": "NIFTY",
                "instrument_type": "INDEX_OPTION",
                "strike": 24500,
                "option_type": "CE",
                "expiry_hint": "2026-04-07",
                "direction": "BUY",
                "entry_condition": "CMP",
                "entry_low": 120.0,
                "stop_loss": 88.0,  # 88.0 does NOT appear in raw_text!
                "targets": [160.0],
            },
            "verbatim_quote": "BUY NIFTY 07APR 24500 CE CMP 120",
        },
    )
    assert r_ungrounded.action_taken == "REJECTED_UNGROUNDED_EXTRACTION"
    assert "UNGROUNDED_NUMBER:88.0" in r_ungrounded.notes

    # 3. Pending ABOVE call -> CANCEL_UNTRIGGERED
    fsm.process_event(
        _mk_event(chan, 802, "MESSAGE_CREATED", 1100.0, raw_text="BUY NIFTY 07APR 24500 CE ABOVE 130 SL 105 TGT 170"),
        live_market_ltp={"NSE_FO|NIFTY|2026-04-07|24500|CE": 122.0},
    )
    r_cancel = fsm.process_event(
        _mk_event(chan, 803, "MESSAGE_CREATED", 1150.0, reply_to=802, raw_text="Cancel order avoid entry"),
    )
    assert r_cancel.action_taken == "TRADE_CANCELLED"
    assert fsm.trades[c.build_trade_id(chan, 802)].state == "CANCELLED"
    assert fsm.execution_inputs_by_msg[802].lifecycle_events[0].action == "CANCEL_UNTRIGGERED"

    # 4. BTST call -> UPDATE_SL_TARGET -> 15:29 Tuesday expiry force settle
    fsm.process_event(
        _mk_event(chan, 804, "MESSAGE_CREATED", 1200.0, raw_text="BTST BUY NIFTY 07APR 24600 CE CMP 110 SL 85 TGT 160"),
        live_market_ltp={"NSE_FO|NIFTY|2026-04-07|24600|CE": 110.0},
    )
    r_upd = fsm.process_event(
        _mk_event(chan, 805, "MESSAGE_CREATED", 1260.0, reply_to=804, raw_text="Trail SL to 102"),
        live_market_ltp={"NSE_FO|NIFTY|2026-04-07|24600|CE": 124.0},
    )
    assert r_upd.action_taken == "UPDATED_SL"
    tid804 = c.build_trade_id(chan, 804)
    assert fsm.trades[tid804].active_stop_loss == 102.0

    # Cancel on ALREADY_ACTIVE trade is rejected
    r_cancel_active = fsm.process_event(
        _mk_event(chan, 806, "MESSAGE_CREATED", 1270.0, reply_to=804, raw_text="Cancel order"),
    )
    assert r_cancel_active.action_taken == "CANCEL_REJECTED_ALREADY_ACTIVE"

    # 15:29 force-settle closes expiring BTST derivative
    inst_804 = "NSE_FO|NIFTY|2026-04-07|24600|CE"
    c1529 = fsm.run_canonical_clock_step(
        "15:29",
        15290.0,
        live_market_ltp={inst_804: 132.0},
        expiring_instrument_keys=frozenset({inst_804}),
    )
    assert c1529 == [f"{tid804}:EXPIRY_1529_FORCE_SETTLE@132.0"]
    assert fsm.trades[tid804].weighted_realized_points() == 22.0

    with pytest.raises(ValueError, match="Unsupported canonical clock step"):
        fsm.run_canonical_clock_step("14:00", 14000.0, live_market_ltp={})


def test_vertex_extractor_client_initialization_modes(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: list[dict[str, object]] = []

    class _FakeClient:
        def __init__(self, **kwargs: object) -> None:
            captured.append(dict(kwargs))

    import truepnl_parser.gemini_extractor as ge_mod

    monkeypatch.setattr(ge_mod.genai, "Client", _FakeClient)

    # 1. Default without GEMINI_API_KEY -> vertexai=True, location="asia-south1"
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "truepnl-mumbai-test")
    ext_vertex = VertexGeminiTextExtractor()
    assert ext_vertex.vertexai is True
    assert captured[-1] == {
        "vertexai": True,
        "project": "truepnl-mumbai-test",
        "location": "asia-south1",
    }

    # 2. With GEMINI_API_KEY set -> Paid-tier API key mode
    monkeypatch.setenv("GEMINI_API_KEY", "test-paid-tier-key")
    ext_key = VertexGeminiTextExtractor()
    assert ext_key.vertexai is False
    assert captured[-1] == {"api_key": "test-paid-tier-key"}
