"""Formal verification & negative mutation gate for all 4 TrueP&L invariants."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import httpx
import pytest

import truepnl_contracts as c
from truepnl_api.bootstrap import ANCHOR_DATE_IST
from truepnl_api.embargo_guard import EmbargoLeakageError, assert_no_embargo_leakage
from truepnl_api.main import create_app
from truepnl_quant import (
    ConservationInvariantError,
    WindowSlicer,
    parse_ist_datetime,
    verify_rupee_conservation_invariant,
    verify_since_joined_isolation_invariant,
)
from truepnl_telegram import (
    ArchivedMessageEvent,
    ChannelDailyTip,
    DailyMerkleAnchor,
    TamperVerificationError,
    compute_event_sha256,
    verify_channel_chain,
    verify_merkle_proof,
)

ALL_WINDOWS: tuple[c.WindowKey, ...] = (
    "7d",
    "30d",
    "90d",
    "Q1",
    "Q2",
    "last_100_trades",
    "since_joined",
)
POPULATED_SEED_CHANNELS: tuple[str, ...] = (
    "tg_1987654321",
    "tg_1845120987",
    "tg_1770043210",
)
LAGS: tuple[c.ReactionLagSec, ...] = (30, 60, 180)


def _rebuild_forged_chain(
    events: list[ArchivedMessageEvent],
) -> tuple[list[ArchivedMessageEvent], str]:
    """Recompute seq_no, prev_event_hash, and event_sha256 to simulate local DB rewrite."""
    forged: list[ArchivedMessageEvent] = []
    prev_hash = c.GENESIS_HASH
    for idx, ev in enumerate(events, start=1):
        re_seq = ev.model_copy(update={"seq_no": idx, "prev_event_hash": prev_hash})
        digest = compute_event_sha256(re_seq.canonical_body())
        final_ev = re_seq.model_copy(update={"event_sha256": digest})
        forged.append(final_ev)
        prev_hash = digest
    return forged, prev_hash


def test_invariant_1_conservation_and_drift_mutations(tmp_path: Path) -> None:
    """Prove zero-residual rupee conservation across 126 slices + +INR 5.00 fault detection."""
    app = create_app(env="local", sqlite_path=tmp_path / "inv1.sqlite3")
    rt = app.state.runtime if hasattr(app.state, "runtime") and app.state.runtime else None
    if rt is None:
        async def _boot() -> None:
            async with app.router.lifespan_context(app):
                _assert_inv1(app)
        asyncio.run(_boot())
    else:
        _assert_inv1(app)


def _assert_inv1(app: object) -> None:
    runtime = getattr(app, "state").runtime
    sample_sim: c.RupeeSimulator100k | None = None
    checked = 0
    for cid in POPULATED_SEED_CHANNELS:
        ledger = runtime.get_simulated_ledger(cid, c.DEFAULT_LOCAL_REF_CLOCK_IST)
        for win in ALL_WINDOWS:
            for lag in LAGS:
                for excl in (False, True):
                    slc = WindowSlicer.slice_window(
                        ledger,
                        window=win,
                        eval_clock_ist=c.DEFAULT_LOCAL_REF_CLOCK_IST,
                        selected_lag_sec=lag,
                        exclude_no_sl=excl,
                        joined_at_ist=(c.DEFAULT_DEMO_JOINED_AT_IST if win == "since_joined" else None),
                    )
                    verify_rupee_conservation_invariant(slc.rupee_simulator_100k)
                    if (
                        sample_sim is None
                        and cid == "tg_1987654321"
                        and win == "90d"
                        and lag == 60
                        and not excl
                    ):
                        sample_sim = slc.rupee_simulator_100k
                    if cid == "tg_1845120987" and win == "90d" and lag == 60 and not excl:
                        alpha_sim = slc.rupee_simulator_100k
                        assert alpha_sim.claimed_ending_inr > alpha_sim.realistic_60s_ending_inr
                        assert alpha_sim.realistic_60s_ending_inr > alpha_sim.took_and_forgot_1515_ending_inr
                        assert alpha_sim.took_and_forgot_1515_ending_inr > 100_000.0
                        assert slc.max_drawdown_realistic_pct > 0.0
                    checked += 1

    assert checked == 126
    assert sample_sim is not None
    assert sample_sim.claimed_ending_inr > 125_000.0
    assert sample_sim.realistic_30s_ending_inr > sample_sim.realistic_60s_ending_inr
    assert sample_sim.realistic_60s_ending_inr > sample_sim.realistic_180s_ending_inr
    assert sample_sim.realistic_180s_ending_inr > sample_sim.took_and_forgot_1515_ending_inr

    # Mutation 1a: Inject +INR 5.00 drift into realistic_60s & selected_realistic_ending_inr
    drifted_realistic = sample_sim.model_copy(
        update={
            "selected_realistic_ending_inr": round(sample_sim.selected_realistic_ending_inr + 5.00, 2),
            "realistic_60s_ending_inr": round(sample_sim.realistic_60s_ending_inr + 5.00, 2),
        }
    )
    with pytest.raises(ConservationInvariantError):
        verify_rupee_conservation_invariant(drifted_realistic)

    # Mutation 1b: Inject +INR 5.00 drift into took_and_forgot_1515_ending_inr
    drifted_forgot = sample_sim.model_copy(
        update={
            "took_and_forgot_1515_ending_inr": round(
                sample_sim.took_and_forgot_1515_ending_inr + 5.00, 2
            ),
        }
    )
    with pytest.raises(ConservationInvariantError):
        verify_rupee_conservation_invariant(drifted_forgot)

    # Mutation 1c: Inject +INR 5.00 drift into reconciliation_residual_inr
    drifted_residual = sample_sim.model_copy(
        update={"reconciliation_residual_inr": 5.00}
    )
    with pytest.raises(ConservationInvariantError):
        verify_rupee_conservation_invariant(drifted_residual)


def test_invariant_2_since_joined_isolation_and_carry_mutations(tmp_path: Path) -> None:
    """Prove 0.00 pre-join carry contamination on since_joined + pre-join trade injection fault."""

    async def _run() -> None:
        app = create_app(env="local", sqlite_path=tmp_path / "inv2.sqlite3")
        async with app.router.lifespan_context(app):
            runtime = app.state.runtime
            join_iso = c.DEFAULT_DEMO_JOINED_AT_IST  # 2026-03-15T11:42:00+05:30
            join_dt = parse_ist_datetime(join_iso)

            for cid in POPULATED_SEED_CHANNELS:
                ledger = runtime.get_simulated_ledger(cid, c.DEFAULT_LOCAL_REF_CLOCK_IST)
                for lag in LAGS:
                    for excl in (False, True):
                        slc = WindowSlicer.slice_window(
                            ledger,
                            window="since_joined",
                            eval_clock_ist=c.DEFAULT_LOCAL_REF_CLOCK_IST,
                            selected_lag_sec=lag,
                            exclude_no_sl=excl,
                            joined_at_ist=join_iso,
                        )
                        verify_since_joined_isolation_invariant(
                            ledger,
                            slc,
                            joined_at_ist=join_iso,
                            eval_clock_ist=c.DEFAULT_LOCAL_REF_CLOCK_IST,
                            selected_lag_sec=lag,
                            exclude_no_sl=excl,
                        )

            jackpot_ledger = runtime.get_simulated_ledger(
                "tg_1987654321", c.DEFAULT_LOCAL_REF_CLOCK_IST
            )
            clean_slice = WindowSlicer.slice_window(
                jackpot_ledger,
                window="since_joined",
                eval_clock_ist=c.DEFAULT_LOCAL_REF_CLOCK_IST,
                selected_lag_sec=60,
                exclude_no_sl=False,
                joined_at_ist=join_iso,
            )

            pre_join_candidates = [
                r for r in jackpot_ledger if parse_ist_datetime(r.signal_ts_ist) < join_dt
            ]
            if pre_join_candidates:
                pre_join_carry = pre_join_candidates[0]
            else:
                # Synthesize a cloned pre-join open carry record anchored before 2026-03-15T11:42:00+05:30
                pre_join_carry = jackpot_ledger[0].model_copy(
                    update={"signal_ts_ist": "2026-03-13T10:15:00+05:30"}
                )
                jackpot_ledger = [pre_join_carry, *jackpot_ledger]

            # Mutation 2a: Inject pre-join carry trade into since_joined filtered_trades
            contaminated_rows_slice = clean_slice.model_copy(
                update={"filtered_trades": [pre_join_carry, *clean_slice.filtered_trades]}
            )
            with pytest.raises(ConservationInvariantError):
                verify_since_joined_isolation_invariant(
                    jackpot_ledger,
                    contaminated_rows_slice,
                    joined_at_ist=join_iso,
                    eval_clock_ist=c.DEFAULT_LOCAL_REF_CLOCK_IST,
                )

            # Mutation 2b: Inject pre-join MTM carry P&L drift into simulator balance
            contaminated_sim = clean_slice.rupee_simulator_100k.model_copy(
                update={
                    "selected_realistic_ending_inr": round(
                        clean_slice.rupee_simulator_100k.selected_realistic_ending_inr - 1250.0, 2
                    ),
                    "realistic_60s_ending_inr": round(
                        clean_slice.rupee_simulator_100k.realistic_60s_ending_inr - 1250.0, 2
                    ),
                }
            )
            contaminated_bal_slice = clean_slice.model_copy(
                update={"rupee_simulator_100k": contaminated_sim}
            )
            with pytest.raises(ConservationInvariantError):
                verify_since_joined_isolation_invariant(
                    jackpot_ledger,
                    contaminated_bal_slice,
                    joined_at_ist=join_iso,
                    eval_clock_ist=c.DEFAULT_LOCAL_REF_CLOCK_IST,
                )

    asyncio.run(_run())


def test_invariant_3_sha256_chain_bio_delete_and_worm_merkle_mutations(tmp_path: Path) -> None:
    """Prove SHA-256 chain & RFC 6962 WORM Merkle anchor catch 1-char edits, deletes, and rewrites."""

    async def _run() -> None:
        app = create_app(env="local", sqlite_path=tmp_path / "inv3.sqlite3")
        async with app.router.lifespan_context(app):
            store = app.state.runtime.store
            tips: list[ChannelDailyTip] = []
            for cid in c.SEED_CHANNEL_IDS:
                head = store.verify_channel_integrity(cid)
                store.verify_against_merkle_anchor(cid, ANCHOR_DATE_IST)
                tips.append(
                    ChannelDailyTip(
                        channel_id=cid,
                        date_ist=ANCHOR_DATE_IST,
                        latest_seq_no=head.latest_seq_no,
                        latest_event_hash=head.latest_event_hash,
                    )
                )

            merkle_anchor = DailyMerkleAnchor(ANCHOR_DATE_IST, tips)
            events = store.get_channel_events("tg_1987654321", verify=True)
            head_jackpot = store.get_channel_head("tg_1987654321")
            assert head_jackpot is not None

            # Baseline passes
            ok, msg = verify_channel_chain(
                events,
                head_jackpot.latest_seq_no,
                head_jackpot.latest_event_hash,
                raise_on_error=True,
            )
            assert ok and msg == "OK"

            # Mutation 3a: Mutate 1 character of CHANNEL_BIO_UPDATED event text
            bio_idx = next(
                i for i, e in enumerate(events) if e.event_type == "CHANNEL_BIO_UPDATED"
            )
            bio_orig = events[bio_idx]
            assert bio_orig.raw_text is not None and len(bio_orig.raw_text) > 0
            flipped_char = "Z" if bio_orig.raw_text[-1] != "Z" else "Y"
            mutated_bio_chain = list(events)
            mutated_bio_chain[bio_idx] = bio_orig.model_copy(
                update={"raw_text": bio_orig.raw_text[:-1] + flipped_char}
            )
            with pytest.raises(TamperVerificationError):
                verify_channel_chain(
                    mutated_bio_chain,
                    head_jackpot.latest_seq_no,
                    head_jackpot.latest_event_hash,
                    raise_on_error=True,
                )

            # Mutation 3b: Mutate 1 character of MESSAGE_CREATED event text
            msg_idx = next(
                i
                for i, e in enumerate(events)
                if e.event_type == "MESSAGE_CREATED" and e.raw_text
            )
            msg_orig = events[msg_idx]
            assert msg_orig.raw_text is not None
            flipped_m = "9" if msg_orig.raw_text[-1] != "9" else "8"
            mutated_msg_chain = list(events)
            mutated_msg_chain[msg_idx] = msg_orig.model_copy(
                update={"raw_text": msg_orig.raw_text[:-1] + flipped_m}
            )
            with pytest.raises(TamperVerificationError):
                verify_channel_chain(
                    mutated_msg_chain,
                    head_jackpot.latest_seq_no,
                    head_jackpot.latest_event_hash,
                    raise_on_error=True,
                )

            # Mutation 3c: Delete 1 losing MESSAGE_CREATED row (find message later deleted/losing)
            deleted_target_msg_ids = {
                e.telegram_msg_id for e in events if e.event_type == "MESSAGE_DELETED"
            }
            losing_idx = next(
                (
                    i
                    for i, e in enumerate(events)
                    if e.event_type == "MESSAGE_CREATED"
                    and e.telegram_msg_id in deleted_target_msg_ids
                ),
                msg_idx,
            )
            deleted_row_chain = [e for i, e in enumerate(events) if i != losing_idx]
            with pytest.raises(TamperVerificationError):
                verify_channel_chain(
                    deleted_row_chain,
                    head_jackpot.latest_seq_no,
                    head_jackpot.latest_event_hash,
                    raise_on_error=True,
                )

            # Mutation 3d: Full local chain rewrite after deleting losing row vs RFC 6962 WORM Merkle root
            forged_events, forged_head_hash = _rebuild_forged_chain(deleted_row_chain)
            # Local chain appears internally consistent if attacker also rewrites local head...
            local_ok, _ = verify_channel_chain(
                forged_events, len(forged_events), forged_head_hash, raise_on_error=True
            )
            assert local_ok is True
            # ...but RFC 6962 WORM DailyMerkleAnchor provably rejects the rewritten tip!
            forged_tip = ChannelDailyTip(
                channel_id="tg_1987654321",
                date_ist=ANCHOR_DATE_IST,
                latest_seq_no=len(forged_events),
                latest_event_hash=forged_head_hash,
            )
            siblings = merkle_anchor.generate_proof("tg_1987654321")
            with pytest.raises(TamperVerificationError):
                verify_merkle_proof(
                    forged_tip,
                    siblings,
                    merkle_anchor.root_hash,
                    raise_on_error=True,
                )

    asyncio.run(_run())


def test_invariant_4_sebi_1545_embargo_and_leakage_mutations(tmp_path: Path) -> None:
    """Prove SEBI 15:45 IST embargo across 4 endpoints at 11:30 & 15:35 IST + cloud override lock."""

    async def _run() -> None:
        app = create_app(env="local", sqlite_path=tmp_path / "inv4_local.sqlite3")
        forbidden_tokens = ("24600", "132", "132.0", "165", "165.0", "108", "108.0")

        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://testserver"
            ) as client:
                for clk in ("2026-04-06T11:30:00+05:30", "2026-04-06T15:35:00+05:30"):
                    aud_res = await client.get(
                        "/api/v1/channels/tg_1770043210/audit",
                        params={"eval_clock_ist": clk},
                    )
                    assert aud_res.status_code == 200
                    aud_json = aud_res.json()
                    assert aud_json["embargoed_open_trades_count"] == 1
                    assert_no_embargo_leakage(aud_res.text, forbidden_tokens=forbidden_tokens)

                    emb_row = next(
                        t for t in aud_json["trades"] if t["kind"] == "EMBARGOED_INTRADAY_TRADE"
                    )
                    prf_res = await client.get(
                        f"/api/v1/channels/tg_1770043210/trades/{emb_row['trade_id']}/proof",
                        params={"eval_clock_ist": clk},
                    )
                    assert prf_res.status_code == 403
                    assert prf_res.json()["detail"]["code"] == "EMBARGO_ACTIVE"
                    assert_no_embargo_leakage(prf_res.text, forbidden_tokens=forbidden_tokens)

                    bot_res = await client.post(
                        "/api/v1/bot/forward-check",
                        json={
                            "raw_text": "BUY NIFTY 07APR 24600 CE CMP 132 SL 108 TGT 165",
                            "forward_date_ist": "2026-04-06T11:20:00+05:30",
                            "source_channel_title": "Institutional QIB Block Pool",
                            "eval_clock_ist": clk,
                        },
                    )
                    assert bot_res.status_code == 200
                    assert bot_res.json()["verdict"] == "INTRADAY_EMBARGO_MASKED"
                    assert_no_embargo_leakage(bot_res.text, forbidden_tokens=forbidden_tokens)

                    wh_res = await client.post(
                        "/api/v1/webhooks/telegram-bot",
                        params={"eval_clock_ist": clk},
                        headers={"X-Telegram-Bot-Api-Secret-Token": "truepnl-local-bot-secret"},
                        json={
                            "update_id": 8801,
                            "message": {
                                "message_id": 77,
                                "date": 1775454600,
                                "text": "BUY NIFTY 07APR 24600 CE CMP 132 SL 108 TGT 165",
                            },
                        },
                    )
                    assert wh_res.status_code == 200
                    assert wh_res.json()["verdict"]["verdict"] == "INTRADAY_EMBARGO_MASKED"
                    assert_no_embargo_leakage(wh_res.text, forbidden_tokens=forbidden_tokens)

                    # Mutation 4a & 4b: Injecting unredacted option_strike or live LTP float at 11:30 & 15:35 IST
                    cloned_audit = json.loads(aud_res.text)
                    cloned_audit["leaked_option_strike"] = "NIFTY 07APR 24600 CE"
                    with pytest.raises(EmbargoLeakageError):
                        assert_no_embargo_leakage(
                            json.dumps(cloned_audit), forbidden_tokens=forbidden_tokens
                        )

                    cloned_bot = json.loads(bot_res.text)
                    cloned_bot["live_ltp_inr"] = 132.0
                    with pytest.raises(EmbargoLeakageError):
                        assert_no_embargo_leakage(
                            json.dumps(cloned_bot), forbidden_tokens=forbidden_tokens
                        )

        # Verify TRUEPNL_ENV=cloud ignores caller eval_clock_ist=16:00 IST across all 4 endpoints
        cloud_app = create_app(
            env="cloud",
            sqlite_path=tmp_path / "inv4_cloud.sqlite3",
            use_local_adapters_for_test=True,
            cloud_wall_clock_fn=lambda: "2026-04-06T15:35:00+05:30",
        )
        async with cloud_app.router.lifespan_context(cloud_app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=cloud_app), base_url="http://testserver"
            ) as c_client:
                c_aud = await c_client.get(
                    "/api/v1/channels/tg_1770043210/audit",
                    params={"eval_clock_ist": "2026-04-06T16:00:00+05:30"},
                )
                assert c_aud.status_code == 200
                assert c_aud.json()["embargoed_open_trades_count"] == 1
                assert_no_embargo_leakage(c_aud.text, forbidden_tokens=forbidden_tokens)

                c_prf = await c_client.get(
                    "/api/v1/channels/tg_1770043210/trades/trd_tg_1770043210_3005_v1/proof",
                    params={"eval_clock_ist": "2026-04-06T16:00:00+05:30"},
                )
                assert c_prf.status_code == 403

                c_bot = await c_client.post(
                    "/api/v1/bot/forward-check",
                    json={
                        "raw_text": "BUY NIFTY 07APR 24600 CE CMP 132 SL 108 TGT 165",
                        "forward_date_ist": "2026-04-06T11:20:00+05:30",
                        "source_channel_title": "Institutional QIB Block Pool",
                        "eval_clock_ist": "2026-04-06T16:00:00+05:30",
                    },
                )
                assert c_bot.status_code == 200
                assert c_bot.json()["verdict"] == "INTRADAY_EMBARGO_MASKED"

                c_wh = await c_client.post(
                    "/api/v1/webhooks/telegram-bot",
                    params={"eval_clock_ist": "2026-04-06T16:00:00+05:30"},
                    headers={"X-Telegram-Bot-Api-Secret-Token": "truepnl-local-bot-secret"},
                    json={
                        "update_id": 8802,
                        "message": {
                            "message_id": 78,
                            "date": 1775454600,
                            "text": "BUY NIFTY 07APR 24600 CE CMP 132 SL 108 TGT 165",
                        },
                    },
                )
                assert c_wh.status_code == 200
                assert c_wh.json()["verdict"]["verdict"] == "INTRADAY_EMBARGO_MASKED"

    asyncio.run(_run())
