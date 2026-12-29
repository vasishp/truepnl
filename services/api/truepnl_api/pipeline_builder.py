"""Deterministic seed/archive event-to-FSM-to-execution-spec builder."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import truepnl_contracts as c
from truepnl_parser import (
    ChannelForensicTelemetry,
    IntentExtractor,
    Stage0Shield,
    TradeLifecycleFSM,
)
from truepnl_quant import MarketCandleProvider, parse_ist_datetime
from truepnl_telegram import ArchivedMessageEvent


@dataclass(frozen=True)
class SeededSpecItem:
    exec_input: c.TradeExecutionInput
    forced_status: c.ExecutionStatus | None
    extra_badges: tuple[c.DangerBadgeCode, ...]
    is_edited_after_post: bool
    is_deleted_by_admin: bool


@dataclass
class ChannelPipelineBundle:
    channel_id: c.ChannelId
    title: str
    handle: str | None
    noforwards_default: bool
    is_demo_seed: bool
    specs: list[SeededSpecItem]
    telemetry: ChannelForensicTelemetry


def archived_to_raw_event(ev: ArchivedMessageEvent) -> c.RawTelegramEvent:
    return c.RawTelegramEvent(
        channel_id=ev.channel_id,
        event_id=ev.event_id,
        telegram_msg_id=ev.telegram_msg_id,
        event_type=ev.event_type,
        server_ingested_at_ist=ev.server_ingested_at_ist,
        server_ingested_at_ms=ev.server_ingested_at_ms,
        telegram_date=ev.telegram_date,
        telegram_edit_date=ev.telegram_edit_date,
        pts=ev.pts,
        verification_tier=ev.verification_tier,
        ingestion_tier=ev.ingestion_tier,
        noforwards=ev.noforwards,
        is_forwarded=ev.is_forwarded,
        forward_date=ev.forward_date,
        forward_from_channel_id=ev.forward_from_channel_id,
        forward_from_msg_id=ev.forward_from_msg_id,
        reply_to_msg_id=ev.reply_to_msg_id,
        grouped_id=ev.grouped_id,
        media_type=ev.media_type,
        sticker_emoji=ev.sticker_emoji,
        media_sha256=ev.media_sha256,
        raw_text=ev.raw_text,
    )


def build_channel_pipeline_bundle(
    *,
    channel_id: c.ChannelId,
    title: str,
    handle: str | None,
    noforwards_default: bool,
    is_demo_seed: bool,
    raw_events: Sequence[c.RawTelegramEvent],
    extractor: IntentExtractor,
    market_bars: dict[str, list[c.MarketBar]],
    candle_provider: MarketCandleProvider,
    sebi_registry: Sequence[c.SebiRegistryEntry],
) -> ChannelPipelineBundle:
    shield = Stage0Shield(channel_title=title, sebi_registry=sebi_registry)
    for evt in raw_events:
        if evt.raw_text:
            shield.observe_text(
                evt.raw_text,
                is_bio=(evt.event_type == "CHANNEL_BIO_UPDATED"),
            )

    fsm = TradeLifecycleFSM(
        channel_id,
        channel_title=title,
        extractor=extractor,
        sebi_registry=sebi_registry,
        market_bars_by_inst=market_bars,
    )
    receipts = fsm.ingest_events(raw_events)
    telem = fsm.get_forensic_telemetry()
    edited_set = set(telem.edited_after_post_msg_ids)
    deleted_set = set(telem.deleted_msg_ids)

    specs: list[SeededSpecItem] = []
    for inp in fsm.build_trade_execution_inputs():
        ltp = inp.exchange_ltp_at_post
        if ltp is None:
            ltp = candle_provider.get_ltp_at_or_before(
                inp.instrument_key, inp.server_ingested_at_ist
            )
        enriched = (
            inp.model_copy(update={"exchange_ltp_at_post": ltp})
            if ltp != inp.exchange_ltp_at_post
            else inp
        )
        specs.append(
            SeededSpecItem(
                exec_input=enriched,
                forced_status=None,
                extra_badges=(),
                is_edited_after_post=(inp.telegram_msg_id in edited_set),
                is_deleted_by_admin=(inp.telegram_msg_id in deleted_set),
            )
        )

    raw_by_event_id = {e.event_id: e for e in raw_events}
    for rcpt in receipts:
        src_evt = raw_by_event_id.get(rcpt.event_id)
        if src_evt is None or src_evt.event_type != "MESSAGE_CREATED":
            continue
        if rcpt.action_taken == "DISQUALIFIED_FORWARDED_CALL":
            disp = (src_evt.raw_text or "Forwarded Call").strip()[:48]
            specs.append(
                SeededSpecItem(
                    exec_input=c.TradeExecutionInput(
                        signal_id=c.build_signal_id(src_evt.telegram_msg_id),
                        channel_id=channel_id,
                        telegram_msg_id=src_evt.telegram_msg_id,
                        server_ingested_at_ist=src_evt.server_ingested_at_ist,
                        segment="NFO_OPTIDX",
                        underlying="NIFTY",
                        instrument_key="NSE_FO|NIFTY|UNSPECIFIED|NONE|CE",
                        instrument_display=disp,
                        side="BUY",
                        order_trigger_type="CMP",
                        claimed_entry_low=100.0,
                        claimed_entry_high=100.0,
                        stop_loss=None,
                        targets=[150.0],
                        holding_horizon="INTRADAY",
                        contract_expiry=None,
                        expiry_explicit=True,
                        source_event_ids=[src_evt.event_id],
                        verification_tier=src_evt.verification_tier,
                    ),
                    forced_status="DISQUALIFIED_FORWARDED_CALL",
                    extra_badges=("DISQUALIFIED_FORWARDED_CALL",),
                    is_edited_after_post=False,
                    is_deleted_by_admin=(src_evt.telegram_msg_id in deleted_set),
                )
            )
        elif rcpt.action_taken == "STALE_OR_FAKE_EXPIRY_CLAIM":
            cand = extractor.extract(
                src_evt.raw_text or "",
                channel_id=channel_id,
                telegram_msg_id=src_evt.telegram_msg_id,
            )
            sig = cand.signal
            u_name = sig.raw_underlying if (sig and sig.raw_underlying) else "BANKNIFTY"
            strike_val = sig.strike if sig else 51500.0
            opt_r: c.Literal["CE", "PE"] = (
                sig.option_type if (sig and sig.option_type in ("CE", "PE")) else "CE"
            )
            specs.append(
                SeededSpecItem(
                    exec_input=c.TradeExecutionInput(
                        signal_id=c.build_signal_id(src_evt.telegram_msg_id),
                        channel_id=channel_id,
                        telegram_msg_id=src_evt.telegram_msg_id,
                        server_ingested_at_ist=src_evt.server_ingested_at_ist,
                        segment=(sig.segment if sig and sig.segment else "NFO_OPTIDX"),
                        underlying=u_name,
                        instrument_key=f"NSE_FO|{u_name}|UNSPECIFIED|{int(strike_val or 0)}|{opt_r}",
                        instrument_display=f"{u_name} WEEKLY {int(strike_val or 0)} {opt_r}",
                        side=(sig.direction if sig and sig.direction in ("BUY", "SELL") else "BUY"),
                        order_trigger_type="CMP",
                        claimed_entry_low=(sig.entry_low if sig and sig.entry_low else 210.0),
                        claimed_entry_high=(sig.entry_high if sig and sig.entry_high else 210.0),
                        stop_loss=(sig.stop_loss if sig else 170.0),
                        targets=(list(sig.targets) if sig and sig.targets else [290.0]),
                        holding_horizon=(sig.holding_horizon if sig else "INTRADAY"),
                        contract_expiry=None,
                        expiry_explicit=True,
                        option_strike=strike_val,
                        option_right=opt_r,
                        source_event_ids=[src_evt.event_id],
                        verification_tier=src_evt.verification_tier,
                    ),
                    forced_status="STALE_OR_FAKE_EXPIRY_CLAIM",
                    extra_badges=("STALE_OR_FAKE_EXPIRY_CLAIM",),
                    is_edited_after_post=(src_evt.telegram_msg_id in edited_set),
                    is_deleted_by_admin=(src_evt.telegram_msg_id in deleted_set),
                )
            )

    specs.sort(key=lambda s: parse_ist_datetime(s.exec_input.server_ingested_at_ist))
    return ChannelPipelineBundle(
        channel_id=channel_id,
        title=title,
        handle=handle,
        noforwards_default=noforwards_default,
        is_demo_seed=is_demo_seed,
        specs=specs,
        telemetry=telem,
    )
