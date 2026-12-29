"""Startup seed ingestion, SHA-256 + RFC 6962 Merkle verification, and clock-memoized ledger runtime."""

from __future__ import annotations

from collections.abc import Callable
import os
from pathlib import Path
import tempfile

import truepnl_contracts as c
from truepnl_parser import (
    DeterministicFixtureExtractor,
    IntentExtractor,
    build_intent_extractor,
)
from truepnl_quant import (
    MarketCandleProvider,
    QuantExecutionEngine,
    SeededFixtureCandleProvider,
    WindowSlicer,
    create_market_provider,
    parse_ist_datetime,
)
from truepnl_telegram import (
    ArchiveStore,
    BotOriginParser,
    ChannelDailyTip,
    DailyMerkleAnchor,
    QrAuthCoordinator,
    SimulatedThreeLineTrade,
    SqliteAppendOnlyStore,
    TamperVerificationError,
    create_archive_store,
)

from .embargo_guard import EmbargoGuard
from .pipeline_builder import (
    ChannelPipelineBundle,
    SeededSpecItem,
    archived_to_raw_event,
    build_channel_pipeline_bundle,
)

DEMO_POST_MARKET_CLOCK_IST: str = "2026-04-06T16:00:00+05:30"
ANCHOR_DATE_IST: str = "2026-04-06"


class BffRuntimeState:
    """Single-owner runtime state for services/api initialized during FastAPI lifespan."""

    def __init__(
        self,
        *,
        env: str | None = None,
        sqlite_path: str | Path | None = None,
        seeds_dir: str | Path | None = None,
        local_ref_clock_ist: str | None = None,
        cloud_wall_clock_fn: Callable[[], str] | None = None,
        use_local_adapters_for_test: bool = False,
    ) -> None:
        raw_env = (env or os.environ.get("TRUEPNL_ENV", "local")).strip().lower()
        self.env: c.Literal["local", "cloud"] = "cloud" if raw_env == "cloud" else "local"
        self.seeds_dir = c.resolve_seeds_dir(seeds_dir)
        self._temp_dir: tempfile.TemporaryDirectory[str] | None = None

        use_local_io = (self.env == "local") or use_local_adapters_for_test
        if use_local_io:
            resolved_db = sqlite_path or os.environ.get("TRUEPNL_SQLITE_PATH")
            if not resolved_db:
                self._temp_dir = tempfile.TemporaryDirectory(prefix="truepnl_api_")
                resolved_db = str(Path(self._temp_dir.name) / "truepnl_local.sqlite3")
            self.store: ArchiveStore = SqliteAppendOnlyStore(resolved_db)
            self.candle_provider: MarketCandleProvider = SeededFixtureCandleProvider(
                seeds_dir=self.seeds_dir
            )
            self.extractor: IntentExtractor = DeterministicFixtureExtractor(
                seeds_dir=self.seeds_dir
            )
        else:
            self.store = create_archive_store()
            self.candle_provider = create_market_provider(seeds_dir=self.seeds_dir)
            self.extractor = build_intent_extractor(env="cloud", seeds_dir=self.seeds_dir)

        self.embargo_guard = EmbargoGuard(
            env=self.env,
            local_ref_clock_ist=local_ref_clock_ist,
            cloud_wall_clock_fn=cloud_wall_clock_fn,
        )
        self.qr_coordinator = QrAuthCoordinator(
            archive_store=self.store,
            env=("local" if use_local_io else self.env),
        )
        self.bot_parser = BotOriginParser()
        self.sebi_registry = c.load_sebi_registry(self.seeds_dir)
        self.market_bars = c.load_market_bars(self.seeds_dir) if use_local_io else {}

        self.bundles_by_channel: dict[str, ChannelPipelineBundle] = {}
        self._ledger_cache: dict[tuple[str, str], tuple[c.TradeLedgerRecord, ...]] = {}
        self._disputes_by_trade: dict[tuple[str, str], list[str]] = {}
        self.integrity_error: str | None = None
        self.seeded_channels_count: int = 0

    def bootstrap_seeds_and_verify(self) -> None:
        """Ingest 4 seed channels through real pipeline, verify SHA-256 + Merkle, and warm caches."""
        try:
            seed_bundles = c.load_seed_channel_bundles(self.seeds_dir)
            tips: list[ChannelDailyTip] = []
            has_new_inserts = False

            for cid in c.SEED_CHANNEL_IDS:
                sb = seed_bundles[cid]
                self.store.upsert_channel_metadata(
                    sb.channel_id,
                    title=sb.title,
                    handle=sb.handle,
                    noforwards_default=sb.noforwards_default,
                )
                for raw_evt in sb.events:
                    _, inserted = self.store.append_raw_event(raw_evt)
                    if inserted:
                        has_new_inserts = True

                head = self.store.verify_channel_integrity(sb.channel_id)
                tips.append(
                    ChannelDailyTip(
                        channel_id=head.channel_id,
                        date_ist=ANCHOR_DATE_IST,
                        latest_seq_no=head.latest_seq_no,
                        latest_event_hash=head.latest_event_hash,
                    )
                )

            anchor = DailyMerkleAnchor(ANCHOR_DATE_IST, tips)
            if has_new_inserts:
                self.store.save_daily_merkle_anchor(ANCHOR_DATE_IST, anchor)
            for cid in c.SEED_CHANNEL_IDS:
                self.store.verify_against_merkle_anchor(cid, ANCHOR_DATE_IST)

            default_clk = self.embargo_guard.resolve_eval_clock_ist()
            for cid in c.SEED_CHANNEL_IDS:
                sb = seed_bundles[cid]
                for existing_tr in self.store.get_trades(cid):
                    if existing_tr.is_disputed_parse and existing_tr.dispute_notes:
                        self._disputes_by_trade[(cid, existing_tr.trade_id)] = list(
                            existing_tr.dispute_notes
                        )

                archived = self.store.get_channel_events(cid, verify=True)
                raw_evts = [archived_to_raw_event(ev) for ev in archived]
                pipe_bundle = build_channel_pipeline_bundle(
                    channel_id=sb.channel_id,
                    title=sb.title,
                    handle=sb.handle,
                    noforwards_default=sb.noforwards_default,
                    is_demo_seed=True,
                    raw_events=raw_evts,
                    extractor=self.extractor,
                    market_bars=self.market_bars,
                    candle_provider=self.candle_provider,
                    sebi_registry=self.sebi_registry,
                )
                self.bundles_by_channel[cid] = pipe_bundle

                ledger_default = self.get_simulated_ledger(cid, default_clk)
                self.store.save_trades(cid, ledger_default)
                slc_90 = WindowSlicer.slice_window(
                    ledger_default, window="90d", eval_clock_ist=default_clk
                )
                self.store.save_rollup(
                    cid,
                    "90d",
                    {
                        "channel_id": cid,
                        "eval_clock_ist": default_clk,
                        "sim_100k": slc_90.rupee_simulator_100k.model_dump(),
                        "series": [pt.model_dump() for pt in slc_90.series],
                    },
                )
                self.get_simulated_ledger(cid, DEMO_POST_MARKET_CLOCK_IST)

            self.seeded_channels_count = len(self.bundles_by_channel)
            self.integrity_error = None
        except (TamperVerificationError, Exception) as exc:
            self.integrity_error = str(exc)

    def get_simulated_ledger(
        self, channel_id: str, eval_clock_ist: str
    ) -> list[c.TradeLedgerRecord]:
        norm_cid = c.normalize_channel_id(channel_id)
        bundle = self.bundles_by_channel.get(norm_cid)
        if bundle is None:
            raise KeyError(f"Unknown channel_id: {norm_cid}")

        cache_key = (norm_cid, eval_clock_ist)
        base_records = self._ledger_cache.get(cache_key)
        if base_records is None:
            computed: list[c.TradeLedgerRecord] = []
            for spec in bundle.specs:
                bars = (
                    self.candle_provider.get_candles(spec.exec_input.instrument_key)
                    if spec.forced_status is None
                    else []
                )
                rec = QuantExecutionEngine.simulate_trade(
                    spec.exec_input,
                    bars,
                    eval_clock_ist=eval_clock_ist,
                    forced_status=spec.forced_status,
                    extra_danger_badges=spec.extra_badges,
                    is_edited_after_post=spec.is_edited_after_post,
                    is_deleted_by_admin=spec.is_deleted_by_admin,
                )
                computed.append(rec)
            computed.sort(key=lambda r: parse_ist_datetime(r.signal_ts_ist))
            base_records = tuple(computed)
            if len(self._ledger_cache) > 64:
                self._ledger_cache.clear()
            self._ledger_cache[cache_key] = base_records

        out: list[c.TradeLedgerRecord] = []
        for rec in base_records:
            notes = self._disputes_by_trade.get((norm_cid, rec.trade_id))
            if notes:
                merged = list(rec.dispute_notes) + [
                    n for n in notes if n not in rec.dispute_notes
                ]
                out.append(
                    rec.model_copy(
                        update={"is_disputed_parse": True, "dispute_notes": merged}
                    )
                )
            else:
                out.append(rec)
        return out

    def record_dispute(
        self, *, channel_id: str, trade_id: str, note: str, created_at_ist: str
    ) -> c.DisputeNoteResponse:
        norm_cid = c.normalize_channel_id(channel_id)
        resp = self.store.append_dispute_note(
            channel_id=norm_cid,
            trade_id=trade_id,
            note=note,
            created_at_ist=created_at_ist,
        )
        clean_note = (c.normalize_text_nfc(note) or "").strip()
        bucket = self._disputes_by_trade.setdefault((norm_cid, resp.trade_id), [])
        if clean_note not in bucket:
            bucket.append(clean_note)
        return resp

    def build_simulated_3line_trades_for_snapshot(
        self, channel_id: str, eval_clock_ist: str
    ) -> list[SimulatedThreeLineTrade]:
        records = self.get_simulated_ledger(channel_id, eval_clock_ist)
        result: list[SimulatedThreeLineTrade] = []
        for r in records:
            sig_ms = int(parse_ist_datetime(r.signal_ts_ist).timestamp() * 1000)
            timeline: dict[int, tuple[float, float, float]] = {sig_ms: (0.0, 0.0, 0.0)}
            out60 = r.realistic_by_lag_sec[60]
            end_ms = (
                int(parse_ist_datetime(r.closed_ts_ist).timestamp() * 1000)
                if r.closed_ts_ist
                else sig_ms + 86_400_000
            )
            timeline[end_ms] = (
                r.claimed_pnl_inr,
                out60.net_pnl_inr,
                r.forgot_1515_net_pnl_inr,
            )
            result.append(
                SimulatedThreeLineTrade(
                    trade_id=r.trade_id,
                    signal_ts_ms=sig_ms,
                    mtm_3line_timeline=timeline,
                )
            )
        return result

    def shutdown(self) -> None:
        if isinstance(self.store, SqliteAppendOnlyStore):
            self.store.close()
        if self._temp_dir is not None:
            self._temp_dir.cleanup()
            self._temp_dir = None


__all__ = [
    "ANCHOR_DATE_IST",
    "BffRuntimeState",
    "ChannelPipelineBundle",
    "DEMO_POST_MARKET_CLOCK_IST",
    "SeededSpecItem",
]
