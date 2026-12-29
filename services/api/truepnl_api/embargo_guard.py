"""Central SEBI 15:45 IST post-market embargo and noforwards redaction boundary (DEC-07)."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import datetime
import os
import re

import truepnl_contracts as c
from truepnl_quant import IST_OFFSET, build_audited_trade_row, format_ist_iso, parse_ist_datetime
from truepnl_telegram import ArchivedMessageEvent, epoch_sec_to_ist_iso

NOFORWARDS_MASK_TEXT: str = (
    "[Protected channel content masked due to Telegram noforwards setting]"
)

EMBARGO_PROOF_DETAIL: dict[str, str] = {
    "code": "EMBARGO_ACTIVE",
    "message": "Intraday trade proof remains embargoed until 15:45 IST post-market close.",
}


class EmbargoActiveError(PermissionError):
    """Raised when a caller requests raw event proof before 15:45 IST embargo lift."""


class EmbargoLeakageError(AssertionError):
    """Raised if an embargoed response contains open strike, target, SL, or live LTP values."""


def _default_cloud_wall_clock_ist() -> str:
    return format_ist_iso(datetime.now(IST_OFFSET))


def _format_num_tokens(values: Sequence[float | None]) -> tuple[str, ...]:
    tokens: list[str] = []
    for val in values:
        if val is None or val == 0.0:
            continue
        f_val = float(val)
        if f_val.is_integer():
            tokens.append(str(int(f_val)))
        tokens.append(f"{f_val:.2f}".rstrip("0").rstrip("."))
        tokens.append(f"{f_val:.1f}")
    return tuple(dict.fromkeys(t for t in tokens if len(t) >= 3))


def assert_no_embargo_leakage(
    serialized_json: str,
    *,
    forbidden_tokens: Sequence[str] = (),
) -> None:
    """Verify serialized HTTP JSON contains zero BNS 356 epithets and zero forbidden embargo tokens."""
    c.assert_bns356_compliant(serialized_json)
    for token in forbidden_tokens:
        if not token:
            continue
        pattern = re.compile(rf"(?<![0-9A-Za-z_]){re.escape(token)}(?![0-9A-Za-z_])")
        # Ignore ISO timestamp substrings such as 2026-04-06T11:30:00+05:30
        scrubbed_ts = re.sub(
            r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})",
            "",
            serialized_json,
        )
        scrubbed_ids = re.sub(r"trd_tg_\d+_\d+_v\d+|tg_\d+", "", scrubbed_ts)
        if pattern.search(scrubbed_ids):
            raise EmbargoLeakageError(
                f"SEBI 15:45 IST embargo token '{token}' leaked in response payload"
            )


class EmbargoGuard:
    """Single canonical SEBI 15:45 IST redaction and clock resolution boundary."""

    def __init__(
        self,
        *,
        env: str = "local",
        local_ref_clock_ist: str | None = None,
        cloud_wall_clock_fn: Callable[[], str] | None = None,
    ) -> None:
        self.env: c.Literal["local", "cloud"] = (
            "cloud" if env.strip().lower() == "cloud" else "local"
        )
        self._local_ref_clock_ist = local_ref_clock_ist
        self._cloud_clock_fn = cloud_wall_clock_fn or _default_cloud_wall_clock_ist

    def resolve_eval_clock_ist(self, caller_override_ist: str | None = None) -> str:
        """Resolve effective IST evaluation clock; ignore caller overrides in cloud mode."""
        if self.env == "cloud":
            return format_ist_iso(parse_ist_datetime(self._cloud_clock_fn()))

        if caller_override_ist is not None and caller_override_ist.strip():
            return format_ist_iso(parse_ist_datetime(caller_override_ist))

        configured = (
            self._local_ref_clock_ist
            or os.environ.get("TRUEPNL_LOCAL_REF_CLOCK_IST")
            or c.DEFAULT_LOCAL_REF_CLOCK_IST
        )
        return format_ist_iso(parse_ist_datetime(configured))

    @staticmethod
    def is_trade_embargoed(trade: c.TradeLedgerRecord, eval_clock_ist: str) -> bool:
        if trade.execution_status == "OPEN_MTM":
            return True
        eval_dt = parse_ist_datetime(eval_clock_ist)
        emb_dt = parse_ist_datetime(trade.embargo_until_ist)
        return eval_dt < emb_dt

    def project_trade_row(
        self,
        trade: c.TradeLedgerRecord,
        *,
        eval_clock_ist: str,
        selected_lag_sec: c.ReactionLagSec = 60,
    ) -> c.AuditedTradeRow:
        row = build_audited_trade_row(
            trade,
            eval_clock_ist=eval_clock_ist,
            selected_lag_sec=selected_lag_sec,
        )
        if self.is_trade_embargoed(trade, eval_clock_ist):
            assert row.kind == "EMBARGOED_INTRADAY_TRADE"
        return row

    def build_trade_proof(
        self,
        trade: c.TradeLedgerRecord,
        events: Sequence[ArchivedMessageEvent],
        *,
        channel_noforwards_default: bool,
        merkle_root_sha256: str,
        merkle_siblings: Sequence[c.MerkleSiblingItem],
        eval_clock_ist: str,
    ) -> c.TradeTamperAndCostProof:
        if self.is_trade_embargoed(trade, eval_clock_ist):
            raise EmbargoActiveError(EMBARGO_PROOF_DETAIL["message"])

        noforwards_active = bool(channel_noforwards_default) or any(
            ev.noforwards for ev in events
        )
        proof_events: list[c.ArchivedEventProofItem] = []
        for ev in sorted(events, key=lambda item: item.seq_no):
            mask_this = noforwards_active or ev.noforwards
            obs_ist = (
                epoch_sec_to_ist_iso(ev.telegram_edit_date)
                if ev.event_type == "MESSAGE_EDITED" and ev.telegram_edit_date is not None
                else ev.server_ingested_at_ist
            )
            proof_events.append(
                c.ArchivedEventProofItem(
                    event_id=ev.event_id,
                    seq_no=ev.seq_no,
                    event_type=ev.event_type,
                    observed_at_ist=obs_ist,
                    raw_text_or_masked=NOFORWARDS_MASK_TEXT if mask_this else ev.raw_text,
                    is_text_masked_for_noforwards=mask_this,
                    prev_event_hash=ev.prev_event_hash,
                    event_sha256=ev.event_sha256,
                )
            )

        out60 = trade.realistic_by_lag_sec[60]
        settled_status: c.SettledExecutionStatus = (
            trade.execution_status  # type: ignore[assignment]
            if trade.execution_status != "OPEN_MTM"
            else "CLOSED"
        )
        return c.TradeTamperAndCostProof(
            trade_id=trade.trade_id,
            channel_id=trade.channel_id,
            instrument_display=trade.instrument_display,
            execution_status=settled_status,
            noforwards_active=noforwards_active,
            is_disputed_parse=trade.is_disputed_parse,
            dispute_notes=list(trade.dispute_notes),
            events=proof_events,
            merkle_root_sha256=merkle_root_sha256,
            merkle_siblings=list(merkle_siblings),
            cost_breakdown=out60.cost_breakdown,
            claimed_pnl_inr=trade.claimed_pnl_inr,
            realistic_60s_net_pnl_inr=out60.net_pnl_inr,
            forgot_1515_net_pnl_inr=trade.forgot_1515_net_pnl_inr,
        )

    @staticmethod
    def build_embargo_masked_bot_verdict(
        *,
        embargo_lifts_at_ist: str,
        fake_running_price_detected: bool,
        danger_badges: Sequence[c.DangerBadgeCode],
        scam_flags: Sequence[str],
        sebi_status: c.SebiStatus,
        sensitive_numbers: Sequence[float | None] = (),
    ) -> c.BotIntradayEmbargoMaskedVerdict:
        clean_badges = [b for b in danger_badges if b != "FAKE_RUNNING_PRICE"]
        if fake_running_price_detected:
            summary = (
                "Live intraday call is locked until 15:45 IST after market close per SEBI "
                "live-price rules. Strike, entry, target, and stop-loss prices stay hidden "
                "until settlement, though an entry-price gap vs exchange candles is flagged."
            )
        else:
            summary = (
                "Live intraday call is locked until 15:45 IST after market close per SEBI "
                "live-price rules. Strike, entry, target, and stop-loss prices stay hidden "
                "until session settlement."
            )
        verdict = c.BotIntradayEmbargoMaskedVerdict(
            embargo_lifts_at_ist=embargo_lifts_at_ist,
            fake_running_price_detected=fake_running_price_detected,
            danger_badges=clean_badges,
            scam_flags=list(dict.fromkeys(scam_flags)),
            sebi_status=sebi_status,
            objective_summary_copy=summary,
        )
        assert_no_embargo_leakage(
            verdict.model_dump_json(),
            forbidden_tokens=_format_num_tokens(sensitive_numbers),
        )
        return verdict
