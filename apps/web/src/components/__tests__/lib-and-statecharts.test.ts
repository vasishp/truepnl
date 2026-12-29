import { describe, expect, it, vi } from "vitest";
import {
  ChannelIdSchema,
  DangerBadgeCodeSchema,
  SignalIdSchema,
  TradeIdSchema,
  findBns356Violations,
  type BotQuickCheckResponse,
  type ChannelAuditApiResponse,
  type ChannelSummaryCard,
  type QrSessionStatusResponse,
  type TradeTamperAndCostProof,
} from "@truepnl/contracts";
import {
  formatInr,
  formatIstDateTime,
  formatIstShortDate,
  formatPnlInr,
  formatSignedInr,
  formatSignedPct,
  pnlColorClass,
  shortenSha256,
} from "../../lib/formatters";
import { encodeQrMatrix } from "../../lib/qr-encoder";
import {
  DANGER_BADGE_EXPLANATIONS,
  DANGER_BADGE_META,
  STATUTORY_DISCLAIMER_TEXT,
  formatEditDeleteTelemetry,
  formatExecutionStatusLabel,
  formatSebiStatusBadge,
} from "../../lib/bns356-copy";
import {
  ApiClientError,
  bindQrChannel,
  deriveAuditScreenState,
  deriveBotCheckState,
  deriveChannelsScreenState,
  deriveProofDrawerState,
  deriveQrModalState,
  fetchChannelsList,
  fetchTradeProof,
  pollQrSessionStatus,
  runBotForwardCheck,
  startQrSession,
  submitTradeDispute,
  unlinkTelegramChannel,
} from "../../lib/api-client";

const DEMO_CHANNEL_ID = ChannelIdSchema.parse("tg_1987654321");
const DEMO_SIGNAL_ID = SignalIdSchema.parse("101_v1");
const DEMO_TRADE_ID = TradeIdSchema.parse("trd_tg_1987654321_101_v1");

describe("Indian financial formatters", () => {
  it("formats Indian lakh and crore rupee grouping with explicit signs", () => {
    expect(formatInr(100000)).toBe("₹1,00,000");
    expect(formatInr(135065)).toBe("₹1,35,065");
    expect(formatInr(12500000)).toBe("₹1,25,00,000");
    expect(formatInr(-8420)).toBe("-₹8,420");
    expect(formatSignedInr(35065)).toBe("+₹35,065");
    expect(formatSignedInr(-21450)).toBe("-₹21,450");
    expect(formatSignedInr(0)).toBe("+₹0");
  });

  it("formats signed percentages, IST timestamps, and SHA-256 hashes deterministically", () => {
    expect(formatSignedPct(14.26, 1)).toBe("+14.3%");
    expect(formatSignedPct(-28.4, 1)).toBe("-28.4%");
    expect(formatSignedPct(0, 1)).toBe("+0.0%");
    expect(formatIstDateTime("2026-04-06T11:30:00+05:30")).toBe("06 Apr 2026, 11:30 IST");
    expect(formatIstDateTime("9999-12-31T15:45:00+05:30")).toBe("3:45 PM today");
    expect(formatIstShortDate("2026-03-31")).toBe("31 Mar");
    expect(pnlColorClass(0)).toBe("text-ink-muted");
    expect(pnlColorClass(120)).toBe("text-severity-verified-ink");
    expect(pnlColorClass(-120)).toBe("text-severity-critical-ink");
    expect(formatPnlInr(0)).toBe("₹0");
    expect(formatPnlInr(450)).toBe("+₹450");
    expect(formatPnlInr(-450)).toBe("-₹450");
    expect(
      shortenSha256("8f3c0123456789abcdef0123456789abcdef0123456789abcdef01234567a91b"),
    ).toBe("8f3c...a91b");
  });
});

describe("BNS Section 356 and unslop compliance for danger badges", () => {
  it("covers all 13 DangerBadgeCode values with zero BNS 356 or dash violations", () => {
    const allCodes = DangerBadgeCodeSchema.options;
    expect(allCodes).toHaveLength(13);

    for (const code of allCodes) {
      const explanation = DANGER_BADGE_EXPLANATIONS[code];
      const meta = DANGER_BADGE_META[code];
      expect(explanation.length).toBeGreaterThan(25);
      expect(meta.shortLabel.length).toBeGreaterThan(3);
      expect(findBns356Violations(explanation)).toEqual([]);
      expect(findBns356Violations(meta.shortLabel)).toEqual([]);
      expect(explanation).not.toMatch(/[\u2014\u2013]/);
      expect(meta.shortLabel).not.toMatch(/[\u2014\u2013]/);
    }

    expect(findBns356Violations(STATUTORY_DISCLAIMER_TEXT)).toEqual([]);
    const editCopy = formatEditDeleteTelemetry(14, 5, 42);
    expect(findBns356Violations(editCopy)).toEqual([]);
    expect(editCopy).toContain("14");
    expect(editCopy).toContain("42");

    expect(formatSebiStatusBadge("REGISTRY_MATCH").label).toBe("SEBI Verified");
    expect(formatSebiStatusBadge("SEBI_IMPERSONATION_MISMATCH").label).toBe("Unverified SEBI ID");
    expect(formatSebiStatusBadge("UNREGISTERED").label).toBe("Unregistered");
    expect(formatExecutionStatusLabel("CLOSED")).toBe("Traded");
    expect(formatExecutionStatusLabel("UNEXECUTABLE_MISSING_EXPIRY")).toBe("Skipped: No expiry");
    expect(DANGER_BADGE_META.FAKE_RUNNING_PRICE.shortLabel).toBe("Off-market entry");
    expect(DANGER_BADGE_META.STOCK_OPTION_PHYSICAL_DELIVERY_TRAP.shortLabel).toBe(
      "Expiry margin trap",
    );
  });
});

describe("Deterministic screen-state derivation across all 6 UI states", () => {
  const baseCard: ChannelSummaryCard = {
    channel_id: DEMO_CHANNEL_ID,
    title: "Alpha Quant Index Desk",
    handle: "@alphaquant",
    is_demo_seed: true,
    is_user_linked: false,
    sebi_status: "REGISTRY_MATCH",
    has_scam_alert: false,
    unparsed_media_call_rate_pct: 4.0,
    embargoed_open_trades_count: 0,
    settled_signals_count: 18,
    summary_90d_claimed_inr: 118000,
    summary_90d_realistic_60s_inr: 109400,
    summary_90d_forgot_1515_inr: 103200,
  };

  it("derives all 6 states for Channels selector screen", () => {
    expect(deriveChannelsScreenState({ isLoading: true }).kind).toBe("loading");
    expect(
      deriveChannelsScreenState({
        isLoading: false,
        error: new ApiClientError(500, "HTTP_500", "Backend unavailable"),
      }).kind,
    ).toBe("error");
    expect(deriveChannelsScreenState({ isLoading: false, channels: [] }).kind).toBe("empty");
    expect(deriveChannelsScreenState({ isLoading: false, channels: [baseCard] }).kind).toBe(
      "populated",
    );
    expect(
      deriveChannelsScreenState({
        isLoading: false,
        channels: [{ ...baseCard, embargoed_open_trades_count: 1 }],
      }).kind,
    ).toBe("stale_or_embargoed");
    expect(
      deriveChannelsScreenState({
        isLoading: false,
        channels: [{ ...baseCard, has_scam_alert: true, unparsed_media_call_rate_pct: 28 }],
      }).kind,
    ).toBe("disputed_or_partial");
  });

  it("derives all 6 states for Channel Audit screen with exact guard precedence", () => {
    expect(deriveAuditScreenState({ isLoading: true }).kind).toBe("loading");
    expect(
      deriveAuditScreenState({
        isLoading: false,
        error: new ApiClientError(404, "NOT_FOUND", "Channel missing"),
      }).kind,
    ).toBe("error");

    const emptyAudit: ChannelAuditApiResponse = {
      status: "EMPTY_CHANNEL",
      channel_id: DEMO_CHANNEL_ID,
      title: "Newly Linked VIP Room",
      handle: null,
      sebi_status: "UNREGISTERED",
      last_ingested_at_ist: "2026-04-06T11:00:00+05:30",
      message_events_count: 1,
      latest_chain_head_sha256: "a".repeat(64),
    };
    expect(deriveAuditScreenState({ isLoading: false, audit: emptyAudit }).kind).toBe("empty");

    const populatedAudit: ChannelAuditApiResponse = {
      status: "POPULATED_AUDIT",
      channel_id: DEMO_CHANNEL_ID,
      title: "Alpha Quant Index Desk",
      handle: "@alphaquant",
      is_demo_seed: true,
      is_user_linked: false,
      window: "90d",
      effective_joined_at_ist: null,
      reaction_lag_sec: 60,
      exclude_no_sl: false,
      embargoed_open_trades_count: 0,
      has_stream_gap_warning: false,
      latest_chain_head_sha256: "b".repeat(64),
      worm_merkle_root_sha256: "c".repeat(64),
      rupee_simulator_100k: {
        starting_inr: 100000,
        effective_capital_denom_inr: 100000,
        selected_lag_sec: 60,
        claimed_ending_inr: 118000,
        selected_realistic_ending_inr: 109400,
        realistic_30s_ending_inr: 111200,
        realistic_60s_ending_inr: 109400,
        realistic_180s_ending_inr: 105800,
        took_and_forgot_1515_ending_inr: 103200,
        lag_and_slippage_loss_inr: 4600,
        brokerage_and_statutory_tax_burn_inr: 4000,
        missed_chat_exit_and_theta_loss_inr: 6200,
        reconciliation_residual_inr: 0,
      },
      max_drawdown_realistic_pct: 6.4,
      max_drawdown_forgot_pct: 9.1,
      series: [
        {
          date_ist: "2026-03-31",
          claimed_balance_inr: 118000,
          realistic_balance_inr: 109400,
          forgot_1515_balance_inr: 103200,
          peak_open_capital_inr: 45000,
        },
      ],
      forensic_5_badges: {
        badge_1_edit_delete: {
          edit_delete_rate_pct: 0,
          retroactive_edit_count: 0,
          deleted_signal_count: 0,
          deleted_losing_count: 0,
          total_audited_signals: 18,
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
          tax_and_brokerage_burn_pct_of_100k: 4.0,
          tax_and_brokerage_burn_inr: 4000,
          calls_per_trading_day: 0.8,
          has_affiliate_demat_link: false,
        },
        badge_5_scam_and_sebi: {
          sebi_status: "REGISTRY_MATCH",
          claimed_sebi_id: "INH000008421",
          registered_entity_name: "Alpha Quant Research LLP",
          malicious_apk_count: 0,
          non_valid_upi_count: 0,
          detected_upi_handles: ["alphadesk.ra@validhdfc"],
          vip_paywall_domains: [],
        },
      },
      unparsed_media: {
        unparsed_media_call_rate_pct: 4.0,
        unparsed_photo_count: 1,
        unparsed_voice_or_video_note_count: 0,
        open_trade_celebration_sticker_count: 0,
        executable_text_signal_count: 24,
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
          trade_id: DEMO_TRADE_ID,
          signal_id: DEMO_SIGNAL_ID,
          signal_ts_ist: "2026-03-31T10:15:00+05:30",
          closed_ts_ist: "2026-03-31T11:05:00+05:30",
          instrument_display: "NIFTY 31MAR 24500 CE",
          segment: "NFO_OPTIDX",
          execution_status: "CLOSED",
          claimed_entry_inr: 140,
          realistic_fill_inr: 142.5,
          realistic_exit_inr: 158,
          forgot_1515_exit_inr: 149,
          lots: 1,
          quantity: 75,
          claimed_pnl_inr: 1350,
          realistic_net_pnl_inr: 1098,
          forgot_1515_net_pnl_inr: 423,
          total_statutory_and_brokerage_inr: 64.5,
          total_slippage_inr: 187.5,
          is_edited_after_post: false,
          is_deleted_by_admin: false,
          is_disputed_parse: false,
          danger_badges: [],
        },
      ],
    };

    expect(deriveAuditScreenState({ isLoading: false, audit: populatedAudit }).kind).toBe(
      "populated",
    );

    const disputedAudit: ChannelAuditApiResponse = {
      ...populatedAudit,
      unparsed_media: { ...populatedAudit.unparsed_media, unparsed_media_call_rate_pct: 24.5 },
    };
    expect(deriveAuditScreenState({ isLoading: false, audit: disputedAudit }).kind).toBe(
      "disputed_or_partial",
    );

    const embargoedAudit: ChannelAuditApiResponse = {
      ...disputedAudit,
      embargoed_open_trades_count: 1,
    };
    expect(deriveAuditScreenState({ isLoading: false, audit: embargoedAudit }).kind).toBe(
      "stale_or_embargoed",
    );
  });

  it("derives Proof drawer, Bot check, and QR modal screen states across all 6 states", () => {
    expect(deriveProofDrawerState({ isLoading: true }).kind).toBe("loading");
    expect(
      deriveProofDrawerState({
        isLoading: false,
        error: new ApiClientError(403, "EMBARGO_ACTIVE", "Embargo active until 15:45 IST"),
      }).kind,
    ).toBe("stale_or_embargoed");

    const sampleProof: TradeTamperAndCostProof = {
      trade_id: DEMO_TRADE_ID,
      channel_id: DEMO_CHANNEL_ID,
      instrument_display: "NIFTY 31MAR 24500 CE",
      execution_status: "CLOSED",
      noforwards_active: false,
      is_disputed_parse: false,
      dispute_notes: [],
      events: [],
      merkle_root_sha256: "d".repeat(64),
      merkle_siblings: [],
      cost_breakdown: {
        regime_id: "FY25_26_FNO_OPT",
        brokerage_inr: 40,
        stt_inr: 12,
        exchange_txn_inr: 4,
        sebi_turnover_inr: 0.1,
        gst_inr: 7.9,
        stamp_duty_inr: 0.5,
        ancillary_dp_rms_inr: 0,
        slippage_inr: 15,
        total_cost_inr: 79.5,
      },
      claimed_pnl_inr: 1200,
      realistic_60s_net_pnl_inr: 920,
      forgot_1515_net_pnl_inr: -450,
    };
    expect(deriveProofDrawerState({ isLoading: false, proof: sampleProof }).kind).toBe(
      "populated",
    );
    expect(
      deriveProofDrawerState({
        isLoading: false,
        proof: { ...sampleProof, noforwards_active: true },
      }).kind,
    ).toBe("disputed_or_partial");
    expect(
      deriveProofDrawerState({
        isLoading: false,
        proof: { ...sampleProof, execution_status: "UNEXECUTABLE_MISSING_EXPIRY" },
      }).kind,
    ).toBe("empty");

    // Bot Check
    expect(deriveBotCheckState({ isLoading: false }).kind).toBe("empty");
    expect(deriveBotCheckState({ isLoading: true }).kind).toBe("loading");
    const settledBot: BotQuickCheckResponse = {
      verdict: "SETTLED_3LINE_VERDICT",
      instrument_display: "NIFTY 31MAR 24500 CE",
      execution_status: "CLOSED",
      claimed_entry_inr: 140,
      realistic_60s_fill_inr: 145,
      claimed_pnl_inr: 600,
      realistic_60s_net_pnl_inr: 145,
      forgot_1515_net_pnl_inr: -2400,
      statutory_and_brokerage_inr: 65,
      danger_badges: ["FAKE_RUNNING_PRICE"],
      scam_flags: [],
      objective_summary_copy: "Entry quoted below prevailing market candle.",
    };
    expect(deriveBotCheckState({ isLoading: false, result: settledBot }).kind).toBe("populated");
    expect(
      deriveBotCheckState({
        isLoading: false,
        result: { ...settledBot, execution_status: "UNEXECUTABLE_MISSING_EXPIRY" },
      }).kind,
    ).toBe("disputed_or_partial");
    expect(
      deriveBotCheckState({
        isLoading: false,
        result: {
          verdict: "INTRADAY_EMBARGO_MASKED",
          embargo_lifts_at_ist: "2026-04-06T15:45:00+05:30",
          fake_running_price_detected: false,
          danger_badges: [],
          scam_flags: [],
          sebi_status: "UNREGISTERED",
          objective_summary_copy: "Active intraday option call redacted until 15:45 IST.",
        },
      }).kind,
    ).toBe("stale_or_embargoed");

    // QR Modal
    expect(deriveQrModalState({ isLoading: false }).kind).toBe("empty");
    const awaitingQr: QrSessionStatusResponse = {
      state: "AWAITING_SCAN",
      qr_login_uri: "tg://login?token=demo",
      expires_in_sec: 30,
    };
    expect(deriveQrModalState({ isLoading: false, status: awaitingQr }).kind).toBe("populated");
    expect(deriveQrModalState({ isLoading: false, status: { state: "EXPIRED" } }).kind).toBe(
      "stale_or_embargoed",
    );
    expect(
      deriveQrModalState({
        isLoading: false,
        status: {
          state: "BOUND",
          channel_id: DEMO_CHANNEL_ID,
          joined_at_ist: "2026-04-06T11:30:00+05:30",
          quarantined_backfill_edits_count: 3,
        },
      }).kind,
    ).toBe("disputed_or_partial");
    expect(
      deriveQrModalState({
        isLoading: false,
        status: { state: "FLOOD_WAIT_ERROR", retry_after_sec: 42 },
      }).kind,
    ).toBe("error");
  });

  it("validates unknown fetch payloads with Zod and forwards eval_clock_ist", async () => {
    const mockFetch = vi.fn().mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: async () => ({ channels: [baseCard] }),
    });
    vi.stubGlobal("fetch", mockFetch);

    const res = await fetchChannelsList({
      evalClockIst: "2026-04-06T16:00:00+05:30",
      baseUrl: "http://127.0.0.1:8080",
    });
    expect(res.channels).toHaveLength(1);
    expect(mockFetch).toHaveBeenCalledWith(
      "http://127.0.0.1:8080/api/v1/channels?eval_clock_ist=2026-04-06T16%3A00%3A00%2B05%3A30",
      expect.objectContaining({ method: "GET" }),
    );

    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: async () => ({ invalid_payload: true }),
    });
    await expect(
      runBotForwardCheck(
        {
          raw_text: "BUY NIFTY 24500 CE",
          forward_date_ist: "2026-04-06T11:00:00+05:30",
          source_channel_title: null,
        },
        { baseUrl: "http://127.0.0.1:8080" },
      ),
    ).rejects.toMatchObject({ errorCode: "ZOD_VALIDATION_ERROR" });

    mockFetch.mockResolvedValueOnce({
      ok: false,
      status: 403,
      json: async () => ({ detail: "EMBARGO_ACTIVE until 15:45 IST" }),
    });
    await expect(
      fetchTradeProof(DEMO_CHANNEL_ID, DEMO_TRADE_ID, {
        evalClockIst: "2026-04-06T11:30:00+05:30",
        baseUrl: "http://127.0.0.1:8080",
      }),
    ).rejects.toMatchObject({ status: 403, errorCode: "EMBARGO_ACTIVE" });

    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: async () => ({
        dispute_recorded: true,
        trade_id: DEMO_TRADE_ID,
        preserved_realistic_net_pnl_inr: 1098,
      }),
    });
    const disputeRes = await submitTradeDispute(
      DEMO_CHANNEL_ID,
      DEMO_TRADE_ID,
      { admin_or_user_note: "Strike referred to next weekly series." },
      { baseUrl: "http://127.0.0.1:8080" },
    );
    expect(disputeRes.dispute_recorded).toBe(true);

    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: async () => ({
        qr_session_id: "sess_1",
        status: { state: "AWAITING_SCAN", qr_login_uri: "tg://login?token=x", expires_in_sec: 30 },
      }),
    });
    const startRes = await startQrSession(
      { dpdp_consent_accepted: true },
      { baseUrl: "http://127.0.0.1:8080" },
    );
    expect(startRes.qr_session_id).toBe("sess_1");

    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: async () => ({ state: "EXPIRED" }),
    });
    const pollRes = await pollQrSessionStatus("sess_1", {
      simulateStep: "expire",
      baseUrl: "http://127.0.0.1:8080",
    });
    expect(pollRes.state).toBe("EXPIRED");

    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: async () => ({
        state: "BOUND",
        channel_id: DEMO_CHANNEL_ID,
        joined_at_ist: "2026-04-06T11:30:00+05:30",
        quarantined_backfill_edits_count: 2,
      }),
    });
    const boundRes = await bindQrChannel(
      "sess_1",
      { channel_id: DEMO_CHANNEL_ID },
      { baseUrl: "http://127.0.0.1:8080" },
    );
    expect(boundRes.quarantined_backfill_edits_count).toBe(2);

    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: async () => ({
        unlinked: true,
        mtproto_logged_out: true,
        dek_destroyed: true,
        channel_chain_preserved: true,
      }),
    });
    const unlinkRes = await unlinkTelegramChannel(
      { channel_id: DEMO_CHANNEL_ID },
      { baseUrl: "http://127.0.0.1:8080" },
    );
    expect(unlinkRes.dek_destroyed).toBe(true);

    vi.unstubAllGlobals();
  });

  it("encodes ISO/IEC 18004 QR matrices with hollow 7x7 finder rings and timing strips", () => {
    const m = encodeQrMatrix("tg://login?token=demo_scoped_token_1234567890");
    expect(m.length).toBe(29);
    // Hollow 7x7 top-left finder: outer border true, inner ring (1,1) false, bullseye (3,3) true, separator (7,0) false
    expect(m[0]?.[0]).toBe(true);
    expect(m[1]?.[1]).toBe(false);
    expect(m[3]?.[3]).toBe(true);
    expect(m[7]?.[0]).toBe(false);
    // Alternating timing strip on row 6
    expect(m[6]?.[8]).toBe(true);
    expect(m[6]?.[9]).toBe(false);
    expect(m[6]?.[10]).toBe(true);
  });
});
