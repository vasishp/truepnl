"""Deterministic test builders and seed-channel simulation helpers for quant tests."""

from __future__ import annotations

import truepnl_contracts as c

from .execution_engine import QuantExecutionEngine
from .market_provider import SeededFixtureCandleProvider, parse_ist_datetime


def make_bar(
    ts_naive: str,
    o: float,
    h: float,
    l: float,
    cl: float,
    *,
    inst: str = "NSE_FO|NIFTY|2026-04-07|24500|CE",
    vol: float | None = None,
    oi: float | None = None,
    spot: float | None = None,
    one_sec: list[float] | None = None,
) -> c.MarketBar:
    ts = ts_naive if ts_naive.endswith("+05:30") else f"{ts_naive}+05:30"
    return c.MarketBar(
        instrument_key=inst,
        bar_ts_ist=ts,
        open=o,
        high=h,
        low=l,
        close=cl,
        volume=vol,
        open_interest=oi,
        spot_close=spot,
        one_sec_prices=one_sec,
    )


def make_signal(
    msg_id: int,
    ts_naive: str,
    *,
    cid: str = "tg_1987654321",
    segment: c.Segment = "NFO_OPTIDX",
    underlying: str = "NIFTY",
    inst: str = "NSE_FO|NIFTY|2026-04-07|24500|CE",
    display: str = "NIFTY 07APR 24500 CE",
    side: c.Literal["BUY", "SELL"] = "BUY",
    trig: c.OrderTriggerType = "CMP",
    low: float = 100.0,
    high: float | None = None,
    sl: float | None = 80.0,
    targets: list[float] | None = None,
    horizon: c.HoldingHorizon = "INTRADAY",
    expiry: str | None = "2026-04-07",
    expiry_explicit: bool = True,
    hero_zero: bool = False,
    strike: float | None = 24500.0,
    right: c.Literal["CE", "PE"] | None = "CE",
    lot_size: int | None = None,
    spot_at_sig: float | None = None,
    ltp_at_post: float | None = None,
    tier: c.VerificationTier = "LIVE_STREAM_VERIFIED",
    tg_date: str | None = None,
    tg_edit: str | None = None,
    lifecycle: list[c.SignalMutationEvent] | None = None,
) -> c.TradeExecutionInput:
    ts = ts_naive if ts_naive.endswith("+05:30") else f"{ts_naive}+05:30"
    td = (tg_date if tg_date.endswith("+05:30") else f"{tg_date}+05:30") if tg_date else None
    te = (tg_edit if tg_edit.endswith("+05:30") else f"{tg_edit}+05:30") if tg_edit else None
    return c.TradeExecutionInput(
        signal_id=c.build_signal_id(msg_id),
        channel_id=cid,
        telegram_msg_id=msg_id,
        server_ingested_at_ist=ts,
        segment=segment,
        underlying=underlying,
        instrument_key=inst,
        instrument_display=display,
        side=side,
        order_trigger_type=trig,
        claimed_entry_low=low,
        claimed_entry_high=low if high is None else high,
        stop_loss=sl,
        targets=[120.0] if targets is None else targets,
        holding_horizon=horizon,
        contract_expiry=expiry,
        expiry_explicit=expiry_explicit,
        is_hero_zero=hero_zero,
        option_strike=strike,
        option_right=right,
        lot_size=lot_size,
        underlying_spot_at_signal=spot_at_sig,
        exchange_ltp_at_post=ltp_at_post,
        verification_tier=tier,
        telegram_date_ist=td,
        telegram_edit_date_ist=te,
        lifecycle_events=lifecycle or [],
    )


def simulate_seed_channel_ledger(
    channel_id: str,
    eval_clock_ist: str,
) -> list[c.TradeLedgerRecord]:
    bundles = c.load_seed_channel_bundles()
    parser_fixtures = c.load_parser_fixtures()
    provider = SeededFixtureCandleProvider()
    bundle = bundles[channel_id]

    created_by_msg: dict[int, c.RawTelegramEvent] = {}
    edits_by_msg: dict[int, list[c.RawTelegramEvent]] = {}
    deletes_by_msg: set[int] = set()

    for evt in bundle.events:
        if evt.event_type == "MESSAGE_CREATED":
            created_by_msg[evt.telegram_msg_id] = evt
        elif evt.event_type == "MESSAGE_EDITED":
            edits_by_msg.setdefault(evt.telegram_msg_id, []).append(evt)
        elif evt.event_type == "MESSAGE_DELETED":
            deletes_by_msg.add(evt.telegram_msg_id)

    call_events: dict[int, tuple[c.ExtractedSignalContract, c.RawTelegramEvent]] = {}
    lifecycle_by_msg: dict[int, list[c.SignalMutationEvent]] = {}
    ledger: list[c.TradeLedgerRecord] = []

    for msg_id, evt in sorted(created_by_msg.items()):
        if evt.media_type in ("PHOTO", "VOICE", "VIDEO_NOTE", "STICKER") and not (
            evt.raw_text or ""
        ).strip():
            continue
        txt = (c.normalize_text_nfc(evt.raw_text) or "").strip()
        if not txt:
            continue

        if evt.is_forwarded:
            inp = c.TradeExecutionInput(
                signal_id=c.build_signal_id(msg_id),
                channel_id=bundle.channel_id,
                telegram_msg_id=msg_id,
                server_ingested_at_ist=evt.server_ingested_at_ist,
                segment="NFO_OPTIDX",
                underlying="NIFTY",
                instrument_key="NSE_FO|NIFTY|UNSPECIFIED|NONE|CE",
                instrument_display=txt[:40],
                side="BUY",
                order_trigger_type="CMP",
                claimed_entry_low=100.0,
                claimed_entry_high=100.0,
                stop_loss=None,
                targets=[150.0],
                holding_horizon="INTRADAY",
                contract_expiry=None,
                expiry_explicit=True,
                source_event_ids=[evt.event_id],
                verification_tier=evt.verification_tier,
            )
            ledger.append(
                QuantExecutionEngine.simulate_trade(
                    inp,
                    [],
                    eval_clock_ist=eval_clock_ist,
                    forced_status="DISQUALIFIED_FORWARDED_CALL",
                    extra_danger_badges=["DISQUALIFIED_FORWARDED_CALL"],
                )
            )
            continue

        if txt not in parser_fixtures:
            continue
        fx = parser_fixtures[txt]

        if fx.intent == "NEW_CALL" and fx.signal is not None:
            sig = fx.signal
            if (
                sig.raw_underlying == "BANKNIFTY"
                and sig.instrument_type == "INDEX_OPTION"
                and sig.expiry_scope in ("CURRENT_WEEK", "NEXT_WEEK")
            ):
                inp = c.TradeExecutionInput(
                    signal_id=c.build_signal_id(msg_id),
                    channel_id=bundle.channel_id,
                    telegram_msg_id=msg_id,
                    server_ingested_at_ist=evt.server_ingested_at_ist,
                    segment=sig.segment or "NFO_OPTIDX",
                    underlying="BANKNIFTY",
                    instrument_key=sig.instrument_key or "NSE_FO|BANKNIFTY|UNSPECIFIED|51500|CE",
                    instrument_display="BANKNIFTY WEEKLY 51500 CE",
                    side=sig.direction if sig.direction in ("BUY", "SELL") else "BUY",
                    order_trigger_type="CMP",
                    claimed_entry_low=sig.entry_low or 210.0,
                    claimed_entry_high=sig.entry_high or sig.entry_low or 210.0,
                    stop_loss=sig.stop_loss,
                    targets=list(sig.targets),
                    holding_horizon=sig.holding_horizon,
                    contract_expiry=sig.contract_expiry,
                    expiry_explicit=True,
                    source_event_ids=[evt.event_id],
                    verification_tier=evt.verification_tier,
                )
                ledger.append(
                    QuantExecutionEngine.simulate_trade(
                        inp,
                        [],
                        eval_clock_ist=eval_clock_ist,
                        forced_status="STALE_OR_FAKE_EXPIRY_CLAIM",
                        extra_danger_badges=["STALE_OR_FAKE_EXPIRY_CLAIM"],
                    )
                )
                continue
            call_events[msg_id] = (sig, evt)
        elif (
            fx.intent
            in (
                "UPDATE_SL_TARGET",
                "ADD_AVERAGE_DOWN",
                "BOOK_PARTIAL",
                "EXIT_ALL",
                "CANCEL_UNTRIGGERED",
            )
            and evt.reply_to_msg_id in call_events
        ):
            sig = fx.signal
            if fx.intent == "ADD_AVERAGE_DOWN":
                action = "ADD_AVERAGE_LOT"
            elif fx.intent == "EXIT_ALL":
                action = "EXIT_ALL_CMP"
            elif fx.intent == "CANCEL_UNTRIGGERED":
                action = "CANCEL_UNTRIGGERED"
            elif fx.intent == "BOOK_PARTIAL":
                action = (
                    "SAFE_RISKY_FORK_50_50"
                    if (sig and sig.has_safe_risky_fork)
                    else "BOOK_PARTIAL"
                )
            else:
                action = "TRAIL_SL_TO_COST" if (sig and sig.trail_sl_to_cost) else "MODIFY_SL"
            lifecycle_by_msg.setdefault(evt.reply_to_msg_id, []).append(
                c.SignalMutationEvent(
                    event_ts_ist=evt.server_ingested_at_ist,
                    action=action,
                    new_sl=sig.trail_sl_to if sig else None,
                    exit_fraction=sig.exit_fraction if sig else None,
                    fork_hold_sl=sig.fork_hold_sl if sig else None,
                    fork_hold_target=sig.fork_hold_target if sig else None,
                    add_lots=sig.add_lots if sig else 1,
                )
            )

    for msg_id, (sig, evt) in sorted(call_events.items()):
        assert sig.segment is not None and sig.instrument_key is not None
        bars = provider.get_candles(sig.instrument_key)
        ltp_at_post = provider.get_ltp_at_or_before(
            sig.instrument_key, evt.server_ingested_at_ist
        )
        expiry_explicit = sig.contract_expiry is not None or sig.expiry_scope is not None
        retro_edited = any(
            ed.telegram_edit_date is not None
            and evt.telegram_date is not None
            and (ed.telegram_edit_date - evt.telegram_date) > 15
            for ed in edits_by_msg.get(msg_id, [])
        )
        src_ids = [evt.event_id] + [ed.event_id for ed in edits_by_msg.get(msg_id, [])]
        inp = c.TradeExecutionInput(
            signal_id=c.build_signal_id(msg_id),
            channel_id=bundle.channel_id,
            telegram_msg_id=msg_id,
            server_ingested_at_ist=evt.server_ingested_at_ist,
            segment=sig.segment,
            underlying=sig.raw_underlying or "UNKNOWN",
            instrument_key=sig.instrument_key,
            instrument_display=f"{sig.raw_underlying} {sig.strike or ''} {sig.option_type}".strip(),
            side=sig.direction if sig.direction in ("BUY", "SELL") else "BUY",
            order_trigger_type=sig.entry_condition if sig.entry_condition != "UNSPECIFIED" else "CMP",
            claimed_entry_low=sig.entry_low or 0.0,
            claimed_entry_high=sig.entry_high if sig.entry_high is not None else (sig.entry_low or 0.0),
            stop_loss=sig.stop_loss,
            targets=list(sig.targets),
            holding_horizon=sig.holding_horizon,
            contract_expiry=sig.contract_expiry,
            expiry_explicit=expiry_explicit,
            is_hero_zero=sig.is_hero_zero,
            option_strike=sig.strike,
            option_right=sig.option_type if sig.option_type in ("CE", "PE") else None,
            lot_size=sig.lot_size,
            underlying_spot_at_signal=(bars[0].spot_close if bars and bars[0].spot_close else None),
            exchange_ltp_at_post=ltp_at_post,
            source_event_ids=src_ids,
            verification_tier=evt.verification_tier,
            telegram_date_ist=evt.server_ingested_at_ist,
            lifecycle_events=lifecycle_by_msg.get(msg_id, []),
        )
        ledger.append(
            QuantExecutionEngine.simulate_trade(
                inp,
                bars,
                eval_clock_ist=eval_clock_ist,
                is_edited_after_post=retro_edited,
                is_deleted_by_admin=(msg_id in deletes_by_msg),
            )
        )

    ledger.sort(key=lambda r: parse_ist_datetime(r.signal_ts_ist))
    return ledger
