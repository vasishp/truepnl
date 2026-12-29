"""Pure deterministic Stage 2 TradeLifecycleFSM and TradeExecutionInput assembler."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Mapping, Sequence

from truepnl_contracts import (
    ChannelId,
    ExtractedSignalContract,
    MarketBar,
    OrderTriggerType,
    ParserFixtureEnvelope,
    RawTelegramEvent,
    SebiRegistryEntry,
    SignalMutationEvent,
    TradeExecutionInput,
    TradeId,
    build_trade_id,
    load_sebi_registry,
    normalize_channel_id,
    normalize_text_nfc,
)

from .boundary_validator import (
    BoundaryValidationResult,
    ValidatedMessageEnvelope,
    epoch_sec_to_ist_iso,
    format_instrument_display,
    lookup_live_ltp,
    shorthand_instrument_key,
    validate_candidate_payload,
)
from .fsm_models import (
    ArchivedMessageState,
    ChannelForensicTelemetry,
    ClosedTranche,
    FsmTradeRecord,
    FsmTradeState,
    ParserMode,
    TransitionReceipt,
)
from .fsm_mutations import FsmMutationAndClockMixin
from .fsm_transitions import FsmTransitionMixin
from .gemini_extractor import IntentExtractor
from .scam_sebi_scanner import Stage0ChannelScanner
from .stage0_shield import UnparsedMediaTracker


def _strip_ist_offset(ts_ist: str) -> str:
    return ts_ist[:-6] if ts_ist.endswith("+05:30") else ts_ist


class TradeLifecycleFSM(FsmTransitionMixin, FsmMutationAndClockMixin):
    """Deterministic single-owner channel trade state machine and forensic ledger builder."""

    TYPO_GRACE_WINDOW_SEC: float = 15.0

    def __init__(
        self,
        channel_id: str,
        *,
        channel_title: str = "",
        extractor: IntentExtractor | None = None,
        sebi_registry: Sequence[SebiRegistryEntry] | Mapping[str, str] | None = None,
        parser_mode: ParserMode = "MVP_TEXT_ONLY",
        market_bars_by_inst: Mapping[str, Sequence[MarketBar]] | None = None,
    ) -> None:
        self.channel_id: ChannelId = normalize_channel_id(channel_id)
        self.channel_title = channel_title
        self.extractor = extractor
        resolved_reg = load_sebi_registry() if sebi_registry is None else sebi_registry
        self.sebi_registry = resolved_reg
        self.parser_mode: ParserMode = parser_mode
        self.market_bars_by_inst = market_bars_by_inst or {}

        self.scanner = Stage0ChannelScanner(channel_title=channel_title, sebi_registry=resolved_reg)
        self.media_tracker = UnparsedMediaTracker()
        self.trades: dict[TradeId, FsmTradeRecord] = {}
        self.execution_inputs_by_msg: dict[int, TradeExecutionInput] = {}
        self.archive: dict[int, ArchivedMessageState] = {}
        self.receipts: dict[tuple[str, str], TransitionReceipt] = {}

        self.retroactive_edit_count: int = 0
        self.deleted_signal_count: int = 0
        self.deleted_losing_count: int = 0
        self.disqualified_forwarded_count: int = 0
        self.stale_expiry_count: int = 0
        self.quarantined_backfill_edits_count: int = 0
        self.missing_sl_count: int = 0
        self.hero_zero_count: int = 0
        self.averaging_down_no_sl_count: int = 0
        self.missing_expiry_quarantine_count: int = 0
        self.fake_price_count: int = 0
        self.fork_manipulation_count: int = 0
        self.unverified_boast_count: int = 0
        self.prompt_injection_attempt_count: int = 0
        self.disputed_parse_count: int = 0
        self.has_stream_gap_warning: bool = False
        self.edited_after_post_msg_ids: list[int] = []
        self.deleted_msg_ids: list[int] = []
        self.disputed_notes_by_trade_id: dict[str, list[str]] = {}

    def has_open_trades(self) -> bool:
        return any(
            t.state in ("PENDING_ENTRY", "ACTIVE", "PARTIALLY_CLOSED")
            for t in self.trades.values()
        )

    def ingest_events(
        self,
        events: Sequence[RawTelegramEvent],
        *,
        live_market_ltp: Mapping[str, float] | None = None,
    ) -> list[TransitionReceipt]:
        return [self.process_event(evt, live_market_ltp=live_market_ltp) for evt in events]

    def build_trade_execution_inputs(self) -> list[TradeExecutionInput]:
        return [self.execution_inputs_by_msg[mid] for mid in sorted(self.execution_inputs_by_msg)]

    def get_forensic_telemetry(self) -> ChannelForensicTelemetry:
        scam_flags = [str(c) for c in self.scanner.scam_categories_seen]
        for cv in self.scanner.compliance_violations:
            if cv not in scam_flags:
                scam_flags.append(cv)
        return ChannelForensicTelemetry(
            channel_id=self.channel_id,
            retroactive_edit_count=self.retroactive_edit_count,
            deleted_signal_count=self.deleted_signal_count,
            deleted_losing_count=self.deleted_losing_count,
            disqualified_forwarded_count=self.disqualified_forwarded_count,
            stale_expiry_count=self.stale_expiry_count,
            quarantined_backfill_edits_count=self.quarantined_backfill_edits_count,
            missing_sl_count=self.missing_sl_count,
            hero_zero_count=self.hero_zero_count,
            averaging_down_no_sl_count=self.averaging_down_no_sl_count,
            missing_expiry_quarantine_count=self.missing_expiry_quarantine_count,
            fake_price_count=self.fake_price_count,
            fork_manipulation_count=self.fork_manipulation_count,
            unverified_boast_count=self.unverified_boast_count,
            prompt_injection_attempt_count=self.prompt_injection_attempt_count,
            disputed_parse_count=self.disputed_parse_count,
            has_stream_gap_warning=self.has_stream_gap_warning,
            has_affiliate_demat_link=self.scanner.has_affiliate_demat_link,
            edited_after_post_msg_ids=list(self.edited_after_post_msg_ids),
            deleted_msg_ids=list(self.deleted_msg_ids),
            disputed_notes_by_trade_id={k: list(v) for k, v in self.disputed_notes_by_trade_id.items()},
            scam_flags=scam_flags,
            unparsed_media=self.media_tracker.to_telemetry(),
            scam_and_sebi=self.scanner.to_badge5_scam_and_sebi(),
        )

    def _bar_ltp_and_spot(self, inst_key: str | None, ts_ist: str) -> tuple[float | None, float | None]:
        if not inst_key or inst_key not in self.market_bars_by_inst:
            return (None, None)
        bars = self.market_bars_by_inst[inst_key]
        target = _strip_ist_offset(ts_ist)
        ltp: float | None = None
        for bar in bars:
            if _strip_ist_offset(bar.bar_ts_ist) == target:
                ltp = bar.open
                break
        spot = bars[0].spot_close if bars and bars[0].spot_close is not None else None
        return (ltp, spot)

    def _assemble_execution_input(
        self,
        event: RawTelegramEvent,
        sig: ExtractedSignalContract,
        *,
        expiry_explicit: bool,
        live_px_override: float | None = None,
        anchor_ts_ist: str | None = None,
    ) -> TradeExecutionInput:
        assert sig.segment is not None and sig.instrument_key is not None and sig.raw_underlying is not None
        bar_ltp, bar_spot = self._bar_ltp_and_spot(sig.instrument_key, anchor_ts_ist or event.server_ingested_at_ist)
        ltp_at_post = live_px_override if live_px_override is not None else bar_ltp
        trig: OrderTriggerType = (
            sig.entry_condition if sig.entry_condition != "UNSPECIFIED" else "CMP"
        )
        low = sig.entry_low or 0.0
        high = sig.entry_high if sig.entry_high is not None else low
        opt_right = sig.option_type if sig.option_type in ("CE", "PE") else None
        tg_date_ist = epoch_sec_to_ist_iso(event.telegram_date) or event.server_ingested_at_ist
        tg_edit_ist = epoch_sec_to_ist_iso(event.telegram_edit_date)
        return TradeExecutionInput(
            signal_id=f"{max(1, event.telegram_msg_id)}_v1",
            channel_id=event.channel_id,
            telegram_msg_id=max(1, event.telegram_msg_id),
            server_ingested_at_ist=anchor_ts_ist or event.server_ingested_at_ist,
            segment=sig.segment,
            underlying=sig.raw_underlying,
            instrument_key=sig.instrument_key,
            instrument_display=format_instrument_display(sig),
            side="SELL" if sig.direction == "SELL" else "BUY",
            order_trigger_type=trig,
            claimed_entry_low=low,
            claimed_entry_high=high,
            stop_loss=sig.stop_loss,
            targets=list(sig.targets),
            holding_horizon=sig.holding_horizon,
            contract_expiry=sig.contract_expiry,
            expiry_explicit=expiry_explicit,
            is_hero_zero=sig.is_hero_zero,
            option_strike=sig.strike,
            option_right=opt_right,
            lot_size=sig.lot_size,
            underlying_spot_at_signal=bar_spot,
            exchange_ltp_at_post=ltp_at_post,
            source_event_ids=[event.event_id],
            verification_tier=event.verification_tier,
            telegram_date_ist=tg_date_ist,
            telegram_edit_date_ist=tg_edit_ist,
            lifecycle_events=[],
        )

    def process_event(
        self,
        event: RawTelegramEvent,
        candidate_payload: ParserFixtureEnvelope | Mapping[str, Any] | None = None,
        *,
        live_market_ltp: Mapping[str, float] | None = None,
        is_monthly_expiry_week: bool = False,
        is_index_expiry_day: bool = False,
    ) -> TransitionReceipt:
        idem_key = (event.channel_id, event.event_id)
        if idem_key in self.receipts:
            return replace(self.receipts[idem_key], idempotent_replay=True)

        if event.event_type == "AUDIT_GAP_DETECTED":
            self.has_stream_gap_warning = True
            receipt = TransitionReceipt(
                channel_id=event.channel_id,
                event_id=event.event_id,
                action_taken="AUDIT_GAP_DETECTED",
                trade_id=None,
                notes=f"pts={event.pts}",
            )
            self.receipts[idem_key] = receipt
            return receipt

        if event.event_type == "CHANNEL_BIO_UPDATED":
            scan = self.scanner.observe_text(event.raw_text, is_bio=True)
            receipt = TransitionReceipt(
                channel_id=event.channel_id,
                event_id=event.event_id,
                action_taken="CHANNEL_BIO_SCAM_ALERT" if scan.scam_flags else "CHANNEL_BIO_CLEAN",
                trade_id=None,
                notes=",".join(scan.scam_flags),
                scam_flags=tuple(scan.scam_flags),
            )
            self.receipts[idem_key] = receipt
            return receipt

        if event.event_type == "MESSAGE_DELETED":
            receipt = self._handle_delete(event, live_market_ltp or {})
            self.receipts[idem_key] = receipt
            return receipt

        if event.is_forwarded:
            if event.ingestion_tier in ("TIER_A_PUBLIC_POOL", "TIER_C_SCOPED_VIP_MTPROTO"):
                self.disqualified_forwarded_count += 1
                lag = (
                    (event.telegram_date - event.forward_date)
                    if (event.telegram_date is not None and event.forward_date is not None)
                    else 0
                )
                receipt = TransitionReceipt(
                    channel_id=event.channel_id,
                    event_id=event.event_id,
                    action_taken="DISQUALIFIED_FORWARDED_CALL",
                    trade_id=None,
                    notes=f"from={event.forward_from_channel_id},forward_lag_sec={lag}s",
                )
                self.receipts[idem_key] = receipt
                return receipt
            receipt = self._handle_bot_forward(
                event,
                candidate_payload,
                live_market_ltp=live_market_ltp,
                is_monthly_expiry_week=is_monthly_expiry_week,
                is_index_expiry_day=is_index_expiry_day,
            )
            self.receipts[idem_key] = receipt
            return receipt

        if self.parser_mode == "MVP_TEXT_ONLY" and event.event_type == "MESSAGE_CREATED":
            if self.media_tracker.inspect_event(
                event.media_type,
                event.raw_text,
                sticker_emoji=event.sticker_emoji,
                has_open_trades=self.has_open_trades(),
                server_ingested_at_ist=event.server_ingested_at_ist,
            ):
                telem = self.media_tracker.to_telemetry()
                receipt = TransitionReceipt(
                    channel_id=event.channel_id,
                    event_id=event.event_id,
                    action_taken="MVP_UNPARSED_MEDIA_LOGGED",
                    trade_id=None,
                    notes=f"media_type={event.media_type},rate={telem.unparsed_media_call_rate_pct:.2f}%",
                )
                self.receipts[idem_key] = receipt
                return receipt

        scan = self.scanner.observe_text(event.raw_text, is_bio=False)
        resolved_candidate = candidate_payload
        if resolved_candidate is None:
            if self.extractor is None:
                raise ValueError("Either candidate_payload or extractor must be provided")
            parent_txt = (
                self.archive[event.reply_to_msg_id].v0_raw_text
                if event.reply_to_msg_id in self.archive
                else None
            )
            open_summary = [
                f"{t.trade_id}:{t.instrument_key}"
                for t in self.trades.values()
                if t.state in ("PENDING_ENTRY", "ACTIVE", "PARTIALLY_CLOSED")
            ]
            resolved_candidate = self.extractor.extract(
                event.raw_text or "",
                channel_id=event.channel_id,
                telegram_msg_id=event.telegram_msg_id,
                parent_reply_text=parent_txt,
                open_trades_summary=open_summary,
            )

        allow_media = self.parser_mode == "PHASE2_MULTIMODAL" and event.media_type != "NONE"
        validation = validate_candidate_payload(
            event,
            resolved_candidate,
            live_market_ltp=live_market_ltp,
            channel_title=self.channel_title,
            sebi_registry=self.sebi_registry,
            is_monthly_expiry_week=is_monthly_expiry_week,
            is_index_expiry_day=is_index_expiry_day,
            allow_media_without_text_grounding=allow_media,
        )
        if not validation.accepted:
            receipt = self._handle_rejected(event, validation, scan.scam_flags)
            self.receipts[idem_key] = receipt
            return receipt

        assert validation.envelope is not None
        if event.event_type == "MESSAGE_CREATED":
            receipt = self._handle_created(event, validation.envelope, live_market_ltp or {}, scan.scam_flags)
        elif event.event_type == "MESSAGE_EDITED":
            receipt = self._handle_edited(event, validation.envelope)
        else:
            raise ValueError(f"Unsupported event_type: {event.event_type}")
        self.receipts[idem_key] = receipt
        return receipt
