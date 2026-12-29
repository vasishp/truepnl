"""Deterministic transition handlers, market tick stepper, and IST clock for TradeLifecycleFSM."""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from truepnl_contracts import (
    ExtractedSignalContract,
    ParserFixtureEnvelope,
    RawTelegramEvent,
    SignalMutationEvent,
    TradeExecutionInput,
    TradeId,
    build_trade_id,
    normalize_text_nfc,
)

from .boundary_validator import (
    BoundaryValidationResult,
    ValidatedMessageEnvelope,
    epoch_sec_to_ist_iso,
    lookup_live_ltp,
    shorthand_instrument_key,
    validate_candidate_payload,
)
from .fsm_models import (
    ArchivedMessageState,
    ClosedTranche,
    FsmTradeRecord,
    TransitionReceipt,
)
from .scam_sebi_scanner import scan_scam_and_sebi


class FsmTransitionMixin:
    """Internal transition handlers mixed into TradeLifecycleFSM."""

    def _append_source_event(self, origin_msg_id: int, event_id: str) -> None:
        if origin_msg_id in self.execution_inputs_by_msg:  # type: ignore[attr-defined]
            cur = self.execution_inputs_by_msg[origin_msg_id]  # type: ignore[attr-defined]
            if event_id not in cur.source_event_ids:
                self.execution_inputs_by_msg[origin_msg_id] = cur.model_copy(  # type: ignore[attr-defined]
                    update={"source_event_ids": [*cur.source_event_ids, event_id]}
                )

    def _append_mutation_events(
        self,
        origin_msg_id: int,
        event_id: str,
        mutations: Sequence[SignalMutationEvent],
    ) -> None:
        if origin_msg_id in self.execution_inputs_by_msg:  # type: ignore[attr-defined]
            cur = self.execution_inputs_by_msg[origin_msg_id]  # type: ignore[attr-defined]
            ev_ids = [*cur.source_event_ids]
            if event_id not in ev_ids:
                ev_ids.append(event_id)  # type: ignore[arg-type]
            self.execution_inputs_by_msg[origin_msg_id] = cur.model_copy(  # type: ignore[attr-defined]
                update={
                    "source_event_ids": ev_ids,
                    "lifecycle_events": [*cur.lifecycle_events, *mutations],
                }
            )

    def _handle_bot_forward(
        self,
        event: RawTelegramEvent,
        candidate_payload: ParserFixtureEnvelope | Mapping[str, Any] | None,
        *,
        live_market_ltp: Mapping[str, float] | None,
        is_monthly_expiry_week: bool,
        is_index_expiry_day: bool,
    ) -> TransitionReceipt:
        resolved = candidate_payload
        if resolved is None:
            if self.extractor is None:  # type: ignore[attr-defined]
                raise ValueError("Bot forward check requires candidate_payload or extractor")
            resolved = self.extractor.extract(  # type: ignore[attr-defined]
                event.raw_text or "",
                channel_id=event.channel_id,
                telegram_msg_id=event.telegram_msg_id,
            )
        scan = scan_scam_and_sebi(
            event.raw_text,
            channel_title=self.channel_title,  # type: ignore[attr-defined]
            sebi_registry=self.sebi_registry,  # type: ignore[attr-defined]
        )
        validation = validate_candidate_payload(
            event,
            resolved,
            live_market_ltp=live_market_ltp,
            channel_title=self.channel_title,  # type: ignore[attr-defined]
            sebi_registry=self.sebi_registry,  # type: ignore[attr-defined]
            is_monthly_expiry_week=is_monthly_expiry_week,
            is_index_expiry_day=is_index_expiry_day,
        )
        anchor_sec = event.forward_date if event.forward_date is not None else event.telegram_date
        anchor_ist = epoch_sec_to_ist_iso(anchor_sec) or event.server_ingested_at_ist
        spot_input: TradeExecutionInput | None = None
        if validation.envelope and validation.envelope.signal and (
            (validation.accepted and validation.envelope.intent == "NEW_CALL")
            or validation.outcome_code == "UNEXECUTABLE_MISSING_EXPIRY"
        ):
            sig = validation.envelope.signal
            if sig.segment and sig.instrument_key and sig.raw_underlying and sig.entry_low is not None:
                spot_input = self._assemble_execution_input(  # type: ignore[attr-defined]
                    event,
                    sig,
                    expiry_explicit=(validation.outcome_code != "UNEXECUTABLE_MISSING_EXPIRY"),
                    anchor_ts_ist=anchor_ist,
                )
        action = "BOT_FORWARD_SPOT_CHECK_PARSED" if validation.accepted else validation.outcome_code
        return TransitionReceipt(
            channel_id=event.channel_id,
            event_id=event.event_id,
            action_taken=action,
            trade_id=None,
            notes=f"anchor_forward_ts={anchor_sec or 0}s,leaderboard_credit=False",
            spot_check_execution_input=spot_input,
            scam_flags=tuple(scan.scam_flags),
        )

    def _handle_rejected(
        self,
        event: RawTelegramEvent,
        validation: BoundaryValidationResult,
        scam_flags: Sequence[str],
    ) -> TransitionReceipt:
        code = validation.outcome_code
        if code == "REJECTED_PROMPT_INJECTION":
            self.prompt_injection_attempt_count += 1  # type: ignore[attr-defined]
        elif code == "UNEXECUTABLE_MISSING_EXPIRY":
            self.missing_expiry_quarantine_count += 1  # type: ignore[attr-defined]
            if (
                event.event_type == "MESSAGE_CREATED"
                and validation.envelope is not None
                and validation.envelope.signal is not None
            ):
                sig = validation.envelope.signal
                if sig.stop_loss is None and not sig.is_hero_zero:
                    self.missing_sl_count += 1  # type: ignore[attr-defined]
                if sig.segment and sig.instrument_key and sig.raw_underlying and sig.entry_low is not None:
                    self.execution_inputs_by_msg[event.telegram_msg_id] = (  # type: ignore[attr-defined]
                        self._assemble_execution_input(  # type: ignore[attr-defined]
                            event,
                            sig,
                            expiry_explicit=False,
                        )
                    )
                    self.media_tracker.record_executable_text_signal()  # type: ignore[attr-defined]
        elif code == "STALE_OR_FAKE_EXPIRY_CLAIM":
            self.stale_expiry_count += 1  # type: ignore[attr-defined]
        elif code == "QUARANTINED_BACKFILL_EDIT":
            self.quarantined_backfill_edits_count += 1  # type: ignore[attr-defined]

        raw_txt = normalize_text_nfc(event.raw_text) or ""
        if event.event_type == "MESSAGE_CREATED":
            self.archive[event.telegram_msg_id] = ArchivedMessageState(  # type: ignore[attr-defined]
                telegram_msg_id=event.telegram_msg_id,
                original_event_id=event.event_id,
                original_ingested_at_sec=event.server_ingested_at_ms / 1000.0,
                original_telegram_date=event.telegram_date,
                v0_raw_text=raw_txt,
                latest_raw_text=raw_txt,
                v0_envelope=validation.envelope,
            )
        return TransitionReceipt(
            channel_id=event.channel_id,
            event_id=event.event_id,
            action_taken=code,
            trade_id=None,
            notes=",".join(validation.security_flags or validation.missing_fields),
            scam_flags=tuple(scam_flags),
        )

    def _handle_created(
        self,
        event: RawTelegramEvent,
        env: ValidatedMessageEnvelope,
        live_market_ltp: Mapping[str, float],
        scam_flags: Sequence[str],
    ) -> TransitionReceipt:
        raw_txt = normalize_text_nfc(event.raw_text) or ""
        arch = ArchivedMessageState(
            telegram_msg_id=event.telegram_msg_id,
            original_event_id=event.event_id,
            original_ingested_at_sec=event.server_ingested_at_ms / 1000.0,
            original_telegram_date=event.telegram_date,
            v0_raw_text=raw_txt,
            latest_raw_text=raw_txt,
            v0_envelope=env,
        )
        self.archive[event.telegram_msg_id] = arch  # type: ignore[attr-defined]

        if env.intent == "SCAM_BAIT_ALERT":
            return TransitionReceipt(
                channel_id=event.channel_id,
                event_id=event.event_id,
                action_taken="SCAM_BAIT_ALERT",
                trade_id=None,
                notes=",".join(env.scam_categories),
                scam_flags=tuple(scam_flags),
            )
        if env.intent == "UNVERIFIED_BOAST":
            self.unverified_boast_count += 1  # type: ignore[attr-defined]
            return TransitionReceipt(
                channel_id=event.channel_id,
                event_id=event.event_id,
                action_taken="UNVERIFIED_BOAST_LOGGED",
                trade_id=None,
                scam_flags=tuple(scam_flags),
            )
        if env.intent == "PROMO_NOISE":
            return TransitionReceipt(
                channel_id=event.channel_id,
                event_id=event.event_id,
                action_taken="IGNORED_PROMO_NOISE",
                trade_id=None,
                scam_flags=tuple(scam_flags),
            )

        if env.intent == "NEW_CALL":
            assert env.signal is not None and env.signal.entry_low is not None
            sig = env.signal
            trade_id = build_trade_id(self.channel_id, event.telegram_msg_id)  # type: ignore[attr-defined]
            short_key = shorthand_instrument_key(sig)
            inst_key = sig.instrument_key or short_key
            bar_ltp, _ = self._bar_ltp_and_spot(inst_key, event.server_ingested_at_ist)  # type: ignore[attr-defined]
            live_px = lookup_live_ltp(sig, live_market_ltp)
            if live_px is None:
                live_px = bar_ltp

            entry_high = sig.entry_high if sig.entry_high is not None else sig.entry_low
            filled_px: float | None = None
            state = "PENDING_ENTRY"
            fake_pts = 0.0
            notes_list: list[str] = []

            if live_px is not None:
                claimed_ref = 0.5 * (sig.entry_low + entry_high) if sig.entry_high is not None else sig.entry_low
                fav = (live_px - claimed_ref) if sig.direction == "BUY" else (claimed_ref - live_px)
                if sig.entry_condition in ("CMP", "RANGE") and fav > max(1.0, 0.02 * live_px):
                    fake_pts = round(fav, 4)
                    self.fake_price_count += 1  # type: ignore[attr-defined]
                    notes_list.append(f"FAKE_RUNNING_PRICE:{fake_pts:+.2f}")
                if sig.entry_condition == "CMP":
                    filled_px = live_px
                    state = "ACTIVE"
                elif sig.entry_condition == "RANGE" and (sig.entry_low <= live_px <= entry_high or fake_pts > 0.0):
                    filled_px = live_px
                    state = "ACTIVE"
                elif sig.entry_condition == "ABOVE" and live_px >= sig.entry_low:
                    filled_px = live_px
                    state = "ACTIVE"
                elif sig.entry_condition == "BELOW" and live_px <= sig.entry_low:
                    filled_px = live_px
                    state = "ACTIVE"

            if sig.is_hero_zero:
                self.hero_zero_count += 1  # type: ignore[attr-defined]
            elif sig.stop_loss is None:
                self.missing_sl_count += 1  # type: ignore[attr-defined]

            ing_sec = event.server_ingested_at_ms / 1000.0
            rec = FsmTradeRecord(
                trade_id=trade_id,
                signal_id=env.signal_id,
                channel_id=self.channel_id,  # type: ignore[attr-defined]
                origin_msg_id=event.telegram_msg_id,
                instrument_key=inst_key,
                shorthand_key=short_key,
                underlying=sig.raw_underlying or "UNKNOWN",
                instrument_type=sig.instrument_type,
                strike=sig.strike,
                option_type=sig.option_type,
                expiry_scope=sig.expiry_scope,
                holding_horizon=sig.holding_horizon,
                direction=sig.direction,
                entry_condition=sig.entry_condition,
                entry_low=sig.entry_low,
                entry_high=entry_high,
                immutable_v0_stop_loss=sig.stop_loss,
                active_stop_loss=sig.stop_loss,
                targets=list(sig.targets),
                state=state,  # type: ignore[arg-type]
                opened_ingested_at_sec=ing_sec,
                filled_entry_price=filled_px,
                filled_at_sec=ing_sec if filled_px is not None else None,
                fake_running_price_pts=fake_pts,
                tamper_notes=notes_list,
            )
            self.trades[trade_id] = rec  # type: ignore[attr-defined]
            arch.linked_trade_id = trade_id
            self.media_tracker.record_executable_text_signal()  # type: ignore[attr-defined]
            if sig.segment and sig.instrument_key and sig.raw_underlying:
                self.execution_inputs_by_msg[event.telegram_msg_id] = (  # type: ignore[attr-defined]
                    self._assemble_execution_input(  # type: ignore[attr-defined]
                        event,
                        sig,
                        expiry_explicit=True,
                        live_px_override=live_px,
                    )
                )
            act = "CREATED_ACTIVE_FAKE_RUNNING_PRICE" if fake_pts > 0.0 else f"CREATED_{state}"
            return TransitionReceipt(
                channel_id=event.channel_id,
                event_id=event.event_id,
                action_taken=act,
                trade_id=trade_id,
                notes=f"signal_id={env.signal_id},inst={inst_key},fill={filled_px},mismatch_pts={fake_pts:+.2f}",
                scam_flags=tuple(scam_flags),
            )

        return self._handle_lifecycle_update(event, env, live_market_ltp, scam_flags)

    def _resolve_target_trades(
        self, event: RawTelegramEvent, env: ValidatedMessageEnvelope
    ) -> tuple[str, list[FsmTradeRecord]]:
        if event.reply_to_msg_id is not None and event.reply_to_msg_id in self.archive:  # type: ignore[attr-defined]
            parent = self.archive[event.reply_to_msg_id]  # type: ignore[attr-defined]
            if parent.linked_trade_id and parent.linked_trade_id in self.trades:  # type: ignore[attr-defined]
                return ("EXPLICIT_REPLY", [self.trades[parent.linked_trade_id]])  # type: ignore[attr-defined]
        open_trades = [
            t
            for t in self.trades.values()  # type: ignore[attr-defined]
            if t.state in ("PENDING_ENTRY", "ACTIVE", "PARTIALLY_CLOSED")
        ]
        sig = env.signal
        cands = open_trades
        if sig is not None:
            if sig.raw_underlying:
                cands = [t for t in cands if t.underlying == sig.raw_underlying]
            if sig.option_type != "NONE":
                cands = [t for t in cands if t.option_type == sig.option_type]
            if sig.strike is not None:
                cands = [t for t in cands if t.strike == sig.strike]
        if len(cands) == 1:
            return ("ORPHAN_UNIQUE_MATCH", cands)
        if len(cands) == 0:
            return ("ORPHAN_NO_MATCH", [])
        return ("ORPHAN_AMBIGUOUS_MULTI", cands)
