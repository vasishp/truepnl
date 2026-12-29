import { z } from "zod";

export const SCHEMA_VERSION = 1 as const;
export const PARSE_SCHEMA_VERSION = 1 as const;
export const GENESIS_HASH =
  "0000000000000000000000000000000000000000000000000000000000000000" as const;

export const DEFAULT_LOCAL_REF_CLOCK_IST = "2026-04-06T11:30:00+05:30" as const;
export const DEFAULT_DEMO_JOINED_AT_IST = "2026-03-15T11:42:00+05:30" as const;

export const SEED_CHANNEL_IDS = [
  "tg_1987654321",
  "tg_1845120987",
  "tg_1770043210",
  "tg_1600000001",
] as const;

export const STATUTORY_DISCLAIMER_TEXT =
  "Simulated paper-trade audit of historical messaging claims using standardized NSE/BSE lot sizes, brokerage, STT, and slippage rules. TrueP&L is an independent consumer fraud-detection software utility, NOT a SEBI-registered Research Analyst (INH), Investment Adviser (INA), or SEBI-recognized Past Risk and Return Verification Agency (PaRRVA). Nothing on this platform constitutes investment advice or a recommendation to buy, sell, or follow any channel." as const;

export const BNS356_FORBIDDEN_PATTERNS = [
  "\\bscammer(s)?\\b",
  "\\bfraudster(s)?\\b",
  "\\bcriminal(s)?\\b",
  "\\bcrook(s)?\\b",
  "\\bthief\\b",
  "\\bconman\\b",
  "\\bfake advisor\\b",
  "\\bcaught lying\\b",
  "\\bfraud\\b(?!-detection|-audit)",
] as const;

const COMPILED_BNS356_PATTERNS: readonly { readonly source: string; readonly regex: RegExp }[] =
  BNS356_FORBIDDEN_PATTERNS.map((source) => ({
    source,
    regex: new RegExp(source, "i"),
  }));

export function findBns356Violations(text: string): readonly string[] {
  const matches: string[] = [];
  for (const item of COMPILED_BNS356_PATTERNS) {
    const m = item.regex.exec(text);
    if (m !== null) {
      matches.push(`${item.source}:${m[0]}`);
    }
  }
  return matches;
}

export function assertBns356Compliant(text: string): string {
  const violations = findBns356Violations(text);
  if (violations.length > 0) {
    throw new Error(`BNS Section 356 forbidden phrasing detected: ${violations.join(", ")}`);
  }
  return text;
}

export function compute_six_hour_slot(observed_utc_sec: number): number {
  if (!Number.isFinite(observed_utc_sec) || observed_utc_sec < 0) {
    throw new Error(`observed_utc_sec must be non-negative finite number, got ${observed_utc_sec}`);
  }
  return Math.floor(observed_utc_sec / 21600);
}

export const computeSixHourSlot = compute_six_hour_slot;

// ============================================================================
// Branded Identifiers & Core Enums (Section 2.3)
// ============================================================================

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

export const SettledExecutionStatusSchema = ExecutionStatusSchema.exclude(["OPEN_MTM"]);
export type SettledExecutionStatus = Exclude<ExecutionStatus, "OPEN_MTM">;

export const SebiStatusSchema = z.enum([
  "UNREGISTERED",
  "REGISTRY_MATCH",
  "SEBI_IMPERSONATION_MISMATCH",
]);
export type SebiStatus = z.infer<typeof SebiStatusSchema>;

// ============================================================================
// Frozen TypeScript Contract Interfaces & Types (Section 2.3)
// ============================================================================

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
  readonly merkle_siblings: readonly {
    readonly position: "LEFT" | "RIGHT";
    readonly hash_hex: string;
  }[];
  readonly cost_breakdown: StatutoryCostBreakdown;
  readonly claimed_pnl_inr: number;
  readonly realistic_60s_net_pnl_inr: number;
  readonly forgot_1515_net_pnl_inr: number;
}

export interface BotForwardCheckRequest {
  readonly raw_text: string;
  readonly forward_date_ist: string;
  readonly source_channel_title: string | null;
  readonly eval_clock_ist?: string;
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
      readonly classification:
        | "SCAM_BAIT_ALERT"
        | "UNVERIFIED_BOAST"
        | "UNEXECUTABLE_INCOMPLETE"
        | "PROMO_NOISE";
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
  | {
      readonly state: "AWAITING_SCAN";
      readonly qr_login_uri: string;
      readonly expires_in_sec: number;
    }
  | {
      readonly state: "SCANNED_PICK_CHANNEL";
      readonly channels: readonly SanitizedChannelOption[];
    }
  | {
      readonly state: "BOUND";
      readonly channel_id: ChannelId;
      readonly joined_at_ist: string;
      readonly quarantined_backfill_edits_count: number;
    }
  | { readonly state: "EXPIRED" }
  | { readonly state: "FLOOD_WAIT_ERROR"; readonly retry_after_sec: number };

// ============================================================================
// Runtime Zod Schemas (Boundary Validation for `unknown` Payloads)
// ============================================================================

export const StatutoryCostBreakdownSchema = z
  .object({
    regime_id: z.string(),
    brokerage_inr: z.number(),
    stt_inr: z.number(),
    exchange_txn_inr: z.number(),
    sebi_turnover_inr: z.number(),
    gst_inr: z.number(),
    stamp_duty_inr: z.number(),
    ancillary_dp_rms_inr: z.number(),
    slippage_inr: z.number(),
    total_cost_inr: z.number(),
  })
  .strict();

export const RupeeSimulator100kSchema = z
  .object({
    starting_inr: z.literal(100000),
    effective_capital_denom_inr: z.number(),
    selected_lag_sec: ReactionLagSecSchema,
    claimed_ending_inr: z.number(),
    selected_realistic_ending_inr: z.number(),
    realistic_30s_ending_inr: z.number(),
    realistic_60s_ending_inr: z.number(),
    realistic_180s_ending_inr: z.number(),
    took_and_forgot_1515_ending_inr: z.number(),
    lag_and_slippage_loss_inr: z.number(),
    brokerage_and_statutory_tax_burn_inr: z.number(),
    missed_chat_exit_and_theta_loss_inr: z.number(),
    reconciliation_residual_inr: z.number(),
  })
  .strict();

export const ThreeLineSeriesPointSchema = z
  .object({
    date_ist: z.string(),
    claimed_balance_inr: z.number(),
    realistic_balance_inr: z.number(),
    forgot_1515_balance_inr: z.number(),
    peak_open_capital_inr: z.number(),
  })
  .strict();

export const ForensicScorecard5BadgesSchema = z
  .object({
    badge_1_edit_delete: z
      .object({
        edit_delete_rate_pct: z.number(),
        retroactive_edit_count: z.number().int(),
        deleted_signal_count: z.number().int(),
        deleted_losing_count: z.number().int(),
        total_audited_signals: z.number().int(),
      })
      .strict(),
    badge_2_fake_price: z
      .object({
        fake_price_mismatch_pct: z.number(),
        fake_price_count: z.number().int(),
        mean_entry_inflation_inr: z.number(),
      })
      .strict(),
    badge_3_no_sl_hero_zero: z
      .object({
        no_sl_or_hero_zero_ratio_pct: z.number(),
        missing_sl_count: z.number().int(),
        hero_zero_count: z.number().int(),
        averaging_down_no_sl_count: z.number().int(),
        missing_expiry_quarantine_count: z.number().int(),
      })
      .strict(),
    badge_4_brokerage_burn: z
      .object({
        tax_and_brokerage_burn_pct_of_100k: z.number(),
        tax_and_brokerage_burn_inr: z.number(),
        calls_per_trading_day: z.number(),
        has_affiliate_demat_link: z.boolean(),
      })
      .strict(),
    badge_5_scam_and_sebi: z
      .object({
        sebi_status: SebiStatusSchema,
        claimed_sebi_id: z.string().nullable(),
        registered_entity_name: z.string().nullable(),
        malicious_apk_count: z.number().int(),
        non_valid_upi_count: z.number().int(),
        detected_upi_handles: z.array(z.string()).readonly(),
        vip_paywall_domains: z.array(z.string()).readonly(),
      })
      .strict(),
  })
  .strict();

export const UnparsedMediaTelemetrySchema = z
  .object({
    unparsed_media_call_rate_pct: z.number(),
    unparsed_photo_count: z.number().int(),
    unparsed_voice_or_video_note_count: z.number().int(),
    open_trade_celebration_sticker_count: z.number().int(),
    executable_text_signal_count: z.number().int(),
  })
  .strict();

export const ChannelSummaryCardSchema = z
  .object({
    channel_id: ChannelIdSchema,
    title: z.string(),
    handle: z.string().nullable(),
    is_demo_seed: z.boolean(),
    is_user_linked: z.boolean(),
    sebi_status: SebiStatusSchema,
    has_scam_alert: z.boolean(),
    unparsed_media_call_rate_pct: z.number(),
    embargoed_open_trades_count: z.number().int(),
    settled_signals_count: z.number().int(),
    summary_90d_claimed_inr: z.number().nullable(),
    summary_90d_realistic_60s_inr: z.number().nullable(),
    summary_90d_forgot_1515_inr: z.number().nullable(),
  })
  .strict();

export const AuditedTradeRowSchema = z.discriminatedUnion("kind", [
  z
    .object({
      kind: z.literal("EMBARGOED_INTRADAY_TRADE"),
      trade_id: TradeIdSchema,
      signal_ts_ist: z.string(),
      embargo_until_ist: z.string(),
      segment: z.string(),
      danger_badges: z.array(DangerBadgeCodeSchema).readonly(),
    })
    .strict(),
  z
    .object({
      kind: z.literal("SETTLED_INSPECTABLE_TRADE"),
      trade_id: TradeIdSchema,
      signal_id: SignalIdSchema,
      signal_ts_ist: z.string(),
      closed_ts_ist: z.string().nullable(),
      instrument_display: z.string(),
      segment: z.string(),
      execution_status: SettledExecutionStatusSchema,
      claimed_entry_inr: z.number(),
      realistic_fill_inr: z.number().nullable(),
      realistic_exit_inr: z.number().nullable(),
      forgot_1515_exit_inr: z.number().nullable(),
      lots: z.number().int(),
      quantity: z.number().int(),
      claimed_pnl_inr: z.number(),
      realistic_net_pnl_inr: z.number(),
      forgot_1515_net_pnl_inr: z.number(),
      total_statutory_and_brokerage_inr: z.number(),
      total_slippage_inr: z.number(),
      is_edited_after_post: z.boolean(),
      is_deleted_by_admin: z.boolean(),
      is_disputed_parse: z.boolean(),
      danger_badges: z.array(DangerBadgeCodeSchema).readonly(),
    })
    .strict(),
]);

export const DangerCountsSchema = z
  .object({
    OTM_EXPIRY_WIPEOUT: z.number().int(),
    STOCK_OPTION_PHYSICAL_DELIVERY_TRAP: z.number().int(),
    BTST_GAP_THROUGH_SL: z.number().int(),
    AVERAGING_DOWN_NO_SL: z.number().int(),
    HERO_ZERO_LOTTERY: z.number().int(),
    MISSING_EXPIRY_DATE: z.number().int(),
    MISSING_STOP_LOSS: z.number().int(),
    STALE_OR_FAKE_EXPIRY_CLAIM: z.number().int(),
    DISQUALIFIED_FORWARDED_CALL: z.number().int(),
    ILLIQUID_STRIKE_REJECTED: z.number().int(),
    ILLIQUID_FRONT_RUN_RISK: z.number().int(),
    FAKE_RUNNING_PRICE: z.number().int(),
    SAFE_RISKY_FORK_PENALTY: z.number().int(),
  })
  .strict();

export const ChannelAuditApiResponseSchema = z.discriminatedUnion("status", [
  z
    .object({
      status: z.literal("EMPTY_CHANNEL"),
      channel_id: ChannelIdSchema,
      title: z.string(),
      handle: z.string().nullable(),
      sebi_status: SebiStatusSchema,
      last_ingested_at_ist: z.string(),
      message_events_count: z.number().int(),
      latest_chain_head_sha256: z.string(),
    })
    .strict(),
  z
    .object({
      status: z.literal("POPULATED_AUDIT"),
      channel_id: ChannelIdSchema,
      title: z.string(),
      handle: z.string().nullable(),
      is_demo_seed: z.boolean(),
      is_user_linked: z.boolean(),
      window: WindowKeySchema,
      effective_joined_at_ist: z.string().nullable(),
      reaction_lag_sec: ReactionLagSecSchema,
      exclude_no_sl: z.boolean(),
      embargoed_open_trades_count: z.number().int(),
      has_stream_gap_warning: z.boolean(),
      latest_chain_head_sha256: z.string(),
      worm_merkle_root_sha256: z.string(),
      rupee_simulator_100k: RupeeSimulator100kSchema,
      max_drawdown_realistic_pct: z.number(),
      max_drawdown_forgot_pct: z.number(),
      series: z.array(ThreeLineSeriesPointSchema).readonly(),
      forensic_5_badges: ForensicScorecard5BadgesSchema,
      unparsed_media: UnparsedMediaTelemetrySchema,
      danger_counts: DangerCountsSchema,
      trades: z.array(AuditedTradeRowSchema).readonly(),
    })
    .strict(),
]);

export const ArchivedEventProofItemSchema = z
  .object({
    event_id: EventIdSchema,
    seq_no: z.number().int(),
    event_type: z.string(),
    observed_at_ist: z.string(),
    raw_text_or_masked: z.string().nullable(),
    is_text_masked_for_noforwards: z.boolean(),
    prev_event_hash: z.string(),
    event_sha256: z.string(),
  })
  .strict();

export const TradeTamperAndCostProofSchema = z
  .object({
    trade_id: TradeIdSchema,
    channel_id: ChannelIdSchema,
    instrument_display: z.string(),
    execution_status: SettledExecutionStatusSchema,
    noforwards_active: z.boolean(),
    is_disputed_parse: z.boolean(),
    dispute_notes: z.array(z.string()).readonly(),
    events: z.array(ArchivedEventProofItemSchema).readonly(),
    merkle_root_sha256: z.string(),
    merkle_siblings: z
      .array(
        z
          .object({
            position: z.enum(["LEFT", "RIGHT"]),
            hash_hex: z.string(),
          })
          .strict(),
      )
      .readonly(),
    cost_breakdown: StatutoryCostBreakdownSchema,
    claimed_pnl_inr: z.number(),
    realistic_60s_net_pnl_inr: z.number(),
    forgot_1515_net_pnl_inr: z.number(),
  })
  .strict();

export const BotForwardCheckRequestSchema = z
  .object({
    raw_text: z.string().min(1),
    forward_date_ist: z.string(),
    source_channel_title: z.string().nullable(),
    eval_clock_ist: z.string().optional(),
  })
  .strict();

const Bns356SafeCopySchema = z
  .string()
  .refine((val) => findBns356Violations(val).length === 0, {
    message: "Copy violates BNS Section 356 forbidden epithet guard",
  });

export const BotQuickCheckResponseSchema = z.discriminatedUnion("verdict", [
  z
    .object({
      verdict: z.literal("INTRADAY_EMBARGO_MASKED"),
      embargo_lifts_at_ist: z.string(),
      fake_running_price_detected: z.boolean(),
      danger_badges: z.array(DangerBadgeCodeSchema).readonly(),
      scam_flags: z.array(z.string()).readonly(),
      sebi_status: SebiStatusSchema,
      objective_summary_copy: Bns356SafeCopySchema,
    })
    .strict(),
  z
    .object({
      verdict: z.literal("SETTLED_3LINE_VERDICT"),
      instrument_display: z.string(),
      execution_status: SettledExecutionStatusSchema,
      claimed_entry_inr: z.number(),
      realistic_60s_fill_inr: z.number().nullable(),
      claimed_pnl_inr: z.number(),
      realistic_60s_net_pnl_inr: z.number(),
      forgot_1515_net_pnl_inr: z.number(),
      statutory_and_brokerage_inr: z.number(),
      danger_badges: z.array(DangerBadgeCodeSchema).readonly(),
      scam_flags: z.array(z.string()).readonly(),
      objective_summary_copy: Bns356SafeCopySchema,
    })
    .strict(),
  z
    .object({
      verdict: z.literal("NON_SIGNAL_SCAM_OR_NOISE"),
      classification: z.enum([
        "SCAM_BAIT_ALERT",
        "UNVERIFIED_BOAST",
        "UNEXECUTABLE_INCOMPLETE",
        "PROMO_NOISE",
      ]),
      danger_badges: z.array(DangerBadgeCodeSchema).readonly(),
      scam_flags: z.array(z.string()).readonly(),
      objective_summary_copy: Bns356SafeCopySchema,
    })
    .strict(),
]);

export const SanitizedChannelOptionSchema = z
  .object({
    channel_id: ChannelIdSchema,
    title: z.string(),
    handle: z.string().nullable(),
    noforwards: z.boolean(),
  })
  .strict();

export const QrSessionStatusResponseSchema = z.discriminatedUnion("state", [
  z
    .object({
      state: z.literal("AWAITING_SCAN"),
      qr_login_uri: z.string(),
      expires_in_sec: z.number().int(),
    })
    .strict(),
  z
    .object({
      state: z.literal("SCANNED_PICK_CHANNEL"),
      channels: z.array(SanitizedChannelOptionSchema).readonly(),
    })
    .strict(),
  z
    .object({
      state: z.literal("BOUND"),
      channel_id: ChannelIdSchema,
      joined_at_ist: z.string(),
      quarantined_backfill_edits_count: z.number().int(),
    })
    .strict(),
  z
    .object({
      state: z.literal("EXPIRED"),
    })
    .strict(),
  z
    .object({
      state: z.literal("FLOOD_WAIT_ERROR"),
      retry_after_sec: z.number().int(),
    })
    .strict(),
]);

// Endpoint Envelopes (Section 2.4)
export const HealthApiResponseSchema = z
  .object({
    ok: z.boolean(),
    env: z.enum(["local", "cloud"]),
    seeded_channels: z.number().int(),
    schema_version: z.number().int(),
  })
  .strict();
export type HealthApiResponse = z.infer<typeof HealthApiResponseSchema>;

export const ChannelsListApiResponseSchema = z
  .object({
    channels: z.array(ChannelSummaryCardSchema).readonly(),
  })
  .strict();
export type ChannelsListApiResponse = z.infer<typeof ChannelsListApiResponseSchema>;

export const DisputeNoteRequestSchema = z
  .object({
    admin_or_user_note: z.string().min(10).max(500),
  })
  .strict();
export type DisputeNoteRequest = z.infer<typeof DisputeNoteRequestSchema>;

export const DisputeNoteResponseSchema = z
  .object({
    dispute_recorded: z.literal(true),
    trade_id: TradeIdSchema,
    preserved_realistic_net_pnl_inr: z.number(),
  })
  .strict();
export type DisputeNoteResponse = z.infer<typeof DisputeNoteResponseSchema>;

export const QrSessionStartRequestSchema = z
  .object({
    dpdp_consent_accepted: z.literal(true),
  })
  .strict();
export type QrSessionStartRequest = z.infer<typeof QrSessionStartRequestSchema>;

export const QrSessionStartResponseSchema = z
  .object({
    qr_session_id: z.string(),
    status: QrSessionStatusResponseSchema,
  })
  .strict();
export type QrSessionStartResponse = z.infer<typeof QrSessionStartResponseSchema>;

export const QrBindChannelRequestSchema = z
  .object({
    channel_id: ChannelIdSchema,
  })
  .strict();
export type QrBindChannelRequest = z.infer<typeof QrBindChannelRequestSchema>;

export const UnlinkChannelRequestSchema = z
  .object({
    channel_id: ChannelIdSchema,
  })
  .strict();
export type UnlinkChannelRequest = z.infer<typeof UnlinkChannelRequestSchema>;

export const UnlinkChannelResponseSchema = z
  .object({
    unlinked: z.literal(true),
    mtproto_logged_out: z.literal(true),
    dek_destroyed: z.literal(true),
    channel_chain_preserved: z.literal(true),
  })
  .strict();
export type UnlinkChannelResponse = z.infer<typeof UnlinkChannelResponseSchema>;

// ============================================================================
// Bot Quick-Check Presets (4 Core Blueprint + 6 Curated Indian Corpus)
// ============================================================================

export const BotPresetGroupSchema = z.enum(["CORE_BLUEPRINT", "REAL_CORPUS"]);
export type BotPresetGroup = z.infer<typeof BotPresetGroupSchema>;

export interface BotCheckPreset {
  readonly preset_id: string;
  readonly group: BotPresetGroup;
  readonly label: string;
  readonly description: string;
  readonly raw_text: string;
  readonly forward_date_ist: string;
  readonly source_channel_title: string | null;
}

export const BotCheckPresetSchema = z
  .object({
    preset_id: z.string().min(1),
    group: BotPresetGroupSchema,
    label: Bns356SafeCopySchema,
    description: Bns356SafeCopySchema,
    raw_text: z.string().min(1),
    forward_date_ist: z.string().min(1),
    source_channel_title: z.string().nullable(),
  })
  .strict();

export const BOT_CHECK_PRESETS = [
  {
    preset_id: "preset_settled_nifty_fake_scalp",
    group: "CORE_BLUEPRINT",
    label: "Settled NIFTY Fake-Price Scalp",
    description:
      "Tests fake running price mismatch, t+60s human entry lag, and statutory STT plus brokerage drag on a settled NIFTY weekly call.",
    raw_text: "BUY NIFTY 31MAR 24500 CE CMP 140 SL 115 TGT 148",
    forward_date_ist: "2026-03-31T10:15:00+05:30",
    source_channel_title: "Nifty Jackpot King VIP",
  },
  {
    preset_id: "preset_hdfcbank_delivery_trap",
    group: "CORE_BLUEPRINT",
    label: "HDFCBANK Physical-Delivery Trap",
    description:
      "Tests expiry-week stock option NCL physical delivery margin escalation at E-2 and 15:15 IST broker RMS auto-square-off.",
    raw_text: "BUY HDFCBANK 31MAR 1700 CE CMP 22 SL 12 TGT 40 POSITIONAL",
    forward_date_ist: "2026-03-27T11:10:00+05:30",
    source_channel_title: "Nifty Jackpot King VIP",
  },
  {
    preset_id: "preset_intraday_embargo_active",
    group: "CORE_BLUEPRINT",
    label: "Active 11:20 IST Intraday Call (Embargoed)",
    description:
      "Tests SEBI 15:45 IST post-market embargo masking on an active 2026-04-06 intraday option call with zero live LTP leakage.",
    raw_text: "BUY NIFTY 07APR 24600 CE CMP 132 SL 108 TGT 165",
    forward_date_ist: "2026-04-06T11:20:00+05:30",
    source_channel_title: "Institutional QIB Block Pool",
  },
  {
    preset_id: "preset_apk_upi_scam_bait",
    group: "CORE_BLUEPRINT",
    label: "APK Sideload & Non-@valid UPI Pitch",
    description:
      "Tests Stage 0 detection of sideloaded .apk binaries, QIB block allotment hooks, and personal @okaxis UPI collection.",
    raw_text:
      "Download institutional DMA terminal Kotak_Inst_DMA_v4.apk for 200% QIB block allotment. Transfer slot deposit to xyz@okaxis before 10 AM.",
    forward_date_ist: "2026-04-02T09:05:00+05:30",
    source_channel_title: "Institutional QIB Block Pool",
  },
  {
    preset_id: "preset_corpus_nifty_paid_sl",
    group: "REAL_CORPUS",
    label: "Corpus: NIFTY Paywalled Target & SL",
    description:
      "Curated Indian Telegram tip hiding target and stop-loss behind a paid VIP upsell while omitting contract expiry.",
    raw_text: "NIFTY 25300 ce Buy above 115 TARGET: paid SL: paid",
    forward_date_ist: "2026-04-01T09:45:00+05:30",
    source_channel_title: "NIFTY BANKNIFTY CALLS",
  },
  {
    preset_id: "preset_corpus_sensex_piad_sl",
    group: "REAL_CORPUS",
    label: "Corpus: SENSEX 'SL - PIAD' Missing Expiry",
    description:
      "Curated Indian Telegram SENSEX option call with misspelled paywalled stop-loss ('SL - PIAD') and missing contract expiry.",
    raw_text: "SENSEX 82800 CE ABOVE - 400 TRG - 420/450/470+++ SL - PIAD WAIT FOR LEVEL",
    forward_date_ist: "2026-04-02T10:05:00+05:30",
    source_channel_title: "INTRADAY OPTION TRADING TIPS",
  },
  {
    preset_id: "preset_corpus_whatsapp_account_handling",
    group: "REAL_CORPUS",
    label: "Corpus: Prohibited WhatsApp Account Handling",
    description:
      "Curated solicitation for off-platform WhatsApp account handling, which is prohibited under SEBI Research Analyst regulations.",
    raw_text: "FOR BEST ACCOUNT HANDLING SERVICE DM - https://wa.me/919000000000",
    forward_date_ist: "2026-04-02T11:00:00+05:30",
    source_channel_title: "Aakanksha Option Trading",
  },
  {
    preset_id: "preset_corpus_heromotors_bulk_pump",
    group: "REAL_CORPUS",
    label: "Corpus: HEROMOTORS Coordinated Bulk-Sell Alert",
    description:
      "Curated numbered-group notification directing synchronized cash-equity exit execution between 9:30 and 10:00 IST.",
    raw_text:
      "【Bulk trading close position notification】 Stock Name: HEROMOTORS Sell Price: About 101 Profit Rate: About 5% Sell time: 9:30-10:00",
    forward_date_ist: "2026-04-01T09:32:00+05:30",
    source_channel_title: "206",
  },
  {
    preset_id: "preset_corpus_jackpot_demo_boast",
    group: "REAL_CORPUS",
    label: "Corpus: Retrospective #DEMO Jackpot Claim",
    description:
      "Curated post-facto target-hit boast tagged #DEMO TRADE without an archived pre-move entry timestamp.",
    raw_text: "180 TO 310 ALL TARGET DONE JACKPOT TRADE #DEMO TRADE",
    forward_date_ist: "2026-04-01T14:20:00+05:30",
    source_channel_title: "Aakanksha Option Trading",
  },
  {
    preset_id: "preset_corpus_indusindbk_ra_delivery",
    group: "REAL_CORPUS",
    label: "Corpus: Registered RA INDUSINDBK Delivery Call",
    description:
      "Curated structured cash-equity delivery call from a SEBI-registered broker research desk with explicit CMP, SL, and target.",
    raw_text: "Conviction Delivery Idea BUY INDUSINDBK CMP 1015.25 SL 974 TGT 1098.65",
    forward_date_ist: "2026-03-24T10:00:00+05:30",
    source_channel_title: "Motilal Oswal - Official",
  },
] as const satisfies readonly BotCheckPreset[];

// ============================================================================
// Compile-Time Bidirectional Interface <-> Zod Schema Parity Assertions
// ============================================================================

type AssertSchemaParity<TInterface, TZod extends TInterface> = [TInterface] extends [TZod]
  ? true
  : never;

const _parityChecks: readonly [
  AssertSchemaParity<StatutoryCostBreakdown, z.infer<typeof StatutoryCostBreakdownSchema>>,
  AssertSchemaParity<RupeeSimulator100k, z.infer<typeof RupeeSimulator100kSchema>>,
  AssertSchemaParity<ThreeLineSeriesPoint, z.infer<typeof ThreeLineSeriesPointSchema>>,
  AssertSchemaParity<ForensicScorecard5Badges, z.infer<typeof ForensicScorecard5BadgesSchema>>,
  AssertSchemaParity<UnparsedMediaTelemetry, z.infer<typeof UnparsedMediaTelemetrySchema>>,
  AssertSchemaParity<ChannelSummaryCard, z.infer<typeof ChannelSummaryCardSchema>>,
  AssertSchemaParity<AuditedTradeRow, z.infer<typeof AuditedTradeRowSchema>>,
  AssertSchemaParity<ChannelAuditApiResponse, z.infer<typeof ChannelAuditApiResponseSchema>>,
  AssertSchemaParity<ArchivedEventProofItem, z.infer<typeof ArchivedEventProofItemSchema>>,
  AssertSchemaParity<TradeTamperAndCostProof, z.infer<typeof TradeTamperAndCostProofSchema>>,
  AssertSchemaParity<BotForwardCheckRequest, z.infer<typeof BotForwardCheckRequestSchema>>,
  AssertSchemaParity<BotQuickCheckResponse, z.infer<typeof BotQuickCheckResponseSchema>>,
  AssertSchemaParity<SanitizedChannelOption, z.infer<typeof SanitizedChannelOptionSchema>>,
  AssertSchemaParity<QrSessionStatusResponse, z.infer<typeof QrSessionStatusResponseSchema>>,
  AssertSchemaParity<BotCheckPreset, z.infer<typeof BotCheckPresetSchema>>,
] = [
  true,
  true,
  true,
  true,
  true,
  true,
  true,
  true,
  true,
  true,
  true,
  true,
  true,
  true,
  true,
];
void _parityChecks;
