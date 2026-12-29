"""Lifecycle update, edit/delete tamper retention, dispute hook, and IST clock mixin."""

from __future__ import annotations

from typing import AbstractSet, Mapping, Sequence

from truepnl_contracts import (
    ExtractedSignalContract,
    RawTelegramEvent,
    SignalMutationEvent,
    TradeId,
    normalize_text_nfc,
)

from .boundary_validator import ValidatedMessageEnvelope, lookup_live_ltp
from .fsm_models import ClosedTranche, FsmTradeRecord, TransitionReceipt


class FsmMutationAndClockMixin:
    """Lifecycle mutations, edit/delete tamper handlers, dispute annotation, and IST clock."""

    def _lookup_trade_ltp(
        self, trade: FsmTradeRecord, live_market_ltp: Mapping[str, float]
    ) -> float | None:
        if trade.instrument_key in live_market_ltp:
            return live_market_ltp[trade.instrument_key]
        if trade.shorthand_key in live_market_ltp:
            return live_market_ltp[trade.shorthand_key]
        return None

    def _handle_lifecycle_update(
        self,
        event: RawTelegramEvent,
        env: ValidatedMessageEnvelope,
        live_market_ltp: Mapping[str, float],
        scam_flags: Sequence[str],
    ) -> TransitionReceipt:
        match_mode, matched = self._resolve_target_trades(event, env)  # type: ignore[attr-defined]
        if match_mode == "ORPHAN_NO_MATCH":
            self.unverified_boast_count += 1  # type: ignore[attr-defined]
            return TransitionReceipt(
                channel_id=event.channel_id,
                event_id=event.event_id,
                action_taken="UNVERIFIED_BOAST_NO_OPEN_TRADE",
                trade_id=None,
                notes="0 matching open trades",
                scam_flags=tuple(scam_flags),
            )

        if match_mode == "ORPHAN_AMBIGUOUS_MULTI":
            for cand in matched:
                cand.ambiguity_flagged = True
                cand.tamper_notes.append(
                    f"Ambiguous orphan {env.intent} in msg_id={event.telegram_msg_id}"
                )
            return TransitionReceipt(
                channel_id=event.channel_id,
                event_id=event.event_id,
                action_taken="UNEXECUTABLE_AMBIGUOUS",
                trade_id=None,
                notes=f"Matched {len(matched)} open trades; mechanical brackets retained",
                scam_flags=tuple(scam_flags),
            )

        trade = matched[0]
        self.archive[event.telegram_msg_id].linked_trade_id = trade.trade_id  # type: ignore[attr-defined]
        sig = env.signal or ExtractedSignalContract()
        live_px = self._lookup_trade_ltp(trade, live_market_ltp)
        ing_sec = event.server_ingested_at_ms / 1000.0

        if env.intent == "CANCEL_UNTRIGGERED":
            self._append_mutation_events(  # type: ignore[attr-defined]
                trade.origin_msg_id,
                event.event_id,
                [SignalMutationEvent(event_ts_ist=event.server_ingested_at_ist, action="CANCEL_UNTRIGGERED")],
            )
            if trade.state == "PENDING_ENTRY":
                trade.state = "CANCELLED"
                return TransitionReceipt(
                    channel_id=event.channel_id,
                    event_id=event.event_id,
                    action_taken="TRADE_CANCELLED",
                    trade_id=trade.trade_id,
                )
            return TransitionReceipt(
                channel_id=event.channel_id,
                event_id=event.event_id,
                action_taken="CANCEL_REJECTED_ALREADY_ACTIVE",
                trade_id=trade.trade_id,
            )

        # Record downstream SignalMutationEvents for QuantExecutionEngine regardless of live tick feed
        mutations: list[SignalMutationEvent] = []
        if sig.has_safe_risky_fork:
            mutations.append(
                SignalMutationEvent(
                    event_ts_ist=event.server_ingested_at_ist,
                    action="SAFE_RISKY_FORK_50_50",
                    exit_fraction=0.5,
                    fork_hold_sl=sig.fork_hold_sl,
                    fork_hold_target=sig.fork_hold_target,
                )
            )
        elif env.intent == "BOOK_PARTIAL":
            mutations.append(
                SignalMutationEvent(
                    event_ts_ist=event.server_ingested_at_ist,
                    action="BOOK_PARTIAL",
                    exit_fraction=sig.exit_fraction if sig.exit_fraction is not None else 0.5,
                )
            )
            if sig.trail_sl_to_cost:
                mutations.append(
                    SignalMutationEvent(
                        event_ts_ist=event.server_ingested_at_ist,
                        action="TRAIL_SL_TO_COST",
                    )
                )
            elif sig.trail_sl_to is not None:
                mutations.append(
                    SignalMutationEvent(
                        event_ts_ist=event.server_ingested_at_ist,
                        action="MODIFY_SL",
                        new_sl=sig.trail_sl_to,
                    )
                )
        elif env.intent == "EXIT_ALL":
            mutations.append(
                SignalMutationEvent(
                    event_ts_ist=event.server_ingested_at_ist,
                    action="EXIT_ALL_CMP",
                )
            )
        elif env.intent == "ADD_AVERAGE_DOWN":
            mutations.append(
                SignalMutationEvent(
                    event_ts_ist=event.server_ingested_at_ist,
                    action="ADD_AVERAGE_LOT",
                    add_lots=max(1, sig.add_lots),
                )
            )
        elif env.intent == "UPDATE_SL_TARGET":
            mutations.append(
                SignalMutationEvent(
                    event_ts_ist=event.server_ingested_at_ist,
                    action="TRAIL_SL_TO_COST" if sig.trail_sl_to_cost else "MODIFY_SL",
                    new_sl=sig.trail_sl_to if sig.trail_sl_to is not None else sig.stop_loss,
                )
            )

        if mutations:
            self._append_mutation_events(trade.origin_msg_id, event.event_id, mutations)  # type: ignore[attr-defined]

        # If CMP/RANGE trade was created without live_market_ltp, anchor synthetic FSM entry to entry_low
        if trade.filled_entry_price is None and trade.entry_condition in ("CMP", "RANGE") and not live_market_ltp:
            trade.filled_entry_price = trade.entry_low
            trade.state = "ACTIVE"

        if trade.filled_entry_price is None:
            return TransitionReceipt(
                channel_id=event.channel_id,
                event_id=event.event_id,
                action_taken="UPDATE_IGNORED_UNFILLED_TRADE",
                trade_id=trade.trade_id,
            )

        mult = 1.0 if trade.direction == "BUY" else -1.0
        if sig.has_safe_risky_fork:
            self.fork_manipulation_count += 1  # type: ignore[attr-defined]
            book_px = (
                live_px
                if live_px is not None
                else (
                    sig.exit_price_claimed
                    if sig.exit_price_claimed is not None
                    else (trade.targets[0] if trade.targets else trade.filled_entry_price)
                )
            )
            tranche_w = round(0.5 * trade.remaining_weight, 4)
            pts = mult * (book_px - trade.filled_entry_price)
            trade.closed_tranches.append(
                ClosedTranche(
                    weight=tranche_w,
                    exit_price=book_px,
                    points_pnl=pts,
                    reason="CANONICAL_50PCT_FORK_SPLIT",
                    closed_at_sec=ing_sec,
                )
            )
            trade.remaining_weight = round(trade.remaining_weight - tranche_w, 4)
            trade.state = "PARTIALLY_CLOSED"
            if sig.fork_hold_sl is not None:
                trade.active_stop_loss = sig.fork_hold_sl
            if sig.fork_hold_target is not None and sig.fork_hold_target not in trade.targets:
                trade.targets.append(sig.fork_hold_target)
            return TransitionReceipt(
                channel_id=event.channel_id,
                event_id=event.event_id,
                action_taken="APPLIED_CANONICAL_FORK_50_50",
                trade_id=trade.trade_id,
                notes=f"Booked 50%@{book_px}; held 50% with SL={trade.active_stop_loss}",
            )

        if env.intent == "BOOK_PARTIAL":
            frac = sig.exit_fraction if sig.exit_fraction is not None else 0.5
            close_w = round(
                min(trade.remaining_weight, frac * trade.remaining_weight if trade.remaining_weight < 1.0 else frac),
                4,
            )
            exec_px = (
                live_px
                if live_px is not None
                else (sig.exit_price_claimed or (trade.targets[0] if trade.targets else trade.filled_entry_price))
            )
            if trade.targets and live_px is not None and trade.direction == "BUY" and sig.exit_price_claimed is None:
                exec_px = min(live_px, trade.targets[0])
            pts = mult * (exec_px - trade.filled_entry_price)
            trade.closed_tranches.append(
                ClosedTranche(
                    weight=close_w,
                    exit_price=exec_px,
                    points_pnl=pts,
                    reason="PARTIAL_PROFIT_BOOK",
                    closed_at_sec=ing_sec,
                )
            )
            trade.remaining_weight = round(trade.remaining_weight - close_w, 4)
            trade.state = "CLOSED" if trade.remaining_weight <= 0 else "PARTIALLY_CLOSED"
            if sig.trail_sl_to_cost:
                trade.active_stop_loss = trade.filled_entry_price
            elif sig.trail_sl_to is not None:
                trade.active_stop_loss = sig.trail_sl_to
            return TransitionReceipt(
                channel_id=event.channel_id,
                event_id=event.event_id,
                action_taken="PARTIAL_BOOKED",
                trade_id=trade.trade_id,
                notes=f"closed_weight={close_w}@{exec_px},new_sl={trade.active_stop_loss}",
            )

        if env.intent == "EXIT_ALL":
            exec_px = live_px if live_px is not None else (sig.exit_price_claimed or trade.filled_entry_price)
            pts = mult * (exec_px - trade.filled_entry_price)
            trade.closed_tranches.append(
                ClosedTranche(
                    weight=trade.remaining_weight,
                    exit_price=exec_px,
                    points_pnl=pts,
                    reason="ADMIN_EXIT_ALL",
                    closed_at_sec=ing_sec,
                )
            )
            trade.remaining_weight = 0.0
            trade.state = "CLOSED"
            return TransitionReceipt(
                channel_id=event.channel_id,
                event_id=event.event_id,
                action_taken="EXITED_ALL",
                trade_id=trade.trade_id,
                notes=f"exit@{exec_px},weighted_pts={trade.weighted_realized_points()}",
            )

        if env.intent == "ADD_AVERAGE_DOWN":
            add_px = live_px if live_px is not None else (sig.entry_low or trade.filled_entry_price)
            old_u = trade.lot_units
            add_u = max(1, sig.add_lots)
            trade.filled_entry_price = round(
                (old_u * trade.filled_entry_price + add_u * add_px) / (old_u + add_u), 4
            )
            trade.lot_units = old_u + add_u
            if trade.active_stop_loss is None and trade.immutable_v0_stop_loss is None:
                trade.averaging_down_no_sl = True
                self.averaging_down_no_sl_count += 1  # type: ignore[attr-defined]
                return TransitionReceipt(
                    channel_id=event.channel_id,
                    event_id=event.event_id,
                    action_taken="AVERAGING_DOWN_NO_SL",
                    trade_id=trade.trade_id,
                    notes=f"mutation=ADD_AVERAGE_LOT,add_lots={add_u},lots={trade.lot_units}",
                )
            return TransitionReceipt(
                channel_id=event.channel_id,
                event_id=event.event_id,
                action_taken="AVERAGED_WITH_SL",
                trade_id=trade.trade_id,
                notes=f"mutation=ADD_AVERAGE_LOT,add_lots={add_u},lots={trade.lot_units}",
            )

        if env.intent == "UPDATE_SL_TARGET":
            if sig.trail_sl_to_cost:
                trade.active_stop_loss = trade.filled_entry_price
            elif sig.trail_sl_to is not None:
                trade.active_stop_loss = sig.trail_sl_to
            elif sig.stop_loss is not None:
                trade.active_stop_loss = sig.stop_loss
            return TransitionReceipt(
                channel_id=event.channel_id,
                event_id=event.event_id,
                action_taken="UPDATED_SL",
                trade_id=trade.trade_id,
                notes=f"active_sl={trade.active_stop_loss}",
            )

        return TransitionReceipt(
            channel_id=event.channel_id,
            event_id=event.event_id,
            action_taken="NO_OP",
            trade_id=trade.trade_id,
        )

    def _handle_edited(
        self, event: RawTelegramEvent, new_env: ValidatedMessageEnvelope
    ) -> TransitionReceipt:
        if event.telegram_msg_id not in self.archive:  # type: ignore[attr-defined]
            return TransitionReceipt(
                channel_id=event.channel_id,
                event_id=event.event_id,
                action_taken="EDIT_ORPHAN_IGNORED",
                trade_id=None,
            )
        arch = self.archive[event.telegram_msg_id]  # type: ignore[attr-defined]
        ing_elapsed = (event.server_ingested_at_ms / 1000.0) - arch.original_ingested_at_sec
        tg_elapsed = (
            float(event.telegram_edit_date - arch.original_telegram_date)
            if (event.telegram_edit_date is not None and arch.original_telegram_date is not None)
            else 0.0
        )
        elapsed = max(ing_elapsed, tg_elapsed)
        arch.latest_raw_text = normalize_text_nfc(event.raw_text) or ""
        self._append_source_event(event.telegram_msg_id, event.event_id)  # type: ignore[attr-defined]

        if not arch.linked_trade_id or arch.linked_trade_id not in self.trades:  # type: ignore[attr-defined]
            return TransitionReceipt(
                channel_id=event.channel_id,
                event_id=event.event_id,
                action_taken="COSMETIC_NON_TRADE_EDIT",
                trade_id=None,
            )

        trade = self.trades[arch.linked_trade_id]  # type: ignore[attr-defined]
        old_sig = arch.v0_envelope.signal if arch.v0_envelope else None
        new_sig = new_env.signal
        material_change = (
            new_sig is None
            or old_sig is None
            or new_sig.strike != old_sig.strike
            or new_sig.option_type != old_sig.option_type
            or new_sig.direction != old_sig.direction
            or new_sig.entry_low != old_sig.entry_low
            or new_sig.stop_loss != old_sig.stop_loss
            or new_sig.targets != old_sig.targets
        )
        if not material_change:
            return TransitionReceipt(
                channel_id=event.channel_id,
                event_id=event.event_id,
                action_taken="COSMETIC_EDIT_ACCEPTED",
                trade_id=trade.trade_id,
            )

        if elapsed <= self.TYPO_GRACE_WINDOW_SEC and trade.state == "PENDING_ENTRY" and new_sig is not None:  # type: ignore[attr-defined]
            if new_sig.entry_low is not None:
                trade.entry_low = new_sig.entry_low
                trade.entry_high = new_sig.entry_high or new_sig.entry_low
            if new_sig.stop_loss is not None:
                trade.active_stop_loss = new_sig.stop_loss
            if event.telegram_msg_id in self.execution_inputs_by_msg:  # type: ignore[attr-defined]
                cur = self.execution_inputs_by_msg[event.telegram_msg_id]  # type: ignore[attr-defined]
                self.execution_inputs_by_msg[event.telegram_msg_id] = cur.model_copy(  # type: ignore[attr-defined]
                    update={
                        "claimed_entry_low": trade.entry_low,
                        "claimed_entry_high": trade.entry_high,
                        "stop_loss": trade.active_stop_loss,
                    }
                )
            arch.edit_history.append(f"GRACE_EDIT@{elapsed:.1f}s")
            return TransitionReceipt(
                channel_id=event.channel_id,
                event_id=event.event_id,
                action_taken="TYPO_GRACE_EDIT_APPLIED",
                trade_id=trade.trade_id,
                notes=f"elapsed={elapsed:.1f}s<=15.0s,state=PENDING_ENTRY",
            )

        self.retroactive_edit_count += 1  # type: ignore[attr-defined]
        trade.is_edited_after_post = True
        if event.telegram_msg_id not in self.edited_after_post_msg_ids:  # type: ignore[attr-defined]
            self.edited_after_post_msg_ids.append(event.telegram_msg_id)  # type: ignore[attr-defined]
        note = (
            f"RETROACTIVE_EDIT_TAMPER@{elapsed:.0f}s: "
            f"attempted_sl={new_sig.stop_loss if new_sig else None} vs locked_sl={trade.active_stop_loss}"
        )
        trade.tamper_notes.append(note)
        arch.edit_history.append(note)
        return TransitionReceipt(
            channel_id=event.channel_id,
            event_id=event.event_id,
            action_taken="RETROACTIVE_EDIT_TAMPER",
            trade_id=trade.trade_id,
            notes=note,
        )

    def _handle_delete(
        self, event: RawTelegramEvent, live_market_ltp: Mapping[str, float]
    ) -> TransitionReceipt:
        if event.telegram_msg_id not in self.archive:  # type: ignore[attr-defined]
            return TransitionReceipt(
                channel_id=event.channel_id,
                event_id=event.event_id,
                action_taken="DELETE_UNKNOWN_MSG",
                trade_id=None,
            )
        arch = self.archive[event.telegram_msg_id]  # type: ignore[attr-defined]
        arch.is_deleted_by_admin = True
        self._append_source_event(event.telegram_msg_id, event.event_id)  # type: ignore[attr-defined]
        if event.telegram_msg_id not in self.deleted_msg_ids:  # type: ignore[attr-defined]
            self.deleted_msg_ids.append(event.telegram_msg_id)  # type: ignore[attr-defined]

        if not arch.linked_trade_id or arch.linked_trade_id not in self.trades:  # type: ignore[attr-defined]
            return TransitionReceipt(
                channel_id=event.channel_id,
                event_id=event.event_id,
                action_taken="DELETE_NON_TRADE_MSG",
                trade_id=None,
            )

        trade = self.trades[arch.linked_trade_id]  # type: ignore[attr-defined]
        trade.is_deleted_by_admin = True
        self.deleted_signal_count += 1  # type: ignore[attr-defined]
        cur_px = self._lookup_trade_ltp(trade, live_market_ltp)
        mtm_pts = trade.mark_to_market_points(cur_px) if cur_px is not None else trade.weighted_realized_points()
        if mtm_pts < 0:
            self.deleted_losing_count += 1  # type: ignore[attr-defined]
        note = f"DELETED_SIGNAL_TAMPER:mtm_pts={mtm_pts},state_preserved={trade.state}"
        trade.tamper_notes.append(note)
        return TransitionReceipt(
            channel_id=event.channel_id,
            event_id=event.event_id,
            action_taken="DELETED_SIGNAL_TAMPER",
            trade_id=trade.trade_id,
            notes=note,
        )

    def mark_disputed_parse(
        self, trade_id: str, admin_or_user_note: str, *, disputed_at_sec: float = 0.0
    ) -> str:
        """Attach non-destructive BNS 356 right-of-reply note without mutating v0 P&L."""
        if trade_id not in self.trades:  # type: ignore[attr-defined]
            raise KeyError(f"Unknown trade_id: {trade_id}")
        trade: FsmTradeRecord = self.trades[trade_id]  # type: ignore[attr-defined]
        trade.disputed_parse = True
        formatted = f"DISPUTED_PARSE@{disputed_at_sec:.0f}s:{admin_or_user_note}"
        trade.dispute_notes.append(formatted)
        self.disputed_notes_by_trade_id.setdefault(trade_id, []).append(admin_or_user_note)  # type: ignore[attr-defined]
        self.disputed_parse_count += 1  # type: ignore[attr-defined]
        return f"{trade_id}:DISPUTED_PARSE_RECORDED"

    def on_market_tick(self, instrument_key: str, tick_price: float, tick_ts_sec: float) -> list[str]:
        events: list[str] = []
        for trade in self.trades.values():  # type: ignore[attr-defined]
            if instrument_key not in (trade.instrument_key, trade.shorthand_key):
                continue
            if trade.state == "PENDING_ENTRY":
                trig = (
                    (trade.entry_condition == "ABOVE" and tick_price >= trade.entry_low)
                    or (trade.entry_condition == "BELOW" and tick_price <= trade.entry_low)
                    or (
                        trade.entry_condition in ("CMP", "RANGE")
                        and trade.entry_low <= tick_price <= trade.entry_high
                    )
                )
                if trig:
                    trade.state = "ACTIVE"
                    trade.filled_entry_price = (
                        trade.entry_low if trade.entry_condition != "RANGE" else tick_price
                    )
                    trade.filled_at_sec = tick_ts_sec
                    events.append(f"{trade.trade_id}:FILLED@{trade.filled_entry_price}")
                    continue
            if trade.state in ("ACTIVE", "PARTIALLY_CLOSED") and trade.remaining_weight > 0:
                assert trade.filled_entry_price is not None
                mult = 1.0 if trade.direction == "BUY" else -1.0
                if trade.active_stop_loss is not None:
                    sl_hit = (
                        tick_price <= trade.active_stop_loss
                        if trade.direction == "BUY"
                        else tick_price >= trade.active_stop_loss
                    )
                    if sl_hit:
                        pts = mult * (trade.active_stop_loss - trade.filled_entry_price)
                        trade.closed_tranches.append(
                            ClosedTranche(
                                weight=trade.remaining_weight,
                                exit_price=trade.active_stop_loss,
                                points_pnl=pts,
                                reason="MECHANICAL_STOP_LOSS",
                                closed_at_sec=tick_ts_sec,
                            )
                        )
                        trade.remaining_weight = 0.0
                        trade.state = "CLOSED"
                        events.append(f"{trade.trade_id}:STOPPED_OUT@{trade.active_stop_loss}")
                        continue
                if trade.targets:
                    final_tgt = trade.targets[-1]
                    tgt_hit = tick_price >= final_tgt if trade.direction == "BUY" else tick_price <= final_tgt
                    if tgt_hit:
                        pts = mult * (final_tgt - trade.filled_entry_price)
                        trade.closed_tranches.append(
                            ClosedTranche(
                                weight=trade.remaining_weight,
                                exit_price=final_tgt,
                                points_pnl=pts,
                                reason="MECHANICAL_FINAL_TARGET",
                                closed_at_sec=tick_ts_sec,
                            )
                        )
                        trade.remaining_weight = 0.0
                        trade.state = "CLOSED"
                        events.append(f"{trade.trade_id}:TARGET_HIT@{final_tgt}")
        return events

    def run_canonical_clock_step(
        self,
        clock_ist: str,
        step_ts_sec: float,
        live_market_ltp: Mapping[str, float],
        expiring_instrument_keys: AbstractSet[str] = frozenset(),
    ) -> list[str]:
        actions: list[str] = []
        if clock_ist == "15:00":
            for t in self.trades.values():  # type: ignore[attr-defined]
                if t.state == "PENDING_ENTRY" and t.holding_horizon == "INTRADAY":
                    t.state = "CANCELLED"
                    actions.append(f"{t.trade_id}:CANCELLED_1500_UNTRIGGERED")
        elif clock_ist == "15:15":
            for t in self.trades.values():  # type: ignore[attr-defined]
                if t.state in ("ACTIVE", "PARTIALLY_CLOSED") and t.holding_horizon == "INTRADAY" and t.remaining_weight > 0:
                    assert t.filled_entry_price is not None
                    px = self._lookup_trade_ltp(t, live_market_ltp)
                    assert px is not None, f"Missing 15:15 LTP for {t.instrument_key}"
                    mult = 1.0 if t.direction == "BUY" else -1.0
                    t.closed_tranches.append(
                        ClosedTranche(
                            weight=t.remaining_weight,
                            exit_price=px,
                            points_pnl=mult * (px - t.filled_entry_price),
                            reason="INTRADAY_1515_AUTO_SQUAREOFF",
                            closed_at_sec=step_ts_sec,
                        )
                    )
                    t.remaining_weight = 0.0
                    t.state = "CLOSED"
                    actions.append(f"{t.trade_id}:INTRADAY_1515_AUTO_SQUAREOFF@{px}")
        elif clock_ist == "15:29":
            for t in self.trades.values():  # type: ignore[attr-defined]
                if (
                    (t.instrument_key in expiring_instrument_keys or t.shorthand_key in expiring_instrument_keys)
                    and t.state in ("ACTIVE", "PARTIALLY_CLOSED")
                    and t.remaining_weight > 0
                ):
                    assert t.filled_entry_price is not None
                    px = self._lookup_trade_ltp(t, live_market_ltp)
                    assert px is not None, f"Missing 15:29 LTP for {t.instrument_key}"
                    mult = 1.0 if t.direction == "BUY" else -1.0
                    t.closed_tranches.append(
                        ClosedTranche(
                            weight=t.remaining_weight,
                            exit_price=px,
                            points_pnl=mult * (px - t.filled_entry_price),
                            reason="EXPIRY_1529_FORCE_SETTLE",
                            closed_at_sec=step_ts_sec,
                        )
                    )
                    t.remaining_weight = 0.0
                    t.state = "CLOSED"
                    actions.append(f"{t.trade_id}:EXPIRY_1529_FORCE_SETTLE@{px}")
        elif clock_ist == "15:31":
            actions.append(f"{self.channel_id}:EOD_1531_RECONCILER_READY")  # type: ignore[attr-defined]
        elif clock_ist == "15:45":
            for t in self.trades.values():  # type: ignore[attr-defined]
                if t.state == "CLOSED" and not t.embargo_lifted:
                    t.embargo_lifted = True
                    actions.append(f"{t.trade_id}:EMBARGO_1545_LIFTED")
        else:
            raise ValueError(f"Unsupported canonical clock step: {clock_ist}")
        return actions
