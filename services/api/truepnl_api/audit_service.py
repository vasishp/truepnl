"""Channel summary list, 5-badge forensic audit assembler, and tamper-proof service."""

from __future__ import annotations

import truepnl_contracts as c
from truepnl_quant import WindowSlicer, parse_ist_datetime

from .bootstrap import ANCHOR_DATE_IST, BffRuntimeState, ChannelPipelineBundle
from .embargo_guard import _format_num_tokens, assert_no_embargo_leakage


def _build_unfiltered_5_badges(
    bundle: ChannelPipelineBundle,
    all_channel_records: list[c.TradeLedgerRecord],
    unfiltered_slice_b2: c.Badge2FakePrice,
    unfiltered_slice_b4: c.Badge4BrokerageBurn,
) -> c.ForensicScorecard5Badges:
    telem = bundle.telemetry
    actual_total = len(all_channel_records)
    denom = max(1, actual_total)

    deleted_losing_sim = sum(
        1
        for r in all_channel_records
        if r.is_deleted_by_admin and r.realistic_by_lag_sec[60].net_pnl_inr < 0.0
    )
    deleted_losing = max(telem.deleted_losing_count, deleted_losing_sim)
    tampered_cnt = sum(
        1 for r in all_channel_records if r.is_edited_after_post or r.is_deleted_by_admin
    )
    badge_1 = c.Badge1EditDelete(
        edit_delete_rate_pct=round((tampered_cnt / denom) * 100.0, 2) if actual_total else 0.0,
        retroactive_edit_count=telem.retroactive_edit_count,
        deleted_signal_count=telem.deleted_signal_count,
        deleted_losing_count=deleted_losing,
        total_audited_signals=actual_total,
    )

    risky_cnt = sum(
        1
        for r in all_channel_records
        if (not r.stop_loss_defined)
        or ("HERO_ZERO_LOTTERY" in r.danger_badges)
        or ("AVERAGING_DOWN_NO_SL" in r.danger_badges)
        or ("MISSING_EXPIRY_DATE" in r.danger_badges)
    )
    badge_3 = c.Badge3NoSlHeroZero(
        no_sl_or_hero_zero_ratio_pct=round((risky_cnt / denom) * 100.0, 2) if actual_total else 0.0,
        missing_sl_count=telem.missing_sl_count,
        hero_zero_count=telem.hero_zero_count,
        averaging_down_no_sl_count=telem.averaging_down_no_sl_count,
        missing_expiry_quarantine_count=telem.missing_expiry_quarantine_count,
    )
    return c.ForensicScorecard5Badges(
        badge_1_edit_delete=badge_1,
        badge_2_fake_price=unfiltered_slice_b2,
        badge_3_no_sl_hero_zero=badge_3,
        badge_4_brokerage_burn=unfiltered_slice_b4,
        badge_5_scam_and_sebi=telem.scam_and_sebi,
    )


def build_channels_list(
    runtime: BffRuntimeState, *, caller_eval_clock_ist: str | None = None
) -> c.ChannelsListApiResponse:
    eval_clk = runtime.embargo_guard.resolve_eval_clock_ist(caller_eval_clock_ist)
    linked_ids = runtime.store.list_active_user_linked_channels()
    cards: list[c.ChannelSummaryCard] = []

    for cid, bundle in runtime.bundles_by_channel.items():
        telem = bundle.telemetry
        b5 = telem.scam_and_sebi
        has_scam = (
            b5.malicious_apk_count > 0
            or b5.non_valid_upi_count > 0
            or b5.sebi_status == "SEBI_IMPERSONATION_MISMATCH"
            or len(telem.scam_flags) > 0
        )
        is_linked = cid in linked_ids

        if not bundle.specs:
            cards.append(
                c.ChannelSummaryCard(
                    channel_id=bundle.channel_id,
                    title=bundle.title,
                    handle=bundle.handle,
                    is_demo_seed=bundle.is_demo_seed,
                    is_user_linked=is_linked,
                    sebi_status=b5.sebi_status,
                    has_scam_alert=has_scam,
                    unparsed_media_call_rate_pct=telem.unparsed_media.unparsed_media_call_rate_pct,
                    embargoed_open_trades_count=0,
                    settled_signals_count=0,
                    summary_90d_claimed_inr=None,
                    summary_90d_realistic_60s_inr=None,
                    summary_90d_forgot_1515_inr=None,
                )
            )
            continue

        ledger = runtime.get_simulated_ledger(cid, eval_clk)
        eval_dt = parse_ist_datetime(eval_clk)
        visible = [r for r in ledger if parse_ist_datetime(r.signal_ts_ist) <= eval_dt]
        emb_cnt = sum(
            1 for r in visible if runtime.embargo_guard.is_trade_embargoed(r, eval_clk)
        )
        slc_90 = WindowSlicer.slice_window(
            visible,
            window="90d",
            eval_clock_ist=eval_clk,
            selected_lag_sec=60,
            has_affiliate_demat_link=telem.has_affiliate_demat_link,
            has_stream_gap_warning=telem.has_stream_gap_warning,
        )
        sim = slc_90.rupee_simulator_100k
        cards.append(
            c.ChannelSummaryCard(
                channel_id=bundle.channel_id,
                title=bundle.title,
                handle=bundle.handle,
                is_demo_seed=bundle.is_demo_seed,
                is_user_linked=is_linked,
                sebi_status=b5.sebi_status,
                has_scam_alert=has_scam,
                unparsed_media_call_rate_pct=telem.unparsed_media.unparsed_media_call_rate_pct,
                embargoed_open_trades_count=emb_cnt,
                settled_signals_count=max(0, len(visible) - emb_cnt),
                summary_90d_claimed_inr=sim.claimed_ending_inr,
                summary_90d_realistic_60s_inr=sim.realistic_60s_ending_inr,
                summary_90d_forgot_1515_inr=sim.took_and_forgot_1515_ending_inr,
            )
        )

    cards.sort(key=_channel_sort_key)
    return c.ChannelsListApiResponse(channels=cards)


def _channel_sort_key(card: c.ChannelSummaryCard) -> tuple[bool, bool, int, str]:
    """Order user-linked first, then populated before empty, then deterministic channel_id DESC."""
    is_populated = (
        card.settled_signals_count > 0 or card.embargoed_open_trades_count > 0
    )
    numeric_id = int(card.channel_id.split("_", 1)[1])
    return (
        not card.is_user_linked,
        not is_populated,
        -numeric_id,
        card.channel_id,
    )


def build_channel_audit(
    runtime: BffRuntimeState,
    *,
    channel_id: str,
    window: c.WindowKey = "90d",
    lag_sec: c.ReactionLagSec = 60,
    joined_at: str | None = None,
    exclude_no_sl: bool = False,
    caller_eval_clock_ist: str | None = None,
) -> c.ChannelAuditApiResponse:
    norm_cid = c.normalize_channel_id(channel_id)
    bundle = runtime.bundles_by_channel.get(norm_cid)
    head = runtime.store.get_channel_head(norm_cid)
    if bundle is None or head is None:
        raise KeyError(f"Unknown channel_id: {norm_cid}")

    eval_clk = runtime.embargo_guard.resolve_eval_clock_ist(caller_eval_clock_ist)
    telem = bundle.telemetry
    if not bundle.specs:
        return c.EmptyChannelAuditResponse(
            channel_id=bundle.channel_id,
            title=bundle.title,
            handle=bundle.handle,
            sebi_status=telem.scam_and_sebi.sebi_status,
            last_ingested_at_ist=head.last_ingested_at_ist,
            message_events_count=head.latest_seq_no,
            latest_chain_head_sha256=head.latest_event_hash,
        )

    is_linked = norm_cid in runtime.store.list_active_user_linked_channels()
    resolved_joined: str | None = joined_at
    if window == "since_joined" and not resolved_joined:
        link_rec = runtime.store.get_channel_link("default_local_user", norm_cid)
        resolved_joined = (
            link_rec.joined_at_ist
            if (link_rec and link_rec.status == "ACTIVE")
            else c.DEFAULT_DEMO_JOINED_AT_IST
        )

    ledger = runtime.get_simulated_ledger(norm_cid, eval_clk)
    eval_dt = parse_ist_datetime(eval_clk)
    visible_all = [r for r in ledger if parse_ist_datetime(r.signal_ts_ist) <= eval_dt]
    gap_flag = head.has_stream_gap_warning or telem.has_stream_gap_warning

    slc = WindowSlicer.slice_window(
        visible_all,
        window=window,
        eval_clock_ist=eval_clk,
        selected_lag_sec=lag_sec,
        exclude_no_sl=exclude_no_sl,
        joined_at_ist=resolved_joined,
        has_affiliate_demat_link=telem.has_affiliate_demat_link,
        has_stream_gap_warning=gap_flag,
    )
    badges_5 = _build_unfiltered_5_badges(
        bundle, visible_all, slc.forensic_2_fake_price, slc.forensic_4_brokerage_burn
    )
    merkle_root, _ = runtime.store.get_merkle_proof_for_channel(norm_cid, ANCHOR_DATE_IST)

    projected_rows: list[c.AuditedTradeRow] = []
    forbidden_tokens: list[str] = []
    embargoed_count = 0
    spec_by_sig = {s.exec_input.signal_id: s.exec_input for s in bundle.specs}

    for rec in slc.filtered_trades:
        row = runtime.embargo_guard.project_trade_row(
            rec, eval_clock_ist=eval_clk, selected_lag_sec=lag_sec
        )
        if row.kind == "EMBARGOED_INTRADAY_TRADE":
            embargoed_count += 1
            raw_spec = spec_by_sig.get(rec.signal_id)
            if raw_spec is not None and raw_spec.option_strike is not None:
                forbidden_tokens.extend(_format_num_tokens([raw_spec.option_strike]))
        projected_rows.append(row)

    response = c.PopulatedChannelAuditResponse(
        channel_id=bundle.channel_id,
        title=bundle.title,
        handle=bundle.handle,
        is_demo_seed=bundle.is_demo_seed,
        is_user_linked=is_linked,
        window=window,
        effective_joined_at_ist=slc.effective_joined_at_ist,
        reaction_lag_sec=lag_sec,
        exclude_no_sl=exclude_no_sl,
        embargoed_open_trades_count=embargoed_count,
        has_stream_gap_warning=gap_flag,
        latest_chain_head_sha256=head.latest_event_hash,
        worm_merkle_root_sha256=merkle_root,
        rupee_simulator_100k=slc.rupee_simulator_100k,
        max_drawdown_realistic_pct=slc.max_drawdown_realistic_pct,
        max_drawdown_forgot_pct=slc.max_drawdown_forgot_pct,
        series=slc.series,
        forensic_5_badges=badges_5,
        unparsed_media=telem.unparsed_media,
        danger_counts=slc.danger_counts,
        trades=projected_rows,
    )
    if forbidden_tokens:
        assert_no_embargo_leakage(
            response.model_dump_json(), forbidden_tokens=forbidden_tokens
        )
    return response


def build_trade_proof_response(
    runtime: BffRuntimeState,
    *,
    channel_id: str,
    trade_id: str,
    caller_eval_clock_ist: str | None = None,
) -> c.TradeTamperAndCostProof:
    norm_cid = c.normalize_channel_id(channel_id)
    bundle = runtime.bundles_by_channel.get(norm_cid)
    head = runtime.store.get_channel_head(norm_cid)
    if bundle is None or head is None:
        raise KeyError(f"Unknown channel_id: {norm_cid}")

    eval_clk = runtime.embargo_guard.resolve_eval_clock_ist(caller_eval_clock_ist)
    ledger = runtime.get_simulated_ledger(norm_cid, eval_clk)
    target = next((r for r in ledger if r.trade_id == trade_id), None)
    if target is None:
        raise KeyError(f"Unknown trade_id '{trade_id}' on channel {norm_cid}")

    origin_msg_id = int(target.signal_id.split("_v")[0])
    all_events = runtime.store.get_channel_events(norm_cid, verify=True)
    wanted_ids = set(target.source_event_ids)
    matched = [
        ev for ev in all_events if ev.event_id in wanted_ids or ev.telegram_msg_id == origin_msg_id
    ]
    merkle_root, siblings = runtime.store.get_merkle_proof_for_channel(norm_cid, ANCHOR_DATE_IST)
    return runtime.embargo_guard.build_trade_proof(
        target,
        matched,
        channel_noforwards_default=bundle.noforwards_default,
        merkle_root_sha256=merkle_root,
        merkle_siblings=siblings,
        eval_clock_ist=eval_clk,
    )
