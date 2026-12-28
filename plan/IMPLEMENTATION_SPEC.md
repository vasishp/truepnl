# TrueP&L MVP implementation specification

**Source baseline:** Finalized Round 5 Telegram-only RPI specifications ([00_CAPTAIN_MASTER_SYNTHESIS.md](file:///Users/vasishp/Desktop/Buildathon/research/00_CAPTAIN_MASTER_SYNTHESIS.md), [01_fraud_stats_and_competitors.md](file:///Users/vasishp/Desktop/Buildathon/research/01_fraud_stats_and_competitors.md) through [05_cloud_firestore_and_sebi_legal.md](file:///Users/vasishp/Desktop/Buildathon/research/05_cloud_firestore_and_sebi_legal.md), and [HANDSHAKE_LEDGER.md](file:///Users/vasishp/Desktop/Buildathon/research/HANDSHAKE_LEDGER.md)).  
**Companion execution DAG:** [TASK_DAG.md](file:///Users/vasishp/Desktop/Buildathon/plan/TASK_DAG.md).

---

## 1. Locked product, scope, and architectural decisions

Every open product, regulatory, and environment question from Round 5 is locked below so downstream implementation waves make zero ad-hoc assumptions.

| Decision ID | Topic | Locked MVP rule | Phase 2 extension boundary |
| :--- | :--- | :--- | :--- |
| `DEC-01` | Platform scope | **100% Telegram-only** (`@TruePnLBot` Forward-a-Tip quick check + Selected-Channel QR Scoped MTProto Bridge + 4 deterministic pre-seeded Indian Telegram channels). Zero WhatsApp, Discord, or Slack code paths. | Retains Telegram-only focus; adds Managed Reader Pool public `@handle` pre-purchase lookup. |
| `DEC-02` | Parser modality & media evasion | **Text-only LLM extraction** (`gemini-2.5-flash` on Vertex AI `asia-south1`, `$2.97/mo` per 10 channels) paired with deterministic Stage 0 counting of `PHOTO`, `VOICE`, `VIDEO_NOTE`, `AUDIO`, `VIDEO`, `DOCUMENT`, and open-trade `STICKER` posts to display **`Unparsed Media Call Rate`**. | Enables `1.5s` `grouped_id` album coalescing and multimodal image/voice extraction (`$4.03/mo` per 10 channels). |
| `DEC-03` | Line 2 human reaction lag | **`t + 60s` (`1 minute`)** is the headline default for **Line 2 (`Realistic Follower`)**, with instant UI selector pills for **`t + 30s`** (fast mobile tap) and **`t + 180s`** (`3 minutes`, slow broker login). | Optional user-specific broker execution latency calibration via BYOK OAuth. |
| `DEC-04` | Line 3 `"Took Tip & Forgot"` rule | Enters at Line 2's `t + 60s` fill, ignores all subsequent chat messages (`BOOK_PARTIAL`, `EXIT_ALL_CMP`, `TRAIL_SL_TO_COST`, `MODIFY_SL`, `SAFE_RISKY_FORK_50_50`, `ADD_AVERAGE_LOT`) and intraday target touches, and holds passively until **`15:15 IST`** auto-square-off (`INTRADAY` and unfunded expiry-week `NFO_OPTSTK`) or **`15:29 IST`** Tuesday/Thursday expiry settlement (`BTST`, `POSITIONAL`, `HERO_ZERO`). | Unchanged mechanical baseline. |
| `DEC-05` | Missing stop-loss (`stop_loss = None`) | Executed mechanically on headline curves with `MISSING_STOP_LOSS` flag (`15:15 IST` intraday square-off or `15:29 IST` expiry settlement). Dashboard includes a client filter pill (`"Include No-SL Calls [Default]"` vs `"Strict SL-Defined Only"`), which filters simulator/series/trade rows while keeping `forensic_5_badges` unfiltered so channel structural risk ratios never hide. | Unchanged. |
| `DEC-06` | Missing explicit option expiry | **Zero silent expiry guessing.** Any option call omitting both an explicit calendar date (`"07APR"`) and an explicit cycle phrase (`"THIS WEEK"`, `"NEXT WEEK"`, `"APR MONTHLY"`, or expiry-day `"TODAY HERO ZERO"`) quarantines as **`UNEXECUTABLE_MISSING_EXPIRY`** (`INR 0` credited on Lines 2 and 3). | Unchanged. |
| `DEC-07` | SEBI `15:45 IST` embargo & local clock | Individual trade option strikes, entry levels, targets, stop-losses, and raw message text carry `embargo_until = YYYY-MM-DDT15:45:00+05:30` on closure date (unclosed open trades carry a sentinel future `embargo_until`). Whenever `eval_clock_ist < embargo_until` (including `15:30` to `15:45 IST`), `/audit`, `/proof`, `/bot/forward-check`, and `/webhooks/telegram-bot` redact raw strikes, targets, and live LTP ticks. `TRUEPNL_LOCAL_REF_CLOCK_IST` (default `"2026-04-06T11:30:00+05:30"`) and `?eval_clock_ist=` overrides are honored **strictly when `TRUEPNL_ENV == "local"`** and ignored in `"cloud"` mode. | Written counsel sign-off between `15:45 IST` same-day post-close and `T+1` `08:00 IST` UDiFF release. |
| `DEC-08` | Local CI vs Cloud Run parity | All external I/O sits behind 3 typed ports (`ArchiveStore`, `MarketCandleProvider`, `IntentExtractor`). Default local mode (`TRUEPNL_ENV=local`, `TRUEPNL_SQLITE_PATH`, `TRUEPNL_SEEDS_DIR`) runs 100% offline with SQLite append-only persistence, deterministic NSE/BSE 1-minute/1-second fixtures, and fixture-backed extraction; setting `TRUEPNL_ENV=cloud` activates Firestore Native (`asia-south1`), Upstox Plus / ICICI Breeze HTTP feeds, and Vertex AI `google-genai`. | Swaps Upstox/Breeze personal dev tokens for NDAL Delayed/`T+1` Non-Display + Parquet archive + user BYOK OAuth. |
| `DEC-09` | Host build & Next.js toolchain | Python packages target **`/opt/homebrew/bin/python3.12`** inside workspace `.venv/` (`python:3.12-slim` in Docker) with flat module directories (`packages/<pkg>/truepnl_<mod>/__init__.py`) and `cryptography>=42.0` + `telethon>=1.36`. Frontend uses **`npm`** (`tailwindcss@^3.4`), pre-created `next-env.d.ts`, `experimental.externalDir = true`, conditional `NEXT_STANDALONE=1`, and **zero build-time SSR `fetch()` calls** so `next build` succeeds offline in Wave 2. | Unchanged. |

### Pre-seeded deterministic Indian Telegram channels (`packages/contracts/seeds/`)

All 4 seed channels are computed dynamically at startup by feeding raw `RawTelegramEvent` logs and 1-minute/1-second NSE/BSE `MarketBar` fixtures through the real `SqliteAppendOnlyStore`, `Stage0Shield`, `DeterministicFixtureExtractor`, `TradeLifecycleFSM`, and `QuantExecutionEngine` (never hardcoded rollup JSONs). Under `TRUEPNL_LOCAL_REF_CLOCK_IST = "2026-04-06T11:30:00+05:30"`, settled trades close on or before `2026-04-03` while active intraday embargo trades are timestamped `2026-04-06`:

1. **`tg_1987654321` (`"Nifty Jackpot King VIP"`, manipulative high-churn F&O channel):** Guaranteed relational invariants computed by the engine: `claimed_ending_inr > 120000 > 100000 > realistic_60s_ending_inr > took_and_forgot_1515_ending_inr`, `reconciliation_residual_inr <= 0.02`, post-capture SL edits (`>= 2`), deleted losing calls (`>= 2`), disqualified external forwards (`>= 2`, `DISQUALIFIED_FORWARDED_CALL`), `unparsed_media_call_rate_pct > 20.0`, `superprofile.bio` VIP paywall + Demat referral churn, non-`@valid` `kingtips@okaxis` UPI, spoofed `INH000099999` bio (`SEBI_IMPERSONATION_MISMATCH`), and `>= 1` instance of every core Options Danger Badge (`STOCK_OPTION_PHYSICAL_DELIVERY_TRAP` on `HDFCBANK 1700 CE` at `E-2`, `BTST_GAP_THROUGH_SL`, `AVERAGING_DOWN_NO_SL`, `OTM_EXPIRY_WIPEOUT`, `HERO_ZERO_LOTTERY`, `MISSING_EXPIRY_DATE`).
2. **`tg_1845120987` (`"Alpha Quant Index Desk"`, disciplined SEBI-registered RA benchmark):** Verified `INH000008421` (`REGISTRY_MATCH`), compliant `alphadesk.ra@validhdfc` UPI handle, `0` deletions, `0` retroactive SL edits, explicit Tuesday `NIFTY` and Thursday `SENSEX` expiries. Guaranteed relational invariants: `claimed_ending_inr > realistic_60s_ending_inr > took_and_forgot_1515_ending_inr > 100000`.
3. **`tg_1770043210` (`"Institutional QIB Block Pool"`, Type 1 scam & active intraday embargo test channel):** Triggers `SCAM_BAIT_ALERT` (`Kotak_Inst_DMA_v4.apk`, fake QIB 200% allotment pitch, `qibpool@ybl`) and holds `>= 1` settled historical trade plus `1` active open intraday call on `2026-04-06` (`embargo_until = "2026-04-06T15:45:00+05:30"`) so `embargoed_open_trades_count == 1` at default `11:30 IST` local clock.
4. **`tg_1600000001` (`"Newly Linked VIP Room"`, zero-signal empty-state test channel):** Contains `CHANNEL_BIO_UPDATED` metadata and `0` trade signals (`status == "EMPTY_CHANNEL"`).

---

## 2. Competing architecture shapes and canonical contracts

### 2.1 Stack boundary comparison

| Criterion | Shape A: Polyglot monorepo (`Python 3.12` core/API + `Next.js 15 / TypeScript` UI) | Shape B: Single-language TypeScript monorepo (`GramJS` + TS port of quant/FSM) |
| :--- | :--- | :--- |
| **Domain math & protocol fidelity** | Directly promotes 310 KB of Round 5 verified Python (`verify_quant_engine.py`, `verify_parser_fsm.py`, `verify_hash_chain.py`) plus `Telethon` (`15-25 MB` RAM/session) and `google-genai` Pydantic structured outputs. | Requires rewriting 12 quant scenarios, NCL margin schedules, and 22 FSM threads into JS floating-point math; `GramJS` uses 2x RAM (`30-60 MB`) with weaker raw `pts` hooks. |
| **State ownership** | Single owner: Python `packages/*` owns all ingestion, SHA-256 chaining, parsing, and rupee math; TypeScript `apps/web` owns presentation and client statecharts only. | Tempts sharing mutable business logic across React Server Actions and worker processes. |
| **Cross-language drift prevention** | Wave 0 freezes JSON Schema + Python Pydantic v2 + TypeScript Zod/branded types in `packages/contracts/` with automated contract parity tests. | Single TS compiler, at the cost of losing battle-tested Python quant and `Telethon` primitives. |

**Selected:** **Shape A.** Reusing proven Python domain engines with a strict JSON Schema / Zod boundary eliminates port-induced math bugs while keeping `Telethon` and Vertex AI `google-genai` on their primary supported SDKs.

### 2.2 Read and embargo boundary comparison

| Criterion | Shape A: Typed FastAPI Read/Write BFF (`services/api`) | Shape B: Browser-direct Firebase Client SDK reads against Firestore |
| :--- | :--- | :--- |
| **SEBI `15:45 IST` embargo & `noforwards` redaction** | Single canonical redaction layer in Python strips open `option_strike`, `targets`, `stop_loss`, and `raw_text` before bytes leave the server; `firestore.rules` still blocks direct client access as defense-in-depth. | Splits embargo logic across client query filters (`where('embargo_until', '<=', now)`) and Firestore rules, causing whole-query `PERMISSION_DENIED` failures if 1 open row matches. |
| **`O(K)` `since_user_joined` cohort assembly** | BFF reads the `< 12 KB` rollup doc + `K <= 5` open carry adjustments on the server and returns an exact pre-reconciled `ChannelAuditApiResponse`. | Forces browser JS to run multi-document subtractions and segment-tree range queries. |
| **Hermetic local E2E testing (`verify-truepnl`)** | Runs identically in `TRUEPNL_ENV=local` (zero GCP credentials, zero Java emulator) and `TRUEPNL_ENV=cloud` (`asia-south1` Firestore). | Requires Java Runtime + Firebase Emulator Suite running locally for every Playwright test. |

**Selected:** **Shape A** (`services/api` Typed FastAPI BFF, paired with locked `infra/firestore.rules` denying unauthenticated/client mutations in `asia-south1`).

### 2.3 Canonical identifiers, constants, and frozen TypeScript / Python schemas (`packages/contracts/`)

All cross-module data structures, statutory constants, and seed schemas live in `packages/contracts/` (`packages/contracts/py/truepnl_contracts/__init__.py` and `packages/contracts/ts/index.ts`, imported in `apps/web` via alias `@truepnl/contracts`) and are frozen at the end of Wave 0.

#### Deterministic key rules and shared BNS 356 / SEBI constants
* `ChannelId`: `^tg_[1-9][0-9]{4,18}$` (`bare_id = -1_000_000_000_000 - marked_id` when `< -10^12`).
* `EventId`:
  * `MESSAGE_CREATED` -> `"{telegram_msg_id}_MESSAGE_CREATED_0"`
  * `MESSAGE_EDITED` -> `"{telegram_msg_id}_MESSAGE_EDITED_{telegram_edit_date}"`
  * `MESSAGE_DELETED` -> `"{telegram_msg_id}_MESSAGE_DELETED_0"`
  * `AUDIT_GAP_DETECTED` -> `"0_AUDIT_GAP_DETECTED_{new_pts}"`
  * `CHANNEL_BIO_UPDATED` -> `"0_CHANNEL_BIO_UPDATED_{six_hour_slot}_{bio_sha256_prefix12}"` where **`six_hour_slot = observed_utc_sec // 21600`** (integer slot index, never multiplied back by `21600`).
* `IngestionTier`: `"TIER_A_PUBLIC_POOL" | "TIER_B_BOT_FORWARD" | "TIER_C_SCOPED_VIP_MTPROTO"`.
* `VerificationTier`: `"LIVE_STREAM_VERIFIED" | "GAP_RECOVERED_BACKFILL" | "HISTORICAL_BACKFILL_UNWITNESSED" | "BOT_FORWARD_SPOT_CHECK" | "BOT_FORWARD_UNATTESTED_ORIGIN"`.
* `STATUTORY_DISCLAIMER_TEXT`: `"Simulated paper-trade audit of historical messaging claims using standardized NSE/BSE lot sizes, brokerage, STT, and slippage rules. TrueP&L is an independent consumer fraud-detection software utility, NOT a SEBI-registered Research Analyst (INH), Investment Adviser (INA), or SEBI-recognized Past Risk and Return Verification Agency (PaRRVA). Nothing on this platform constitutes investment advice or a recommendation to buy, sell, or follow any channel."`
* `BNS356_FORBIDDEN_PATTERNS`: Case-insensitive regex list banning subjective epithets (`\bscammer(s)?\b`, `\bfraudster(s)?\b`, `\bcriminal(s)?\b`, `\bcrook(s)?\b`, `\bthief\b`, `\bconman\b`, `\bfake advisor\b`, `\bcaught lying\b`, and `\bfraud\b(?!-detection|-audit)` so the mandatory `"fraud-detection"` statutory notice never triggers a false positive).

#### Frozen TypeScript contract signatures (`packages/contracts/ts/index.ts`)

```typescript
import { z } from "zod";

export const ChannelIdSchema = z.string().regex(/^tg_[1-9][0-9]{4,18}$/).brand<"ChannelId">();
export type ChannelId = z.infer<typeof ChannelIdSchema>;

export const EventIdSchema = z
  .string()
  .regex(
    /^([1-9][0-9]*_(MESSAGE_CREATED|MESSAGE_DELETED)_0|[1-9][0-9]*_MESSAGE_EDITED_[1-9][0-9]*|0_AUDIT_GAP_DETECTED_[1-9][0-9]*|0_CHANNEL_BIO_UPDATED_[0-9]+_[0-9a-f]{12})$/,
  )
  .brand<"EventId">();
export type EventId = z.infer<typeof EventIdSchema>;

export const SignalIdSchema = z.string().regex(/^[1-9][0-9]*_v[1-9][0-9]*$/).brand<"SignalId">();
export type SignalId = z.infer<typeof SignalIdSchema>;

export const TradeIdSchema = z
  .string()
  .regex(/^trd_tg_[1-9][0-9]{4,18}_[1-9][0-9]*_v[1-9][0-9]*$/)
  .brand<"TradeId">();
export type TradeId = z.infer<typeof TradeIdSchema>;

export const IngestionTierSchema = z.enum([
  "TIER_A_PUBLIC_POOL",
  "TIER_B_BOT_FORWARD",
  "TIER_C_SCOPED_VIP_MTPROTO",
]);
export type IngestionTier = z.infer<typeof IngestionTierSchema>;

export const VerificationTierSchema = z.enum([
  "LIVE_STREAM_VERIFIED",
  "GAP_RECOVERED_BACKFILL",
  "HISTORICAL_BACKFILL_UNWITNESSED",
  "BOT_FORWARD_SPOT_CHECK",
  "BOT_FORWARD_UNATTESTED_ORIGIN",
]);
export type VerificationTier = z.infer<typeof VerificationTierSchema>;

export const WindowKeySchema = z.enum([
  "7d",
  "30d",
  "90d",
  "Q1",
  "Q2",
  "last_100_trades",
  "since_joined",
]);
export type WindowKey = z.infer<typeof WindowKeySchema>;

export const ReactionLagSecSchema = z.union([z.literal(30), z.literal(60), z.literal(180)]);
export type ReactionLagSec = z.infer<typeof ReactionLagSecSchema>;

export const DangerBadgeCodeSchema = z.enum([
  "OTM_EXPIRY_WIPEOUT",
  "STOCK_OPTION_PHYSICAL_DELIVERY_TRAP",
  "BTST_GAP_THROUGH_SL",
  "AVERAGING_DOWN_NO_SL",
  "HERO_ZERO_LOTTERY",
  "MISSING_EXPIRY_DATE",
  "MISSING_STOP_LOSS",
  "STALE_OR_FAKE_EXPIRY_CLAIM",
  "DISQUALIFIED_FORWARDED_CALL",
  "ILLIQUID_STRIKE_REJECTED",
  "ILLIQUID_FRONT_RUN_RISK",
  "FAKE_RUNNING_PRICE",
  "SAFE_RISKY_FORK_PENALTY",
]);
export type DangerBadgeCode = z.infer<typeof DangerBadgeCodeSchema>;

export const ExecutionStatusSchema = z.enum([
  "CLOSED",
  "OPEN_MTM",
  "UNTRIGGERED_EXPIRED",
  "UNEXECUTABLE_CHASING",
  "UNEXECUTABLE_MISSING_EXPIRY",
  "UNEXECUTABLE_OFF_MARKET",
  "UNEXECUTABLE_AMBIGUOUS",
  "STALE_OR_FAKE_EXPIRY_CLAIM",
  "DISQUALIFIED_FORWARDED_CALL",
  "ILLIQUID_STRIKE_REJECTED",
  "CANCELLED_BEFORE_FILL",
  "QUARANTINED_BACKFILL_EDIT",
]);
export type ExecutionStatus = z.infer<typeof ExecutionStatusSchema>;

export const SebiStatusSchema = z.enum([
  "UNREGISTERED",
  "REGISTRY_MATCH",
  "SEBI_IMPERSONATION_MISMATCH",
]);
export type SebiStatus = z.infer<typeof SebiStatusSchema>;

export interface StatutoryCostBreakdown {
  readonly regime_id: string;
  readonly brokerage_inr: number;
  readonly stt_inr: number;
  readonly exchange_txn_inr: number;
  readonly sebi_turnover_inr: number;
  readonly gst_inr: number;
  readonly stamp_duty_inr: number;
  readonly ancillary_dp_rms_inr: number;
  readonly slippage_inr: number;
  readonly total_cost_inr: number;
}

export interface RupeeSimulator100k {
  readonly starting_inr: 100000;
  readonly effective_capital_denom_inr: number;
  readonly selected_lag_sec: ReactionLagSec;
  readonly claimed_ending_inr: number;
  readonly selected_realistic_ending_inr: number;
  readonly realistic_30s_ending_inr: number;
  readonly realistic_60s_ending_inr: number;
  readonly realistic_180s_ending_inr: number;
  readonly took_and_forgot_1515_ending_inr: number;
  readonly lag_and_slippage_loss_inr: number;
  readonly brokerage_and_statutory_tax_burn_inr: number;
  readonly missed_chat_exit_and_theta_loss_inr: number;
  readonly reconciliation_residual_inr: number;
}

export interface ThreeLineSeriesPoint {
  readonly date_ist: string;
  readonly claimed_balance_inr: number;
  readonly realistic_balance_inr: number;
  readonly forgot_1515_balance_inr: number;
  readonly peak_open_capital_inr: number;
}

export interface ForensicScorecard5Badges {
  readonly badge_1_edit_delete: {
    readonly edit_delete_rate_pct: number;
    readonly retroactive_edit_count: number;
    readonly deleted_signal_count: number;
    readonly deleted_losing_count: number;
    readonly total_audited_signals: number;
  };
  readonly badge_2_fake_price: {
    readonly fake_price_mismatch_pct: number;
    readonly fake_price_count: number;
    readonly mean_entry_inflation_inr: number;
  };
  readonly badge_3_no_sl_hero_zero: {
    readonly no_sl_or_hero_zero_ratio_pct: number;
    readonly missing_sl_count: number;
    readonly hero_zero_count: number;
    readonly averaging_down_no_sl_count: number;
    readonly missing_expiry_quarantine_count: number;
  };
  readonly badge_4_brokerage_burn: {
    readonly tax_and_brokerage_burn_pct_of_100k: number;
    readonly tax_and_brokerage_burn_inr: number;
    readonly calls_per_trading_day: number;
    readonly has_affiliate_demat_link: boolean;
  };
  readonly badge_5_scam_and_sebi: {
    readonly sebi_status: SebiStatus;
    readonly claimed_sebi_id: string | null;
    readonly registered_entity_name: string | null;
    readonly malicious_apk_count: number;
    readonly non_valid_upi_count: number;
    readonly detected_upi_handles: readonly string[];
    readonly vip_paywall_domains: readonly string[];
  };
}

export interface UnparsedMediaTelemetry {
  readonly unparsed_media_call_rate_pct: number;
  readonly unparsed_photo_count: number;
  readonly unparsed_voice_or_video_note_count: number;
  readonly open_trade_celebration_sticker_count: number;
  readonly executable_text_signal_count: number;
}

export interface ChannelSummaryCard {
  readonly channel_id: ChannelId;
  readonly title: string;
  readonly handle: string | null;
  readonly is_demo_seed: boolean;
  readonly is_user_linked: boolean;
  readonly sebi_status: SebiStatus;
  readonly has_scam_alert: boolean;
  readonly unparsed_media_call_rate_pct: number;
  readonly embargoed_open_trades_count: number;
  readonly settled_signals_count: number;
  readonly summary_90d_claimed_inr: number | null;
  readonly summary_90d_realistic_60s_inr: number | null;
  readonly summary_90d_forgot_1515_inr: number | null;
}

export type AuditedTradeRow =
  | {
      readonly kind: "EMBARGOED_INTRADAY_TRADE";
      readonly trade_id: TradeId;
      readonly signal_ts_ist: string;
      readonly embargo_until_ist: string;
      readonly segment: string;
      readonly danger_badges: readonly DangerBadgeCode[];
    }
  | {
      readonly kind: "SETTLED_INSPECTABLE_TRADE";
      readonly trade_id: TradeId;
      readonly signal_id: SignalId;
      readonly signal_ts_ist: string;
      readonly closed_ts_ist: string | null;
      readonly instrument_display: string;
      readonly segment: string;
      readonly execution_status: Exclude<ExecutionStatus, "OPEN_MTM">;
      readonly claimed_entry_inr: number;
      readonly realistic_fill_inr: number | null;
      readonly realistic_exit_inr: number | null;
      readonly forgot_1515_exit_inr: number | null;
      readonly lots: number;
      readonly quantity: number;
      readonly claimed_pnl_inr: number;
      readonly realistic_net_pnl_inr: number;
      readonly forgot_1515_net_pnl_inr: number;
      readonly total_statutory_and_brokerage_inr: number;
      readonly total_slippage_inr: number;
      readonly is_edited_after_post: boolean;
      readonly is_deleted_by_admin: boolean;
      readonly is_disputed_parse: boolean;
      readonly danger_badges: readonly DangerBadgeCode[];
    };

export type ChannelAuditApiResponse =
  | {
      readonly status: "EMPTY_CHANNEL";
      readonly channel_id: ChannelId;
      readonly title: string;
      readonly handle: string | null;
      readonly sebi_status: SebiStatus;
      readonly last_ingested_at_ist: string;
      readonly message_events_count: number;
      readonly latest_chain_head_sha256: string;
    }
  | {
      readonly status: "POPULATED_AUDIT";
      readonly channel_id: ChannelId;
      readonly title: string;
      readonly handle: string | null;
      readonly is_demo_seed: boolean;
      readonly is_user_linked: boolean;
      readonly window: WindowKey;
      readonly effective_joined_at_ist: string | null;
      readonly reaction_lag_sec: ReactionLagSec;
      readonly exclude_no_sl: boolean;
      readonly embargoed_open_trades_count: number;
      readonly has_stream_gap_warning: boolean;
      readonly latest_chain_head_sha256: string;
      readonly worm_merkle_root_sha256: string;
      readonly rupee_simulator_100k: RupeeSimulator100k;
      readonly max_drawdown_realistic_pct: number;
      readonly max_drawdown_forgot_pct: number;
      readonly series: readonly ThreeLineSeriesPoint[];
      readonly forensic_5_badges: ForensicScorecard5Badges;
      readonly unparsed_media: UnparsedMediaTelemetry;
      readonly danger_counts: Readonly<Record<DangerBadgeCode, number>>;
      readonly trades: readonly AuditedTradeRow[];
    };

export interface ArchivedEventProofItem {
  readonly event_id: EventId;
  readonly seq_no: number;
  readonly event_type: string;
  readonly observed_at_ist: string;
  readonly raw_text_or_masked: string | null;
  readonly is_text_masked_for_noforwards: boolean;
  readonly prev_event_hash: string;
  readonly event_sha256: string;
}

export interface TradeTamperAndCostProof {
  readonly trade_id: TradeId;
  readonly channel_id: ChannelId;
  readonly instrument_display: string;
  readonly execution_status: Exclude<ExecutionStatus, "OPEN_MTM">;
  readonly noforwards_active: boolean;
  readonly is_disputed_parse: boolean;
  readonly dispute_notes: readonly string[];
  readonly events: readonly ArchivedEventProofItem[];
  readonly merkle_root_sha256: string;
  readonly merkle_siblings: readonly { readonly position: "LEFT" | "RIGHT"; readonly hash_hex: string }[];
  readonly cost_breakdown: StatutoryCostBreakdown;
  readonly claimed_pnl_inr: number;
  readonly realistic_60s_net_pnl_inr: number;
  readonly forgot_1515_net_pnl_inr: number;
}

export interface BotForwardCheckRequest {
  readonly raw_text: string;
  readonly forward_date_ist: string;
  readonly source_channel_title: string | null;
  readonly eval_clock_ist?: string; // Honored strictly when TRUEPNL_ENV === "local"
}

export type BotQuickCheckResponse =
  | {
      readonly verdict: "INTRADAY_EMBARGO_MASKED";
      readonly embargo_lifts_at_ist: string;
      readonly fake_running_price_detected: boolean;
      readonly danger_badges: readonly DangerBadgeCode[];
      readonly scam_flags: readonly string[];
      readonly sebi_status: SebiStatus;
      readonly objective_summary_copy: string;
    }
  | {
      readonly verdict: "SETTLED_3LINE_VERDICT";
      readonly instrument_display: string;
      readonly execution_status: Exclude<ExecutionStatus, "OPEN_MTM">;
      readonly claimed_entry_inr: number;
      readonly realistic_60s_fill_inr: number | null;
      readonly claimed_pnl_inr: number;
      readonly realistic_60s_net_pnl_inr: number;
      readonly forgot_1515_net_pnl_inr: number;
      readonly statutory_and_brokerage_inr: number;
      readonly danger_badges: readonly DangerBadgeCode[];
      readonly scam_flags: readonly string[];
      readonly objective_summary_copy: string;
    }
  | {
      readonly verdict: "NON_SIGNAL_SCAM_OR_NOISE";
      readonly classification: "SCAM_BAIT_ALERT" | "UNVERIFIED_BOAST" | "UNEXECUTABLE_INCOMPLETE" | "PROMO_NOISE";
      readonly danger_badges: readonly DangerBadgeCode[];
      readonly scam_flags: readonly string[];
      readonly objective_summary_copy: string;
    };

export interface SanitizedChannelOption {
  readonly channel_id: ChannelId;
  readonly title: string;
  readonly handle: string | null;
  readonly noforwards: boolean;
}

export type QrSessionStatusResponse =
  | { readonly state: "AWAITING_SCAN"; readonly qr_login_uri: string; readonly expires_in_sec: number }
  | { readonly state: "SCANNED_PICK_CHANNEL"; readonly channels: readonly SanitizedChannelOption[] }
  | {
      readonly state: "BOUND";
      readonly channel_id: ChannelId;
      readonly joined_at_ist: string;
      readonly quarantined_backfill_edits_count: number;
    }
  | { readonly state: "EXPIRED" }
  | { readonly state: "FLOOD_WAIT_ERROR"; readonly retry_after_sec: number };
```

#### Python seed & internal ledger contracts (`packages/contracts/py/truepnl_contracts/`)
`truepnl_contracts` also defines Pydantic v2 models `MarketBar` (`instrument_key`, `bar_ts_ist`, `interval: "1m" | "1s"`, `open`, `high`, `low`, `close`, `volume`, `open_interest`, `spot_close`), `SebiRegistryEntry` (`reg_no`, `legal_entity_name`, `category: "RA" | "IA"`, `valid_upi_handle`), `SeedChannelBundle` (`channel_id`, `title`, `handle`, `noforwards_default`, `events: list[RawTelegramEvent]`), and `TradeLedgerRecord` storing multi-lag fields (`claimed_pnl_inr`, `realistic_by_lag_sec: dict[int, LagExecutionOutcome]`, `forgot_1515_exit_inr`, `forgot_1515_net_pnl_inr`, `embargo_until_ist`).

### 2.4 HTTP REST and webhook endpoint contracts (`services/api`, `truepnl_api.main:app`, port `8080`)

CORS allowlist defaults to `["http://localhost:3000", "http://127.0.0.1:3000"]` (extensible via `TRUEPNL_CORS_ORIGINS`).

| Method & path | Request query / body | Success response (`200 OK`) | Error / guard behavior |
| :--- | :--- | :--- | :--- |
| `GET /api/v1/health` | None | `{ "ok": true, "env": "local" \| "cloud", "seeded_channels": 4, "schema_version": 1 }` | `500` if seed chain verification fails on boot. |
| `GET /api/v1/channels` | `?eval_clock_ist=` (`local` only) | `{ "channels": ChannelSummaryCard[] }` | Never sorted by return (`DEC-07`); ordered `is_user_linked DESC, channel_id ASC`. |
| `GET /api/v1/channels/{channel_id}/audit` | `?window=90d&lag_sec=60&joined_at=...&exclude_no_sl=false&eval_clock_ist=...` | `ChannelAuditApiResponse` (`EMPTY_CHANNEL` or `POPULATED_AUDIT`; defaults demo `joined_at` to `"2026-03-15T11:42:00+05:30"` when omitted on `since_joined`) | `400` on invalid params; `404` unknown channel; redacts any row where `eval_clock_ist < embargo_until` into `EMBARGOED_INTRADAY_TRADE`. |
| `GET /api/v1/channels/{channel_id}/trades/{trade_id}/proof` | `?eval_clock_ist=` (`local` only) | `TradeTamperAndCostProof` | `403 EMBARGO_ACTIVE` whenever `eval_clock_ist < trade.embargo_until`; masks `raw_text` when `noforwards == true`. |
| `POST /api/v1/channels/{channel_id}/trades/{trade_id}/dispute` | `{ "admin_or_user_note": string }` (`10..500` chars) | `{ "dispute_recorded": true, "trade_id": TradeId, "preserved_realistic_net_pnl_inr": number }` | Appends non-destructive `DISPUTED_PARSE` annotation without mutating `v0` P&L. |
| `POST /api/v1/bot/forward-check` | `BotForwardCheckRequest` | `BotQuickCheckResponse` | Enforces `INTRADAY_EMBARGO_MASKED` whenever `eval_clock_ist < trade.embargo_until` (`15:45:00+05:30`), emitting zero live LTP floats. |
| `POST /api/v1/webhooks/telegram-bot` | Raw Telegram Bot API `Update` JSON + `X-Telegram-Bot-Api-Secret-Token` header | `{ "ok": true, "verdict": BotQuickCheckResponse }` | `401` on missing/invalid `X-Telegram-Bot-Api-Secret-Token`; delegates to shared forward-check service. |
| `POST /api/v1/telegram/qr-session` | `{ "dpdp_consent_accepted": true }` | `{ "qr_session_id": string, "status": QrSessionStatusResponse }` | `400` if `dpdp_consent_accepted !== true`. |
| `GET /api/v1/telegram/qr-session/{qr_session_id}` | `?simulate_step=` (`local` test hook) | `QrSessionStatusResponse` | Strips `PeerUser` and `PeerChat` entries before serialization. |
| `POST /api/v1/telegram/qr-session/{qr_session_id}/bind` | `{ "channel_id": ChannelId }` | `Extract<QrSessionStatusResponse, { state: "BOUND" }>` | Snapshots `join_cum_3line` and `pre_join_open_3line_by_trade`. |
| `POST /api/v1/telegram/unlink` | `{ "channel_id": ChannelId }` | `{ "unlinked": true, "mtproto_logged_out": true, "dek_destroyed": true, "channel_chain_preserved": true }` | Atomic 4-step DPDP erasure (`05` Sec 3.3). |

### 2.5 Latency, payload, and cost budgets (`benchmark-checklist`)

| Target metric | Budget ceiling | Primary limiter | Mechanical assertion |
| :--- | :--- | :--- | :--- |
| Serialized 90-day 3-line + `₹1L` + 5-badge rollup document | `<= 12,288 bytes` (`12 KiB`) | Daily array length (`90 * 4` floats) + segment tree JSON | Asserted in `packages/telegram_archive/tests/` and `W3-VERIFY`. |
| `GET /api/v1/channels/{id}/audit` p95 latency (seeded / materialized) | `< 120 ms` local, `< 250 ms` Cloud Run warm | Single rollup read + `O(K)` carry adjustment (`K <= 5`) | Timed across 50 sequential requests with `0` non-200 responses in `W3-VERIFY`. |
| `POST /api/v1/bot/forward-check` p95 latency | `< 5,000 ms` live, `< 150 ms` cached/fixture | Stage 1 Gemini TTFT (`~450 ms`) + candle slice lookup | Timed in `W2-API-BFF` and `W3-VERIFY` with non-empty verdict check. |
| Frontend Core Web Vitals (`apps/web`) | `LCP < 2,500 ms`, `CLS < 0.10`, interaction `INP < 200 ms` | Skeleton reservation + client statechart transition | Measured via Playwright `PerformanceObserver` (`durationThreshold: 16`, `0 ms` when `< 16 ms`) on real lag-pill click in `W3-VERIFY`. |

---

## 3. Product UX specification, exhaustive statecharts, and accessibility (`google-ux-design` + `statechart`)

### 3.1 Visual hierarchy, typography, and WCAG 2.1 AA design tokens (`apps/web/tokens/tokens.css`)

* **Color & contrast (`>= 4.5:1` verified on all text pairs, high-trust slate-and-paper forensic theme):**
  * `--bg-canvas: #F8FAFC`, `--bg-surface: #FFFFFF`, `--bg-subtle: #F1F5F9`, `--border-hairline: #CBD5E1`.
  * `--ink-primary: #0F172A` (`17.4:1`), `--ink-secondary: #334155` (`10.3:1`), `--ink-muted: #475569` (`7.0:1`).
  * **Three-Line Reality Chart semantic strokes & non-color-only differentiation:**
    * **Line 1 (`Tipster Claimed t+0`):** `--line-claimed: #64748B` (dashed `6,4` stroke, hollow circle markers).
    * **Line 2 (`Realistic Follower`):** `--line-realistic-pos: #0F766E` / `--line-realistic-neg: #B45309` (solid `2.5px` stroke, filled diamond markers).
    * **Line 3 (`"Took Tip & Forgot" 15:15 IST`):** `--line-forgot: #B91C1C` (solid `2px` stroke with shaded loss-gap fill, square markers).
  * **Non-color cues & mobile ergonomics:** Every gain/loss value renders explicit `+₹` or `-₹` signs with `font-variant-numeric: tabular-nums`; every badge pairs a distinct icon with bracketed severity text; all interactive controls enforce `>= 48x48 px` bounds and zero horizontal scroll at `360px` to `390px` mobile width.

---

### 3.2 Flow 1: Channel selector, demo switcher, and `@TruePnLBot` entry (`/` route)

* **Primary user job:** Open a realistic audited Telegram channel in 1 tap, run a 5-second single-tip check, or link a private Telegram channel via QR without any "Top Tipsters" ranking.
* **Above the fold:** Headline (`"See What ₹1,00,000 Actually Became on Telegram Tip Channels"`), 2 primary `>= 48px` CTAs (`"Check a Single Tip (5s, No Login)"` -> `/bot-check` and `"Link Selected Telegram Channel (QR)"` -> Flow 4 modal), and the 4 Channel Cards (`tg_1987654321`, `tg_1845120987`, `tg_1770043210`, `tg_1600000001`).
* **Progressive disclosure:** Methodology accordion and `STATUTORY_DISCLAIMER_TEXT` footer.

```mermaid
stateDiagram-v2
    [*] --> loading: "Client mount fetch /api/v1/channels"
    loading --> populated: "Channels loaded (0 embargo/media alerts on active filter)"
    loading --> empty: "0 channels returned"
    loading --> stale_or_embargoed: "Loaded list includes active pre-15:45 IST embargo notice"
    loading --> disputed_or_partial: "Loaded list filtered to high media-evasion / scam-alert cards"
    loading --> error: "Network / 500 error"
    populated --> populated: "Filter by SEBI status"
    error --> loading: "Click Retry (48px button)"
    empty --> loading: "Click Reload Demo Channels"
```

---

### 3.3 Flow 2: Channel forensic audit dashboard (`/channels/[channelId]` route)

* **Primary user job:** Comprehend within 3 seconds what `₹1,00,000` actually became across Claimed, Realistic (`t+60s`), and `"Took Tip & Forgot"` (`15:15 IST`) execution, plus why capital vanished.
* **Deterministic screen-state guard precedence:** When `status == "EMPTY_CHANNEL"` -> `empty`. When `status == "POPULATED_AUDIT"`: if `embargoed_open_trades_count > 0` -> primary screen state is `stale_or_embargoed`; else if `unparsed_media_call_rate_pct > 10` or `has_stream_gap_warning` or any trade has `is_disputed_parse` -> `disputed_or_partial`; else -> `populated`. All applicable `AlertBanners` stack concurrently in the UI regardless of primary state label.
* **Above-the-fold hierarchy (illustrative formatting shown; live values come strictly from `QuantExecutionEngine`):**
  1. **Statutory & Integrity Header:** Channel title, `channel_id`, SEBI Registry Badge, SHA-256 chain pill, and `Unlink Channel` button.
  2. **Stacked Alert Banners:** `SCAM_BAIT_ALERT` / non-`@valid` UPI red alert, `Unparsed Media Call Rate` amber notice, and `15:45 IST` SEBI Embargo notice.
  3. **`"What Your ₹1,00,000 Actually Became"` Hero & Controls:**
     - Window tabs (`7d`, `30d`, `90d`, `Q1`, `Q2`, `Per 100 Trades`, `Since You Joined`), accessible `joined_at` date/preset selector (visible when `Since You Joined` is active, initialized to `effective_joined_at_ist`), Reaction Lag pills (`30s`, `60s`, `3m`), and `Exclude No-SL Calls` switch.
     - Three tabular rupee cards (`Tipster Claimed`, `Realistic Follower [selected lag]`, `"Took Tip & Forgot" [3:15 PM / Expiry]`) + **3-Bar Rupee Drag Waterfall** (`lag_and_slippage_loss_inr`, `brokerage_and_statutory_tax_burn_inr`, `missed_chat_exit_and_theta_loss_inr`, reconciled dynamically to `selected_realistic_ending_inr`).
  4. **Interactive Three-Line Reality SVG Chart** + `<table className="sr-only">`.
  5. **5-Badge Telegram Forensic Red-Flag Scorecard** (unfiltered by `exclude_no_sl`).
* **Below the fold:** Filterable **Audited Trade Ledger** (`>= 48px` inspect buttons opening Flow 3).

```mermaid
stateDiagram-v2
    [*] --> loading: "Mount /channels/[channelId] or change window/lag/joined_at"
    loading --> empty: "status == EMPTY_CHANNEL"
    loading --> stale_or_embargoed: "embargoed_open_trades_count > 0"
    loading --> disputed_or_partial: "embargoed == 0 && (unparsed_media > 10% || gap || disputed)"
    loading --> populated: "embargoed == 0 && unparsed_media <= 10% && !gap && !disputed"
    loading --> error: "404 / 500 / Zod boundary error"
    populated --> loading: "Change window, lag (30s/60s/3m), or Exclude No-SL"
    stale_or_embargoed --> loading: "Change window to Q1 or advance local test clock >= 15:45 IST"
    disputed_or_partial --> loading: "Change window, lag, or joined_at preset"
    empty --> loading: "Select Demo Channel"
    error --> loading: "Click Retry"
```

---

### 3.4 Flow 3: Cryptographic tamper-proof and statutory fee waterfall drawer

* **Primary user job:** Inspect side-by-side `v0` `MESSAGE_CREATED` vs `MESSAGE_EDITED` / `MESSAGE_DELETED` / `DISQUALIFIED_FORWARDED_CALL` events, SHA-256 chain hashes, Merkle siblings, and itemized `StatutoryCostBreakdown`, or submit a non-destructive `DISPUTED_PARSE` note.

```mermaid
stateDiagram-v2
    [*] --> loading: "Click Inspect Proof on trade row"
    loading --> populated: "200 OK (!noforwards && !is_disputed_parse && filled)"
    loading --> stale_or_embargoed: "403 EMBARGO_ACTIVE (eval_clock_ist < embargo_until)"
    loading --> disputed_or_partial: "200 OK with noforwards text mask or is_disputed_parse"
    loading --> empty: "200 OK unexecuted/quarantined signal (0 market fills)"
    loading --> error: "Network failure"
    populated --> disputed_or_partial: "POST /dispute succeeds"
    error --> loading: "Click Retry"
```

---

### 3.5 Flow 4: Scoped Telegram QR link modal and 1-click cryptographic unlink

* **Primary user job:** Link a selected Telegram channel via QR (`auth.exportLoginToken`) after explicit bilingual DPDP consent (disclosing `Settings > Devices` registration and the Socket Zero-DM Firewall) or execute 1-click `auth.logOut` + DEK erasure.

```mermaid
stateDiagram-v2
    [*] --> empty: "Open Link Modal (DPDP consent unchecked)"
    empty --> loading: "Accept DPDP consent + click Generate QR"
    loading --> populated: "AWAITING_SCAN, SCANNED_PICK_CHANNEL, or BOUND (0 quarantined edits)"
    populated --> stale_or_embargoed: "state == EXPIRED (30s QR token timeout)"
    populated --> disputed_or_partial: "state == BOUND with quarantined_backfill_edits_count > 0"
    loading --> error: "state == FLOOD_WAIT_ERROR or network failure"
    stale_or_embargoed --> loading: "Click Refresh QR Token"
    error --> loading: "Retry after displayed cooldown"
```

---

### 3.6 Flow 5: `@TruePnLBot` `"Forward-a-Tip"` 5-second quick check (`/bot-check` route & webhook)

* **Primary user job:** Paste a forwarded Telegram tip or tap one of 4 preset test chips (Settled `NIFTY` fake-price scalp, `HDFCBANK` physical-delivery trap, `2026-04-06 11:20 IST` active embargoed call, or `.apk` + `xyz@okaxis` scam bait) for a `< 5s` forensic check.

```mermaid
stateDiagram-v2
    [*] --> empty: "Open /bot-check (form empty, 4 preset chips ready)"
    empty --> loading: "Submit tip or tap preset chip"
    loading --> populated: "verdict == SETTLED_3LINE_VERDICT"
    loading --> stale_or_embargoed: "verdict == INTRADAY_EMBARGO_MASKED (eval_clock_ist < 15:45 IST)"
    loading --> disputed_or_partial: "verdict == NON_SIGNAL_SCAM_OR_NOISE or UNEXECUTABLE_MISSING_EXPIRY"
    loading --> error: "Request timeout >5s or HTTP 400/500"
    populated --> loading: "Tap another preset chip"
    stale_or_embargoed --> loading: "Switch local test clock >= 15:45 IST"
    error --> empty: "Click Reset"
```

---

## 4. Formal verification invariants (`create-formal-verification-skill`)

Every code wave and the final `W3-VERIFY` gate must mechanically prove four invariants, including negative mutation tests showing each check fails when broken:

1. **Invariant 1 (Zero-residual rupee conservation across all lags and filters):** For every channel, window `W`, `ReactionLagSec in {30, 60, 180}`, and `exclude_no_sl in {false, true}`, `abs((claimed_ending_inr - lag_and_slippage_loss_inr - brokerage_and_statutory_tax_burn_inr) - selected_realistic_ending_inr) <= 0.02` and `abs((selected_realistic_ending_inr - missed_chat_exit_and_theta_loss_inr) - took_and_forgot_1515_ending_inr) <= 0.02`.
2. **Invariant 2 (Zero pre-join open-trade contamination):** For any `joined_at` timestamp `t_join`, `since_joined` return across all 3 curves excludes 100% of P&L from signals where `signal_ts < t_join`, even when those trades are open or `PENDING_ENTRY` at `t_join` and close hours or days after `t_join`.
3. **Invariant 3 (Append-only SHA-256 chain and bio/forward immutability):** Mutating 1 character of any `MESSAGE_CREATED` or `CHANNEL_BIO_UPDATED` text, deleting 1 losing `MESSAGE_CREATED` row, or recomputing a local channel chain without matching the anchored RFC 6962 daily Merkle root raises a deterministic `TamperVerificationError`.
4. **Invariant 4 (SEBI `15:45 IST` embargo non-leakage):** For every HTTP response from `/api/v1/channels/{id}/audit`, `/api/v1/channels/{id}/trades/{tid}/proof`, `/api/v1/bot/forward-check`, and `/api/v1/webhooks/telegram-bot` where `eval_clock_ist < trade.embargo_until` (`15:45:00+05:30` on closure date or open trade), serialized JSON contains zero open option strike numbers, zero live LTP floats, zero open target/SL levels, and zero unembargoed raw message strings.
