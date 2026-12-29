import React from "react";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  ChannelIdSchema,
  SignalIdSchema,
  TradeIdSchema,
  findBns356Violations,
  type AuditedTradeRow,
  type ChannelSummaryCard,
  type ForensicScorecard5Badges,
  type RupeeSimulator100k,
  type ThreeLineSeriesPoint,
  type UnparsedMediaTelemetry,
} from "@truepnl/contracts";
import {
  AlertBanners,
  AuditedTradeLedger,
  ChannelSelectorCards,
  DEMO_CLOCK_EMBARGO_ACTIVE_IST,
  DEMO_CLOCK_POST_MARKET_IST,
  DemoClockSwitcher,
  ForensicScorecardGrid,
  RupeeSimulatorHero,
  ThreeLineRealityChart,
} from "../index";

afterEach(() => {
  cleanup();
});

const CH_MANIPULATIVE = ChannelIdSchema.parse("tg_1987654321");
const CH_RA = ChannelIdSchema.parse("tg_1845120987");
const SIG_1 = SignalIdSchema.parse("201_v1");
const SIG_ZERO = SignalIdSchema.parse("203_v1");
const TRD_SETTLED = TradeIdSchema.parse("trd_tg_1987654321_201_v1");
const TRD_EMBARGO = TradeIdSchema.parse("trd_tg_1987654321_202_v1");
const TRD_SKIPPED = TradeIdSchema.parse("trd_tg_1987654321_203_v1");

const SAMPLE_BADGES: ForensicScorecard5Badges = {
  badge_1_edit_delete: {
    edit_delete_rate_pct: 33.3,
    retroactive_edit_count: 8,
    deleted_signal_count: 6,
    deleted_losing_count: 5,
    total_audited_signals: 42,
  },
  badge_2_fake_price: {
    fake_price_mismatch_pct: 28.5,
    fake_price_count: 12,
    mean_entry_inflation_inr: 11.4,
  },
  badge_3_no_sl_hero_zero: {
    no_sl_or_hero_zero_ratio_pct: 40.0,
    missing_sl_count: 10,
    hero_zero_count: 4,
    averaging_down_no_sl_count: 3,
    missing_expiry_quarantine_count: 2,
  },
  badge_4_brokerage_burn: {
    tax_and_brokerage_burn_pct_of_100k: 18.6,
    tax_and_brokerage_burn_inr: 18600,
    calls_per_trading_day: 4.5,
    has_affiliate_demat_link: true,
  },
  badge_5_scam_and_sebi: {
    sebi_status: "SEBI_IMPERSONATION_MISMATCH",
    claimed_sebi_id: "INH000099999",
    registered_entity_name: null,
    malicious_apk_count: 1,
    non_valid_upi_count: 1,
    detected_upi_handles: ["kingtips@okaxis"],
    vip_paywall_domains: ["superprofile.bio"],
  },
};

const SAMPLE_MEDIA: UnparsedMediaTelemetry = {
  unparsed_media_call_rate_pct: 26.4,
  unparsed_photo_count: 9,
  unparsed_voice_or_video_note_count: 5,
  open_trade_celebration_sticker_count: 4,
  executable_text_signal_count: 39,
};

const SAMPLE_SIMULATOR: RupeeSimulator100k = {
  starting_inr: 100000,
  effective_capital_denom_inr: 100000,
  selected_lag_sec: 60,
  claimed_ending_inr: 135065,
  selected_realistic_ending_inr: 84210,
  realistic_30s_ending_inr: 89100,
  realistic_60s_ending_inr: 84210,
  realistic_180s_ending_inr: 77400,
  took_and_forgot_1515_ending_inr: 61800,
  lag_and_slippage_loss_inr: 32255,
  brokerage_and_statutory_tax_burn_inr: 18600,
  missed_chat_exit_and_theta_loss_inr: 22410,
  reconciliation_residual_inr: 0,
};

describe("DemoClockSwitcher", () => {
  it("toggles compact market clock pills between Live · 11:30 AM and Closed · 4:00 PM", () => {
    const onChange = vi.fn();
    const { rerender, container } = render(
      <DemoClockSwitcher
        evalClockIst={DEMO_CLOCK_EMBARGO_ACTIVE_IST}
        onChangeEvalClockIst={onChange}
      />,
    );

    const embargoBtn = screen.getByTestId("clock-btn-1130-embargo");
    const postBtn = screen.getByTestId("clock-btn-1600-postmarket");
    expect(embargoBtn.textContent).toContain("Live · 11:30 AM");
    expect(postBtn.textContent).toContain("Closed · 4:00 PM");
    expect(embargoBtn.getAttribute("aria-pressed")).toBe("true");
    expect(postBtn.getAttribute("aria-pressed")).toBe("false");

    fireEvent.click(postBtn);
    expect(onChange).toHaveBeenCalledWith(DEMO_CLOCK_POST_MARKET_IST);

    rerender(
      <DemoClockSwitcher
        evalClockIst={DEMO_CLOCK_POST_MARKET_IST}
        onChangeEvalClockIst={onChange}
      />,
    );
    expect(postBtn.getAttribute("aria-pressed")).toBe("true");
    expect(findBns356Violations(container.textContent ?? "")).toEqual([]);
    expect(container.textContent ?? "").not.toMatch(/[\u2014\u2013]/);
    expect(container.textContent ?? "").not.toContain("[");
  });
});

describe("ChannelSelectorCards across all 6 UI states", () => {
  const sampleCards: readonly ChannelSummaryCard[] = [
    {
      channel_id: CH_MANIPULATIVE,
      title: "Nifty Jackpot King VIP",
      handle: "@niftyjackpotvip",
      is_demo_seed: true,
      is_user_linked: false,
      sebi_status: "SEBI_IMPERSONATION_MISMATCH",
      has_scam_alert: true,
      unparsed_media_call_rate_pct: 26.4,
      embargoed_open_trades_count: 0,
      settled_signals_count: 28,
      summary_90d_claimed_inr: 135065,
      summary_90d_realistic_60s_inr: 84210,
      summary_90d_forgot_1515_inr: 61800,
    },
    {
      channel_id: CH_RA,
      title: "Alpha Quant Index Desk",
      handle: "@alphaquant",
      is_demo_seed: true,
      is_user_linked: false,
      sebi_status: "REGISTRY_MATCH",
      has_scam_alert: false,
      unparsed_media_call_rate_pct: 3.2,
      embargoed_open_trades_count: 0,
      settled_signals_count: 19,
      summary_90d_claimed_inr: 118400,
      summary_90d_realistic_60s_inr: 110250,
      summary_90d_forgot_1515_inr: 107318,
    },
  ];

  it("renders loading, empty, error, stale_or_embargoed, disputed_or_partial, and populated states with +/- colors", () => {
    const onSelect = vi.fn();
    const onRetry = vi.fn();

    const { rerender, container } = render(
      <ChannelSelectorCards screenState={{ kind: "loading" }} onSelectChannel={onSelect} />,
    );
    expect(screen.getByTestId("channels-state-loading")).toBeDefined();

    rerender(
      <ChannelSelectorCards
        screenState={{ kind: "empty" }}
        onSelectChannel={onSelect}
        onRetry={onRetry}
      />,
    );
    expect(screen.getByTestId("channels-state-empty")).toBeDefined();

    rerender(
      <ChannelSelectorCards
        screenState={{
          kind: "error",
          errorCode: "HTTP_500",
          message: "Service temporarily unreachable",
        }}
        onSelectChannel={onSelect}
        onRetry={onRetry}
      />,
    );
    fireEvent.click(screen.getByTestId("channels-retry-btn"));
    expect(onRetry).toHaveBeenCalledTimes(1);

    rerender(
      <ChannelSelectorCards
        screenState={{
          kind: "stale_or_embargoed",
          embargoLiftsAtIst: "3:45 PM",
          data: sampleCards,
        }}
        onSelectChannel={onSelect}
      />,
    );
    expect(screen.getByTestId("channels-state-stale_or_embargoed")).toBeDefined();

    rerender(
      <ChannelSelectorCards
        screenState={{
          kind: "disputed_or_partial",
          reasons: ["Some channels post over 20% image or voice tips."],
          data: sampleCards,
        }}
        onSelectChannel={onSelect}
      />,
    );
    expect(screen.getByTestId("channels-state-disputed_or_partial")).toBeDefined();

    rerender(
      <ChannelSelectorCards
        screenState={{ kind: "populated", data: sampleCards }}
        onSelectChannel={onSelect}
      />,
    );
    expect(container.textContent).toContain("Sorted by connection status, never ranked by return.");
    expect(container.textContent).toContain("+₹35,065");
    expect(container.textContent).toContain("-₹15,790");
    expect(container.textContent).toContain("₹1,07,318");
    expect(container.textContent).toContain("View Track Record →");

    fireEvent.click(screen.getByTestId("sebi-filter-SEBI_REGISTERED_RA"));
    expect(screen.queryByTestId(`channel-card-${CH_MANIPULATIVE}`)).toBeNull();
    expect(screen.getByTestId(`channel-card-${CH_RA}`)).toBeDefined();

    fireEvent.click(screen.getByTestId(`open-audit-${CH_RA}`));
    expect(onSelect).toHaveBeenCalledWith(CH_RA);

    fireEvent.click(screen.getByTestId("methodology-accordion-toggle"));
    expect(findBns356Violations(container.textContent ?? "")).toEqual([]);
    expect(container.textContent ?? "").not.toMatch(/[\u2014\u2013]/);
    expect(container.textContent ?? "").not.toContain("[");
  });
});

describe("AlertBanners, ForensicScorecardGrid, RupeeSimulatorHero, Chart, and Ledger", () => {
  it("renders compact expandable warning chips, fixed +/- colors, crisp chart, 5 risk checks, and ₹0 neutral ledger", () => {
    const onWindow = vi.fn();
    const onLag = vi.fn();
    const onNoSl = vi.fn();
    const onInspect = vi.fn();

    const series: readonly ThreeLineSeriesPoint[] = [
      {
        date_ist: "2026-03-25",
        claimed_balance_inr: 112000,
        realistic_balance_inr: 94200,
        forgot_1515_balance_inr: 81000,
        peak_open_capital_inr: 48000,
      },
      {
        date_ist: "2026-03-31",
        claimed_balance_inr: 135065,
        realistic_balance_inr: 84210,
        forgot_1515_balance_inr: 61800,
        peak_open_capital_inr: 52000,
      },
    ];

    const trades: readonly AuditedTradeRow[] = [
      {
        kind: "EMBARGOED_INTRADAY_TRADE",
        trade_id: TRD_EMBARGO,
        signal_ts_ist: "2026-04-06T11:20:00+05:30",
        embargo_until_ist: "2026-04-06T15:45:00+05:30",
        segment: "NFO_OPTIDX",
        danger_badges: ["MISSING_STOP_LOSS"],
      },
      {
        kind: "SETTLED_INSPECTABLE_TRADE",
        trade_id: TRD_SETTLED,
        signal_id: SIG_1,
        signal_ts_ist: "2026-03-27T11:10:00+05:30",
        closed_ts_ist: "2026-03-27T15:15:00+05:30",
        instrument_display: "HDFCBANK 31MAR 1700 CE",
        segment: "NFO_OPTSTK",
        execution_status: "CLOSED",
        claimed_entry_inr: 22,
        realistic_fill_inr: 23.4,
        realistic_exit_inr: 18.2,
        forgot_1515_exit_inr: 14.0,
        lots: 1,
        quantity: 550,
        claimed_pnl_inr: 4400,
        realistic_net_pnl_inr: -2945,
        forgot_1515_net_pnl_inr: -5255,
        total_statutory_and_brokerage_inr: 85,
        total_slippage_inr: 770,
        is_edited_after_post: true,
        is_deleted_by_admin: true,
        is_disputed_parse: false,
        danger_badges: ["STOCK_OPTION_PHYSICAL_DELIVERY_TRAP"],
      },
      {
        kind: "SETTLED_INSPECTABLE_TRADE",
        trade_id: TRD_SKIPPED,
        signal_id: SIG_ZERO,
        signal_ts_ist: "2026-03-28T10:10:00+05:30",
        closed_ts_ist: "2026-03-28T10:10:00+05:30",
        instrument_display: "NIFTY 24500 CE",
        segment: "NFO_OPTIDX",
        execution_status: "UNEXECUTABLE_MISSING_EXPIRY",
        claimed_entry_inr: 120,
        realistic_fill_inr: null,
        realistic_exit_inr: null,
        forgot_1515_exit_inr: null,
        lots: 1,
        quantity: 75,
        claimed_pnl_inr: 0,
        realistic_net_pnl_inr: 0,
        forgot_1515_net_pnl_inr: 0,
        total_statutory_and_brokerage_inr: 0,
        total_slippage_inr: 0,
        is_edited_after_post: false,
        is_deleted_by_admin: false,
        is_disputed_parse: false,
        danger_badges: ["MISSING_EXPIRY_DATE"],
      },
    ];

    const { container } = render(
      <div>
        <AlertBanners
          forensicBadges={SAMPLE_BADGES}
          unparsedMedia={SAMPLE_MEDIA}
          embargoedOpenTradesCount={1}
          embargoUntilIst="2026-04-06T15:45:00+05:30"
          hasStreamGapWarning={true}
          disputedTradesCount={1}
        />
        <RupeeSimulatorHero
          simulator={SAMPLE_SIMULATOR}
          windowKey="since_joined"
          onChangeWindow={onWindow}
          reactionLagSec={60}
          onChangeReactionLag={onLag}
          excludeNoSl={false}
          onChangeExcludeNoSl={onNoSl}
          effectiveJoinedAtIst="2026-03-15T11:42:00+05:30"
          maxDrawdownRealisticPct={18.4}
          maxDrawdownForgotPct={38.2}
        />
        <ThreeLineRealityChart series={series} reactionLagSec={60} />
        <ForensicScorecardGrid badges={SAMPLE_BADGES} />
        <AuditedTradeLedger trades={trades} onInspectProof={onInspect} />
      </div>,
    );

    const scamChip = screen.getByTestId("banner-scam-sebi");
    expect(scamChip.textContent).toContain("Unverified SEBI ID (INH000099999)");
    expect(screen.getByTestId("banner-embargo").textContent).toContain(
      "1 live call hidden till 3:45 PM",
    );
    expect(screen.getByTestId("banner-unparsed-media").textContent).toContain(
      "26% image/voice posts skipped",
    );
    expect(screen.queryByTestId("alert-chip-explanation")).toBeNull();
    fireEvent.click(scamChip);
    expect(screen.getByTestId("alert-chip-explanation")).toBeDefined();

    expect(screen.getByTestId("since-joined-controls")).toBeDefined();
    expect(screen.getByTestId("reconciliation-proof-badge").textContent).toContain(
      "Exact match (₹0 gap)",
    );
    expect(screen.getByTestId("hero-card-realistic").className).toContain(
      "bg-severity-critical-bg",
    );
    expect(screen.getByTestId("hero-card-forgot").className).toContain("bg-severity-critical-bg");

    fireEvent.click(screen.getByTestId("lag-pill-30"));
    expect(onLag).toHaveBeenCalledWith(30);

    fireEvent.click(screen.getByTestId("exclude-no-sl-switch"));
    expect(onNoSl).toHaveBeenCalledWith(true);

    const chartFocus = screen.getByTestId("chart-interactive-focus");
    fireEvent.keyDown(chartFocus, { key: "ArrowLeft" });
    expect(screen.getByTestId("chart-crosshair-readout").textContent).toContain("25 Mar 2026");

    const chartSection = screen.getByTestId("three-line-reality-chart");
    expect(chartSection.className).toContain("relative");
    expect(chartSection.className).toContain("overflow-hidden");

    const srTable = container.querySelector("div.sr-only > table");
    expect(srTable).not.toBeNull();
    expect(srTable?.className ?? "").not.toContain("sr-only");

    const baselineLabel = screen.getByText("₹1,00,000 Start");
    expect(baselineLabel.getAttribute("text-anchor")).toBe("end");

    const deliveryBadgeBtns = screen.getAllByText("Expiry margin trap");
    if (deliveryBadgeBtns[0]) {
      fireEvent.click(deliveryBadgeBtns[0]);
    }
    expect(screen.getByTestId("danger-badge-explanation-box").textContent).toContain(
      "physical delivery margin",
    );

    const embargoRow = screen.getByTestId(`ledger-row-${TRD_EMBARGO}`);
    expect(embargoRow.textContent).toContain("Live option call · Hidden till 3:45 PM");
    expect(embargoRow.textContent).not.toContain("NFO_OPTIDX");

    const skippedRow = screen.getByTestId(`ledger-row-${TRD_SKIPPED}`);
    expect(skippedRow.textContent).toContain("₹0");
    expect(skippedRow.textContent).not.toContain("+₹0");

    fireEvent.click(screen.getByTestId(`inspect-proof-${TRD_SETTLED}`));
    expect(onInspect).toHaveBeenCalledWith(TRD_SETTLED, expect.any(HTMLButtonElement));

    const allButtons = Array.from(container.querySelectorAll("button"));
    expect(allButtons.length).toBeGreaterThan(10);
    for (const btn of allButtons) {
      expect(btn.className).toContain("min-h-tap");
      expect(btn.className.includes("min-w-tap") || btn.className.includes("w-full")).toBe(true);
    }
    expect(container.innerHTML).not.toMatch(
      /(canvas|surface|subtle|hairline|ink|chart|severity)(-[a-z-]+)?\/[0-9]+/,
    );

    const allRenderedText = container.textContent ?? "";
    expect(allRenderedText).toContain("₹1,35,065");
    expect(allRenderedText).toContain("+₹35,065");
    expect(allRenderedText).toContain("-₹15,790");
    expect(allRenderedText).toContain("-₹38,200");
    expect(allRenderedText).not.toContain("[CRITICAL]");
    expect(allRenderedText).not.toContain("[WARNING]");
    expect(findBns356Violations(allRenderedText)).toEqual([]);
    expect(allRenderedText).not.toMatch(/[\u2014\u2013]/);
  });

  it("renders green card and suppresses -0.0% Max DD pill when ending balances >= ₹1,00,000", () => {
    const profitableSim: RupeeSimulator100k = {
      ...SAMPLE_SIMULATOR,
      claimed_ending_inr: 118400,
      selected_realistic_ending_inr: 110250,
      took_and_forgot_1515_ending_inr: 107318,
    };

    render(
      <RupeeSimulatorHero
        simulator={profitableSim}
        windowKey="90d"
        onChangeWindow={vi.fn()}
        reactionLagSec={60}
        onChangeReactionLag={vi.fn()}
        excludeNoSl={false}
        onChangeExcludeNoSl={vi.fn()}
        effectiveJoinedAtIst={null}
        maxDrawdownRealisticPct={0}
        maxDrawdownForgotPct={0.02}
      />,
    );

    const realisticCard = screen.getByTestId("hero-card-realistic");
    const forgotCard = screen.getByTestId("hero-card-forgot");
    expect(realisticCard.className).toContain("bg-severity-verified-bg");
    expect(forgotCard.className).toContain("bg-severity-verified-bg");
    expect(realisticCard.textContent).not.toContain("Max DD");
    expect(forgotCard.textContent).not.toContain("Max DD");
  });
});
