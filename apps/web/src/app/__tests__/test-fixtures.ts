import {
  BotQuickCheckResponseSchema,
  ChannelAuditApiResponseSchema,
  ChannelIdSchema,
  ChannelsListApiResponseSchema,
  DisputeNoteResponseSchema,
  QrSessionStartResponseSchema,
  QrSessionStatusResponseSchema,
  TradeTamperAndCostProofSchema,
  UnlinkChannelResponseSchema,
  type BotQuickCheckResponse,
  type ChannelAuditApiResponse,
  type ChannelsListApiResponse,
  type DisputeNoteResponse,
  type QrSessionStartResponse,
  type QrSessionStatusResponse,
  type TradeTamperAndCostProof,
  type UnlinkChannelResponse,
} from "@truepnl/contracts";

export const MOCK_CHANNELS_LIST_1130: ChannelsListApiResponse =
  ChannelsListApiResponseSchema.parse({
    channels: [
      {
        channel_id: "tg_1987654321",
        title: "Nifty Jackpot King VIP",
        handle: "@niftyjackpotking",
        is_demo_seed: true,
        is_user_linked: false,
        sebi_status: "SEBI_IMPERSONATION_MISMATCH",
        has_scam_alert: true,
        unparsed_media_call_rate_pct: 25.0,
        embargoed_open_trades_count: 0,
        settled_signals_count: 12,
        summary_90d_claimed_inr: 132400,
        summary_90d_realistic_60s_inr: 86400,
        summary_90d_forgot_1515_inr: 64200,
      },
      {
        channel_id: "tg_1845120987",
        title: "Alpha Quant Index Desk",
        handle: "@alphaquantra",
        is_demo_seed: true,
        is_user_linked: false,
        sebi_status: "REGISTRY_MATCH",
        has_scam_alert: false,
        unparsed_media_call_rate_pct: 0,
        embargoed_open_trades_count: 0,
        settled_signals_count: 8,
        summary_90d_claimed_inr: 114200,
        summary_90d_realistic_60s_inr: 108900,
        summary_90d_forgot_1515_inr: 103500,
      },
      {
        channel_id: "tg_1770043210",
        title: "Institutional QIB Block Pool",
        handle: null,
        is_demo_seed: true,
        is_user_linked: false,
        sebi_status: "UNREGISTERED",
        has_scam_alert: true,
        unparsed_media_call_rate_pct: 5.0,
        embargoed_open_trades_count: 1,
        settled_signals_count: 3,
        summary_90d_claimed_inr: 109000,
        summary_90d_realistic_60s_inr: 94100,
        summary_90d_forgot_1515_inr: 88200,
      },
      {
        channel_id: "tg_1600000001",
        title: "Newly Linked VIP Room",
        handle: null,
        is_demo_seed: true,
        is_user_linked: false,
        sebi_status: "UNREGISTERED",
        has_scam_alert: false,
        unparsed_media_call_rate_pct: 0,
        embargoed_open_trades_count: 0,
        settled_signals_count: 0,
        summary_90d_claimed_inr: null,
        summary_90d_realistic_60s_inr: null,
        summary_90d_forgot_1515_inr: null,
      },
    ],
  });

export const MOCK_EMPTY_AUDIT: ChannelAuditApiResponse =
  ChannelAuditApiResponseSchema.parse({
    status: "EMPTY_CHANNEL",
    channel_id: "tg_1600000001",
    title: "Newly Linked VIP Room",
    handle: null,
    sebi_status: "UNREGISTERED",
    last_ingested_at_ist: "2026-04-06T09:00:00+05:30",
    message_events_count: 1,
    latest_chain_head_sha256:
      "a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2",
  });

export function buildMockPopulatedAudit(options?: {
  readonly isUserLinked?: boolean;
  readonly lagSec?: 30 | 60 | 180;
  readonly window?: "90d" | "since_joined";
  readonly disputed?: boolean;
  readonly embargoedCount?: number;
}): ChannelAuditApiResponse {
  const lagSec = options?.lagSec ?? 60;
  const realisticEnding = lagSec === 30 ? 110200 : lagSec === 180 ? 106400 : 108900;
  const lagLoss = 114200 - realisticEnding - 1800;
  const forgotEnding = 103500;
  const thetaLoss = realisticEnding - forgotEnding;

  return ChannelAuditApiResponseSchema.parse({
    status: "POPULATED_AUDIT",
    channel_id: "tg_1845120987",
    title: "Alpha Quant Index Desk",
    handle: "@alphaquantra",
    is_demo_seed: true,
    is_user_linked: options?.isUserLinked ?? true,
    window: options?.window ?? "90d",
    effective_joined_at_ist: "2026-03-15T11:42:00+05:30",
    reaction_lag_sec: lagSec,
    exclude_no_sl: false,
    embargoed_open_trades_count: options?.embargoedCount ?? 0,
    has_stream_gap_warning: false,
    latest_chain_head_sha256:
      "1111222233334444555566667777888899990000aaaabbbbccccddddeeeeffff",
    worm_merkle_root_sha256:
      "ffff0000eeee1111dddd2222cccc3333bbbb4444aaaa55559999666688887777",
    rupee_simulator_100k: {
      starting_inr: 100000,
      effective_capital_denom_inr: 100000,
      selected_lag_sec: lagSec,
      claimed_ending_inr: 114200,
      selected_realistic_ending_inr: realisticEnding,
      realistic_30s_ending_inr: 110200,
      realistic_60s_ending_inr: 108900,
      realistic_180s_ending_inr: 106400,
      took_and_forgot_1515_ending_inr: forgotEnding,
      lag_and_slippage_loss_inr: lagLoss,
      brokerage_and_statutory_tax_burn_inr: 1800,
      missed_chat_exit_and_theta_loss_inr: thetaLoss,
      reconciliation_residual_inr: 0,
    },
    max_drawdown_realistic_pct: 4.2,
    max_drawdown_forgot_pct: 6.8,
    series: [
      {
        date_ist: "2026-03-30",
        claimed_balance_inr: 106000,
        realistic_balance_inr: 104100,
        forgot_1515_balance_inr: 101800,
        peak_open_capital_inr: 32000,
      },
      {
        date_ist: "2026-04-03",
        claimed_balance_inr: 114200,
        realistic_balance_inr: realisticEnding,
        forgot_1515_balance_inr: forgotEnding,
        peak_open_capital_inr: 35000,
      },
    ],
    forensic_5_badges: {
      badge_1_edit_delete: {
        edit_delete_rate_pct: 0,
        retroactive_edit_count: 0,
        deleted_signal_count: 0,
        deleted_losing_count: 0,
        total_audited_signals: 8,
      },
      badge_2_fake_price: {
        fake_price_mismatch_pct: 0,
        fake_price_count: 0,
        mean_entry_inflation_inr: 0,
      },
      badge_3_no_sl_hero_zero: {
        no_sl_or_hero_zero_ratio_pct: 0,
        missing_sl_count: 0,
        hero_zero_count: 0,
        averaging_down_no_sl_count: 0,
        missing_expiry_quarantine_count: 0,
      },
      badge_4_brokerage_burn: {
        tax_and_brokerage_burn_pct_of_100k: 1.8,
        tax_and_brokerage_burn_inr: 1800,
        calls_per_trading_day: 0.8,
        has_affiliate_demat_link: false,
      },
      badge_5_scam_and_sebi: {
        sebi_status: "REGISTRY_MATCH",
        claimed_sebi_id: "INH000008421",
        registered_entity_name: "Alpha Quant Research Desk",
        malicious_apk_count: 0,
        non_valid_upi_count: 0,
        detected_upi_handles: ["alphadesk.ra@validhdfc"],
        vip_paywall_domains: [],
      },
    },
    unparsed_media: {
      unparsed_media_call_rate_pct: 0,
      unparsed_photo_count: 0,
      unparsed_voice_or_video_note_count: 0,
      open_trade_celebration_sticker_count: 0,
      executable_text_signal_count: 8,
    },
    danger_counts: {
      OTM_EXPIRY_WIPEOUT: 0,
      STOCK_OPTION_PHYSICAL_DELIVERY_TRAP: 0,
      BTST_GAP_THROUGH_SL: 0,
      AVERAGING_DOWN_NO_SL: 0,
      HERO_ZERO_LOTTERY: 0,
      MISSING_EXPIRY_DATE: 0,
      MISSING_STOP_LOSS: 0,
      STALE_OR_FAKE_EXPIRY_CLAIM: 0,
      DISQUALIFIED_FORWARDED_CALL: 0,
      ILLIQUID_STRIKE_REJECTED: 0,
      ILLIQUID_FRONT_RUN_RISK: 0,
      FAKE_RUNNING_PRICE: 0,
      SAFE_RISKY_FORK_PENALTY: 0,
    },
    trades: [
      {
        kind: "SETTLED_INSPECTABLE_TRADE",
        trade_id: "trd_tg_1845120987_101_v1",
        signal_id: "101_v1",
        signal_ts_ist: "2026-03-31T10:00:00+05:30",
        closed_ts_ist: "2026-03-31T14:20:00+05:30",
        instrument_display: "NIFTY 31MAR 24400 CE",
        segment: "NFO_OPTIDX",
        execution_status: "CLOSED",
        claimed_entry_inr: 120,
        realistic_fill_inr: 122.5,
        realistic_exit_inr: 158,
        forgot_1515_exit_inr: 144,
        lots: 1,
        quantity: 75,
        claimed_pnl_inr: 2850,
        realistic_net_pnl_inr: 2595,
        forgot_1515_net_pnl_inr: 1545,
        total_statutory_and_brokerage_inr: 67.5,
        total_slippage_inr: 187.5,
        is_edited_after_post: false,
        is_deleted_by_admin: false,
        is_disputed_parse: options?.disputed ?? false,
        danger_badges: [],
      },
    ],
  });
}

export function buildMockTradeProof(disputeNotes: readonly string[] = []): TradeTamperAndCostProof {
  return TradeTamperAndCostProofSchema.parse({
    trade_id: "trd_tg_1845120987_101_v1",
    channel_id: "tg_1845120987",
    instrument_display: "NIFTY 31MAR 24400 CE",
    execution_status: "CLOSED",
    noforwards_active: false,
    is_disputed_parse: disputeNotes.length > 0,
    dispute_notes: disputeNotes,
    events: [
      {
        event_id: "101_MESSAGE_CREATED_0",
        seq_no: 1,
        event_type: "MESSAGE_CREATED",
        observed_at_ist: "2026-03-31T10:00:00+05:30",
        raw_text_or_masked: "BUY NIFTY 31MAR 24400 CE CMP 120 SL 102 TGT 158",
        is_text_masked_for_noforwards: false,
        prev_event_hash:
          "0000000000000000000000000000000000000000000000000000000000000000",
        event_sha256:
          "abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123456789",
      },
    ],
    merkle_root_sha256:
      "ffff0000eeee1111dddd2222cccc3333bbbb4444aaaa55559999666688887777",
    merkle_siblings: [
      {
        position: "RIGHT",
        hash_hex:
          "9999888877776666555544443333222211110000aaaabbbbccccddddeeeeffff",
      },
    ],
    cost_breakdown: {
      regime_id: "INDIA_FO_OCT2024_V1",
      brokerage_inr: 40,
      stt_inr: 11.85,
      exchange_txn_inr: 7.45,
      sebi_turnover_inr: 0.02,
      gst_inr: 8.54,
      stamp_duty_inr: 0.28,
      ancillary_dp_rms_inr: 0,
      slippage_inr: 187.5,
      total_cost_inr: 255.64,
    },
    claimed_pnl_inr: 2850,
    realistic_60s_net_pnl_inr: 2595,
    forgot_1515_net_pnl_inr: 1545,
  });
}

export const MOCK_DISPUTE_RESPONSE: DisputeNoteResponse =
  DisputeNoteResponseSchema.parse({
    dispute_recorded: true,
    trade_id: "trd_tg_1845120987_101_v1",
    preserved_realistic_net_pnl_inr: 2595,
  });

export const MOCK_UNLINK_RESPONSE: UnlinkChannelResponse =
  UnlinkChannelResponseSchema.parse({
    unlinked: true,
    mtproto_logged_out: true,
    dek_destroyed: true,
    channel_chain_preserved: true,
  });

export const MOCK_QR_STARTED: QrSessionStartResponse =
  QrSessionStartResponseSchema.parse({
    qr_session_id: "qrs_demo_001",
    status: {
      state: "AWAITING_SCAN",
      qr_login_uri: "tg://login?token=demo_scoped_token",
      expires_in_sec: 30,
    },
  });

export const MOCK_QR_SCANNED: QrSessionStatusResponse =
  QrSessionStatusResponseSchema.parse({
    state: "SCANNED_PICK_CHANNEL",
    channels: [
      {
        channel_id: "tg_1845120987",
        title: "Alpha Quant Index Desk",
        handle: "@alphaquantra",
        noforwards: false,
      },
    ],
  });

export const MOCK_QR_BOUND: Extract<QrSessionStatusResponse, { state: "BOUND" }> = {
  state: "BOUND",
  channel_id: ChannelIdSchema.parse("tg_1845120987"),
  joined_at_ist: "2026-04-06T11:30:00+05:30",
  quarantined_backfill_edits_count: 0,
};

export const MOCK_BOT_EMBARGO_RESPONSE: BotQuickCheckResponse =
  BotQuickCheckResponseSchema.parse({
    verdict: "INTRADAY_EMBARGO_MASKED",
    embargo_lifts_at_ist: "2026-04-06T15:45:00+05:30",
    fake_running_price_detected: false,
    danger_badges: [],
    scam_flags: [],
    sebi_status: "UNREGISTERED",
    objective_summary_copy:
      "Active same-day option strike and live LTP remain masked until 15:45 IST post-market close.",
  });

export const MOCK_BOT_SETTLED_RESPONSE: BotQuickCheckResponse =
  BotQuickCheckResponseSchema.parse({
    verdict: "SETTLED_3LINE_VERDICT",
    instrument_display: "NIFTY 07APR 24600 CE",
    execution_status: "CLOSED",
    claimed_entry_inr: 132,
    realistic_60s_fill_inr: 136.5,
    claimed_pnl_inr: 2475,
    realistic_60s_net_pnl_inr: 1840,
    forgot_1515_net_pnl_inr: -920,
    statutory_and_brokerage_inr: 68.4,
    danger_badges: ["FAKE_RUNNING_PRICE"],
    scam_flags: [],
    objective_summary_copy:
      "Post-market 15:45 IST settlement unlocked. Realistic t+60s entry filled at 136.50 vs quoted 132.00.",
  });
