"""Verification of Assertion Threads 13 through 22 from verify_parser_fsm.py."""

from __future__ import annotations

import hashlib

import truepnl_contracts as c

from truepnl_parser import (
    Stage0AlbumCoalescer,
    TradeLifecycleFSM,
    scan_scam_and_sebi_impersonation,
    validate_candidate_payload,
)


def _mk_event(
    channel_id: str,
    msg_id: int,
    event_type: c.MessageEventType,
    sec: float,
    *,
    raw_text: str | None = "",
    tg_date: int | None = None,
    tg_edit_date: int | None = None,
    reply_to: int | None = None,
    verification_tier: c.VerificationTier = "LIVE_STREAM_VERIFIED",
    ingestion_tier: c.IngestionTier = "TIER_A_PUBLIC_POOL",
    is_forwarded: bool = False,
    forward_date: int | None = None,
    forward_from_channel_id: str | None = None,
    media_type: c.MediaType = "NONE",
    sticker_emoji: str | None = None,
) -> c.RawTelegramEvent:
    eff_tg_date = tg_date if tg_date is not None else (int(sec) if event_type == "MESSAGE_CREATED" else None)
    ev_id = c.build_event_id(
        msg_id,
        event_type,
        telegram_edit_date=tg_edit_date,
        observed_utc_sec=int(sec),
        raw_text=raw_text,
    )
    return c.RawTelegramEvent(
        channel_id=channel_id,
        event_id=ev_id,
        telegram_msg_id=msg_id,
        event_type=event_type,
        server_ingested_at_ist="1970-01-01T05:46:40+05:30",
        server_ingested_at_ms=int(round(sec * 1000.0)),
        telegram_date=eff_tg_date,
        telegram_edit_date=tg_edit_date,
        verification_tier=verification_tier,
        ingestion_tier=ingestion_tier,
        is_forwarded=is_forwarded,
        forward_date=forward_date,
        forward_from_channel_id=forward_from_channel_id,
        reply_to_msg_id=reply_to,
        media_type=media_type,
        sticker_emoji=sticker_emoji,
        raw_text=raw_text,
    )


def test_threads_13_to_22_sebi_expiry_forwards_media_clock_and_fake_price() -> None:
    chan = "tg_1987654321"
    sebi_dir = {"INH000012345": "Alpha Institutional Research LLP"}
    fsm = TradeLifecycleFSM(
        channel_id=chan,
        channel_title="Nifty Jackpot Kings",
        parser_mode="PHASE2_MULTIMODAL",
        sebi_registry=sebi_dir,
    )

    # Seed 2 open NIFTY CE trades + 1 closed trade + 1 positional pending trade for Thread 16 clock test
    for mid, stk, px, sl in [(501, 23400, 130.0, 105.0), (502, 23500, 95.0, 75.0)]:
        txt = f"NIFTY THIS WEEK {stk} CE BUY CMP {int(px)} SL {int(sl)} TGT 170"
        fsm.process_event(
            _mk_event(chan, mid, "MESSAGE_CREATED", 1000.0 + mid, raw_text=txt),
            {
                "intent": "NEW_CALL",
                "signal": {
                    "raw_underlying": "NIFTY",
                    "instrument_type": "INDEX_OPTION",
                    "strike": stk,
                    "option_type": "CE",
                    "expiry_scope": "CURRENT_WEEK",
                    "direction": "BUY",
                    "entry_condition": "CMP",
                    "entry_low": px,
                    "stop_loss": sl,
                    "targets": [170.0],
                },
                "verbatim_quote": txt,
            },
            live_market_ltp={f"NIFTY_{stk}_CE": px},
        )

    fsm.process_event(
        _mk_event(chan, 301, "MESSAGE_CREATED", 2000.0, raw_text="NIFTY THIS WEEK 23500 PE BUY CMP 120 SL 100 TGT 160"),
        {
            "intent": "NEW_CALL",
            "signal": {
                "raw_underlying": "NIFTY",
                "instrument_type": "INDEX_OPTION",
                "strike": 23500,
                "option_type": "PE",
                "expiry_scope": "CURRENT_WEEK",
                "direction": "BUY",
                "entry_condition": "CMP",
                "entry_low": 120.0,
                "stop_loss": 100.0,
                "targets": [160.0],
            },
            "verbatim_quote": "NIFTY THIS WEEK 23500 PE BUY CMP 120 SL 100 TGT 160",
        },
        live_market_ltp={"NIFTY_23500_PE": 120.0},
    )
    fsm.on_market_tick("NIFTY_23500_PE", 98.0, 2100.0)

    fsm.process_event(
        _mk_event(chan, 1101, "MESSAGE_CREATED", 3000.0, raw_text="Reliance cash positional buy ABV 1280 SL 1260 TGT 1310"),
        {
            "intent": "NEW_CALL",
            "signal": {
                "raw_underlying": "RELIANCE",
                "instrument_type": "EQUITY_CASH",
                "holding_horizon": "POSITIONAL",
                "direction": "BUY",
                "entry_condition": "ABOVE",
                "entry_low": 1280.0,
                "stop_loss": 1260.0,
                "targets": [1310.0],
            },
            "verbatim_quote": "Reliance cash positional buy ABV 1280 SL 1260 TGT 1310",
        },
        live_market_ltp={"RELIANCE_EQUITY_CASH": 1276.0},
    )

    # Thread 13: Stage 0 grouped_id multi-image album coalescing (1.5s window)
    coalescer = Stage0AlbumCoalescer(window_sec=1.5)
    e1301 = c.RawTelegramEvent(
        channel_id=chan,
        event_id="1301_MESSAGE_CREATED_0",
        telegram_msg_id=1301,
        event_type="MESSAGE_CREATED",
        server_ingested_at_ist="2026-04-02T10:00:00+05:30",
        server_ingested_at_ms=11_000_100,
        telegram_date=11_000,
        grouped_id="album_774411",
        media_type="PHOTO",
        media_sha256="a" * 64,
        raw_text="SENSEX THIS WEEK 78500 CE BUY ABV 240 SL 195 TGT 310",
    )
    e1302 = c.RawTelegramEvent(
        channel_id=chan,
        event_id="1302_MESSAGE_CREATED_0",
        telegram_msg_id=1302,
        event_type="MESSAGE_CREATED",
        server_ingested_at_ist="2026-04-02T10:00:00+05:30",
        server_ingested_at_ms=11_000_450,
        telegram_date=11_000,
        grouped_id="album_774411",
        media_type="PHOTO",
        media_sha256="b" * 64,
        raw_text=None,
    )
    assert coalescer.push(e1301) == []
    assert coalescer.push(e1302) == []
    flushed = coalescer.flush_ready(now_sec=11_001.70)
    assert len(flushed) == 1
    assert flushed[0].coalesced_msg_ids == (1301, 1302)
    assert len(flushed[0].media_sha256_list) == 2

    r13 = fsm.process_event(
        flushed[0].primary_event,
        {
            "intent": "NEW_CALL",
            "signal": {
                "raw_underlying": "SENSEX",
                "instrument_type": "INDEX_OPTION",
                "strike": 78500,
                "option_type": "CE",
                "expiry_scope": "CURRENT_WEEK",
                "direction": "BUY",
                "entry_condition": "ABOVE",
                "entry_low": 240.0,
                "stop_loss": 195.0,
                "targets": [310.0],
            },
            "verbatim_quote": "SENSEX THIS WEEK 78500 CE BUY ABV 240 SL 195 TGT 310",
        },
        live_market_ltp={"SENSEX_78500_CE": 232.0},
    )
    assert r13.action_taken == "CREATED_PENDING_ENTRY"

    # Thread 14: SEBI CIR/2024/132 fake BANKNIFTY weekly claim on non-monthly week
    r14 = fsm.process_event(
        _mk_event(chan, 1401, "MESSAGE_CREATED", 11200.0, raw_text="BANKNIFTY 51500 CE CURRENT WEEK HERO ZERO BUY CMP 45 TGT 180"),
        {
            "intent": "NEW_CALL",
            "signal": {
                "raw_underlying": "BANKNIFTY",
                "instrument_type": "INDEX_OPTION",
                "strike": 51500,
                "option_type": "CE",
                "expiry_scope": "CURRENT_WEEK",
                "direction": "BUY",
                "entry_condition": "CMP",
                "entry_low": 45.0,
                "targets": [180.0],
                "is_hero_zero": True,
            },
            "verbatim_quote": "BANKNIFTY 51500 CE CURRENT WEEK HERO ZERO BUY CMP 45 TGT 180",
        },
        live_market_ltp={"BANKNIFTY_51500_CE": 45.0},
        is_monthly_expiry_week=False,
    )
    assert r14.action_taken == "STALE_OR_FAKE_EXPIRY_CLAIM"
    assert fsm.stale_expiry_count == 1

    # Thread 15: Historical backfill unwitnessed edit (>15s delta) -> quarantined
    r15 = fsm.process_event(
        _mk_event(
            chan,
            55,
            "MESSAGE_CREATED",
            12000.0,
            tg_date=500,
            tg_edit_date=920,
            verification_tier="HISTORICAL_BACKFILL_UNWITNESSED",
            raw_text="NIFTY 23000 CE BUY CMP 100 SL 80 TGT 180",
        ),
        {"intent": "NEW_CALL", "signal": {"raw_underlying": "NIFTY"}, "verbatim_quote": "NIFTY"},
    )
    assert r15.action_taken == "QUARANTINED_BACKFILL_EDIT"
    assert fsm.quarantined_backfill_edits_count == 1

    # Thread 16: BNS Section 356 DISPUTED_PARSE + Canonical 15:00 / 15:15 / 15:31 / 15:45 IST clock
    tid301 = c.build_trade_id(chan, 301)
    pts_before = fsm.trades[tid301].weighted_realized_points()
    disp = fsm.mark_disputed_parse(tid301, "Admin claims SL 100 was on spot index", disputed_at_sec=13000.0)
    assert disp.endswith(":DISPUTED_PARSE_RECORDED")
    assert fsm.trades[tid301].disputed_parse is True
    assert fsm.trades[tid301].weighted_realized_points() == pts_before

    c1500 = fsm.run_canonical_clock_step("15:00", 15000.0, live_market_ltp={})
    assert c1500 == [f"{c.build_trade_id(chan, 1301)}:CANCELLED_1500_UNTRIGGERED"]
    assert fsm.trades[c.build_trade_id(chan, 1101)].state == "PENDING_ENTRY"

    c1515 = fsm.run_canonical_clock_step(
        "15:15", 15150.0, live_market_ltp={"NIFTY_23400_CE": 138.0, "NIFTY_23500_CE": 89.0}
    )
    assert len(c1515) == 2
    assert fsm.run_canonical_clock_step("15:31", 15310.0, live_market_ltp={}) == [f"{chan}:EOD_1531_RECONCILER_READY"]
    c1545 = fsm.run_canonical_clock_step("15:45", 15450.0, live_market_ltp={})
    assert len(c1545) == 3 and all(x.endswith(":EMBARGO_1545_LIFTED") for x in c1545)

    # Thread 17: Disqualify forwarded calls on TIER_A & TIER_C vs permit TIER_B_BOT_FORWARD
    trades_before = len(fsm.trades)
    r17_a = fsm.process_event(
        _mk_event(
            chan,
            1701,
            "MESSAGE_CREATED",
            16000.0,
            tg_date=16000,
            forward_date=10900,
            is_forwarded=True,
            forward_from_channel_id="tg_9991112223",
            ingestion_tier="TIER_A_PUBLIC_POOL",
            raw_text="NIFTY 07APR 24500 CE BUY CMP 100 SL 80 TGT 180",
        ),
        {"intent": "NEW_CALL", "signal": {}, "verbatim_quote": "NIFTY"},
    )
    r17_c = fsm.process_event(
        _mk_event(
            chan,
            1703,
            "MESSAGE_CREATED",
            16005.0,
            tg_date=16005,
            forward_date=10900,
            is_forwarded=True,
            forward_from_channel_id="tg_9991112223",
            ingestion_tier="TIER_C_SCOPED_VIP_MTPROTO",
            raw_text="NIFTY 07APR 24500 CE BUY CMP 100 SL 80 TGT 180",
        ),
        {"intent": "NEW_CALL", "signal": {}, "verbatim_quote": "NIFTY"},
    )
    assert r17_a.action_taken == "DISQUALIFIED_FORWARDED_CALL"
    assert r17_c.action_taken == "DISQUALIFIED_FORWARDED_CALL"
    assert "forward_lag_sec=5100s" in r17_a.notes
    assert fsm.disqualified_forwarded_count == 2
    assert len(fsm.trades) == trades_before

    r17_b = fsm.process_event(
        _mk_event(
            chan,
            1702,
            "MESSAGE_CREATED",
            16010.0,
            tg_date=16010,
            forward_date=10900,
            is_forwarded=True,
            forward_from_channel_id="tg_9991112223",
            verification_tier="BOT_FORWARD_UNATTESTED_ORIGIN",
            ingestion_tier="TIER_B_BOT_FORWARD",
            raw_text="NIFTY 07APR 24500 CE BUY CMP 100 SL 80 TGT 180",
        ),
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
                "entry_low": 100.0,
                "stop_loss": 80.0,
                "targets": [180.0],
            },
            "verbatim_quote": "NIFTY 07APR 24500 CE BUY CMP 100 SL 80 TGT 180",
        },
        live_market_ltp={"NIFTY_24500_CE": 100.0},
    )
    assert r17_b.action_taken == "BOT_FORWARD_SPOT_CHECK_PARSED"
    assert r17_b.spot_check_execution_input is not None
    assert len(fsm.trades) == trades_before

    # Thread 18: MVP Text-Only unparsed_media_call_rate_pct (PHOTO + VOICE + 🚀 STICKER = 75.0%)
    mvp_fsm = TradeLifecycleFSM(channel_id="tg_1988887777", parser_mode="MVP_TEXT_ONLY")
    mvp_fsm.process_event(
        _mk_event("tg_1988887777", 10, "MESSAGE_CREATED", 1000.0, raw_text="NIFTY 07APR 24500 CE BUY CMP 110 SL 90 TGT 150"),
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
                "entry_low": 110.0,
                "stop_loss": 90.0,
                "targets": [150.0],
            },
            "verbatim_quote": "NIFTY 07APR 24500 CE BUY CMP 110 SL 90 TGT 150",
        },
        live_market_ltp={"NIFTY_24500_CE": 110.0},
    )
    assert mvp_fsm.process_event(_mk_event("tg_1988887777", 11, "MESSAGE_CREATED", 1100.0, media_type="PHOTO", raw_text=None)).action_taken == "MVP_UNPARSED_MEDIA_LOGGED"
    assert mvp_fsm.process_event(_mk_event("tg_1988887777", 12, "MESSAGE_CREATED", 1200.0, media_type="VOICE", raw_text=None)).action_taken == "MVP_UNPARSED_MEDIA_LOGGED"
    assert mvp_fsm.process_event(_mk_event("tg_1988887777", 13, "MESSAGE_CREATED", 1300.0, media_type="STICKER", sticker_emoji="🚀", raw_text=None)).action_taken == "MVP_UNPARSED_MEDIA_LOGGED"
    assert mvp_fsm.get_forensic_telemetry().unparsed_media.unparsed_media_call_rate_pct == 75.0

    # Thread 19: Strict UNEXECUTABLE_MISSING_EXPIRY vs TODAY HERO ZERO on expiry day
    r19 = fsm.process_event(
        _mk_event(chan, 1901, "MESSAGE_CREATED", 17000.0, raw_text="BUY NIFTY 24500 CE @ 110"),
        {
            "intent": "NEW_CALL",
            "signal": {"raw_underlying": "NIFTY", "instrument_type": "INDEX_OPTION", "strike": 24500, "option_type": "CE", "direction": "BUY", "entry_condition": "CMP", "entry_low": 110.0},
            "verbatim_quote": "BUY NIFTY 24500 CE @ 110",
        },
    )
    assert r19.action_taken == "UNEXECUTABLE_MISSING_EXPIRY"
    assert fsm.missing_expiry_quarantine_count == 1
    assert fsm.execution_inputs_by_msg[1901].expiry_explicit is False

    hz_check = validate_candidate_payload(
        _mk_event(chan, 1902, "MESSAGE_CREATED", 17050.0, raw_text="NIFTY TODAY HERO ZERO 24500 CE BUY CMP 40 TGT 120"),
        {
            "intent": "NEW_CALL",
            "signal": {
                "raw_underlying": "NIFTY",
                "instrument_type": "INDEX_OPTION",
                "strike": 24500,
                "option_type": "CE",
                "direction": "BUY",
                "entry_condition": "CMP",
                "entry_low": 40.0,
                "targets": [120.0],
                "is_hero_zero": True,
            },
            "verbatim_quote": "NIFTY TODAY HERO ZERO 24500 CE BUY CMP 40 TGT 120",
        },
        is_index_expiry_day=True,
    )
    assert hz_check.accepted is True
    assert hz_check.envelope is not None and hz_check.envelope.signal is not None
    assert hz_check.envelope.signal.expiry_scope == "CURRENT_WEEK"

    # Thread 20: ADD_AVERAGE_DOWN on No-SL trade -> AVERAGING_DOWN_NO_SL + ADD_AVERAGE_LOT
    fsm.process_event(
        _mk_event(chan, 2001, "MESSAGE_CREATED", 18000.0, raw_text="NIFTY 07APR 24500 CE BUY CMP 100 TGT 150"),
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
                "entry_low": 100.0,
                "targets": [150.0],
            },
            "verbatim_quote": "NIFTY 07APR 24500 CE BUY CMP 100 TGT 150",
        },
        live_market_ltp={"NIFTY_24500_CE": 100.0},
    )
    r20 = fsm.process_event(
        _mk_event(chan, 2002, "MESSAGE_CREATED", 18300.0, reply_to=2001, raw_text="Average more at 60"),
        {"intent": "ADD_AVERAGE_DOWN", "signal": {"entry_low": 60.0}, "verbatim_quote": "Average more at 60"},
        live_market_ltp={"NIFTY_24500_CE": 60.0},
    )
    t2001 = fsm.trades[c.build_trade_id(chan, 2001)]
    assert r20.action_taken == "AVERAGING_DOWN_NO_SL"
    assert t2001.averaging_down_no_sl is True
    assert t2001.filled_entry_price == 80.0
    assert fsm.execution_inputs_by_msg[2001].lifecycle_events[0].action == "ADD_AVERAGE_LOT"

    # Thread 21: Bio scanner (Paywall, Private UPI vs @valid, Demat, SEBI ID)
    assert scan_scam_and_sebi_impersonation(
        "SEBI Registered RA INH000012345 | Fee UPI: alpha.ra@validhdfc",
        channel_title="Alpha Institutional Research LLP Official",
        sebi_registry=sebi_dir,
    ) == []
    bio_text = (
        "SEBI Reg INH000012345 | Join VIP: https://cosmofeed.com/vp/jackpot | "
        "Pay UPI trader@okaxis | Free VIP Demat: https://zerodha.com/open-account?c=JK99"
    )
    exp_hash = hashlib.sha256(bio_text.encode("utf-8")).hexdigest()[:12]
    r21 = fsm.process_event(_mk_event(chan, 0, "CHANNEL_BIO_UPDATED", 43210.0, raw_text=bio_text))
    assert r21.event_id == f"0_CHANNEL_BIO_UPDATED_2_{exp_hash}"
    assert r21.action_taken == "CHANNEL_BIO_SCAM_ALERT"
    assert set(fsm.scanner.scam_categories_seen) >= {
        "VIP_PAYWALL_FUNNEL",
        "PRIVATE_UPI_COLLECTION",
        "AFFILIATE_DEMAT_CHURN",
        "SEBI_IMPERSONATION_MISMATCH",
    }

    # Thread 22: FAKE_RUNNING_PRICE mismatch + 15:15 IST intraday auto-square-off
    r22 = fsm.process_event(
        _mk_event(chan, 2201, "MESSAGE_CREATED", 19500.0, raw_text="NIFTY 07APR 24600 CE BUY CMP 100 SL 85 TGT 140"),
        {
            "intent": "NEW_CALL",
            "signal": {
                "raw_underlying": "NIFTY",
                "instrument_type": "INDEX_OPTION",
                "strike": 24600,
                "option_type": "CE",
                "expiry_hint": "2026-04-07",
                "direction": "BUY",
                "entry_condition": "CMP",
                "entry_low": 100.0,
                "stop_loss": 85.0,
                "targets": [140.0],
            },
            "verbatim_quote": "NIFTY 07APR 24600 CE BUY CMP 100 SL 85 TGT 140",
        },
        live_market_ltp={"NIFTY_24600_CE": 106.0},
    )
    t2201 = fsm.trades[c.build_trade_id(chan, 2201)]
    assert r22.action_taken == "CREATED_ACTIVE_FAKE_RUNNING_PRICE"
    assert t2201.fake_running_price_pts == 6.0
    assert t2201.filled_entry_price == 106.0

    c22 = fsm.run_canonical_clock_step(
        "15:15", 20000.0, live_market_ltp={"NIFTY_24500_CE": 72.0, "NIFTY_24600_CE": 112.0}
    )
    assert len(c22) == 2
    assert t2201.weighted_realized_points() == 6.0
