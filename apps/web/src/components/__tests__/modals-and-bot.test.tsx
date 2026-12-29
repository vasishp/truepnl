import React, { useState } from "react";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  BOT_CHECK_PRESETS,
  ChannelIdSchema,
  EventIdSchema,
  TradeIdSchema,
  findBns356Violations,
  type TradeTamperAndCostProof,
} from "@truepnl/contracts";
import {
  BotQuickCheckPanel,
  TamperProofDrawer,
  TelegramQrLinkModal,
} from "../index";

afterEach(() => {
  cleanup();
});

const CH_ID = ChannelIdSchema.parse("tg_1987654321");
const TRD_ID = TradeIdSchema.parse("trd_tg_1987654321_101_v1");
const EV_CREATED = EventIdSchema.parse("101_MESSAGE_CREATED_0");
const EV_EDITED = EventIdSchema.parse("101_MESSAGE_EDITED_1774934100");

const SAMPLE_PROOF: TradeTamperAndCostProof = {
  trade_id: TRD_ID,
  channel_id: CH_ID,
  instrument_display: "NIFTY 31MAR 24500 CE",
  execution_status: "CLOSED",
  noforwards_active: true,
  is_disputed_parse: false,
  dispute_notes: [],
  events: [
    {
      event_id: EV_CREATED,
      seq_no: 1,
      event_type: "MESSAGE_CREATED",
      observed_at_ist: "2026-03-31T10:15:00+05:30",
      raw_text_or_masked: "BUY NIFTY 31MAR 24500 CE CMP 140 SL 115 TGT 175",
      is_text_masked_for_noforwards: false,
      prev_event_hash: "0".repeat(64),
      event_sha256: "8f3c" + "1".repeat(56) + "a91b",
    },
    {
      event_id: EV_EDITED,
      seq_no: 2,
      event_type: "MESSAGE_EDITED",
      observed_at_ist: "2026-03-31T10:42:00+05:30",
      raw_text_or_masked: "BUY NIFTY 31MAR 24500 CE CMP 140 SL 95 TGT 175",
      is_text_masked_for_noforwards: false,
      prev_event_hash: "8f3c" + "1".repeat(56) + "a91b",
      event_sha256: "9b2e" + "2".repeat(56) + "c44d",
    },
  ],
  merkle_root_sha256: "7a11" + "3".repeat(56) + "f009",
  merkle_siblings: [{ position: "RIGHT", hash_hex: "5c22" + "4".repeat(56) + "e110" }],
  cost_breakdown: {
    regime_id: "FY25_26_FNO_OPT",
    brokerage_inr: 40,
    stt_inr: 14.5,
    exchange_txn_inr: 5.2,
    sebi_turnover_inr: 0.15,
    gst_inr: 8.16,
    stamp_duty_inr: 0.45,
    ancillary_dp_rms_inr: 0,
    slippage_inr: 37.5,
    total_cost_inr: 68.46,
  },
  claimed_pnl_inr: 2625,
  realistic_60s_net_pnl_inr: -1480,
  forgot_1515_net_pnl_inr: -3120,
};

describe("TamperProofDrawer accessibility, Escape close, focus restore, and all 6 states", () => {
  it("closes on Escape key and restores keyboard focus to the trigger button", () => {
    function Harness(): React.JSX.Element {
      const [open, setOpen] = useState(false);
      const [triggerEl, setTriggerEl] = useState<HTMLElement | null>(null);
      return (
        <div>
          <button
            type="button"
            data-testid="open-drawer-trigger"
            onClick={(e) => {
              setTriggerEl(e.currentTarget);
              setOpen(true);
            }}
          >
            Inspect Proof
          </button>
          <TamperProofDrawer
            isOpen={open}
            onClose={() => setOpen(false)}
            returnFocusEl={triggerEl}
            screenState={{
              kind: "disputed_or_partial",
              reasons: ["Protected channel noforwards flag is active."],
              data: SAMPLE_PROOF,
            }}
          />
        </div>
      );
    }

    const { container } = render(<Harness />);
    const trigger = screen.getByTestId("open-drawer-trigger");
    trigger.focus();
    fireEvent.click(trigger);

    const dialog = screen.getByTestId("tamper-proof-drawer");
    expect(dialog.getAttribute("role")).toBe("dialog");
    expect(dialog.getAttribute("aria-modal")).toBe("true");
    expect(screen.getByTestId("side-by-side-tamper-diff")).toBeDefined();
    expect(screen.getByTestId("noforwards-mask-notice")).toBeDefined();
    expect(screen.getByTestId("crypto-hashes-details")).toBeDefined();
    expect(dialog.textContent).toContain("₹68.46");
    expect(dialog.textContent).toContain("₹37.50");
    expect(dialog.textContent).toContain("₹105.96");
    expect(dialog.textContent).not.toContain("FY25_26_FNO_OPT");
    expect(dialog.textContent).not.toContain("[v0 ORIGINAL]");
    expect(dialog.parentElement?.className).toContain("bg-slate-900/50");
    expect(dialog.parentElement?.className).not.toContain("bg-ink-primary/40");
    expect(findBns356Violations(container.textContent ?? "")).toEqual([]);
    expect(container.textContent ?? "").not.toMatch(/[\u2014\u2013]/);

    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByTestId("tamper-proof-drawer")).toBeNull();
    expect(document.activeElement).toBe(trigger);
  });

  it("restores focus via data-testid fallback when original returnFocusEl was detached on re-render", () => {
    function RemountingRowHarness(): React.JSX.Element {
      const [open, setOpen] = useState(false);
      const [rowVersion, setRowVersion] = useState(0);
      const [triggerEl, setTriggerEl] = useState<HTMLElement | null>(null);
      return (
        <div>
          <button
            key={rowVersion}
            type="button"
            data-testid="remounted-inspect-btn"
            onClick={(e) => {
              setTriggerEl(e.currentTarget);
              setOpen(true);
            }}
          >
            Inspect Row v{rowVersion}
          </button>
          <button
            type="button"
            data-testid="force-remount-row"
            onClick={() => setRowVersion((v) => v + 1)}
          >
            Remount Row
          </button>
          <TamperProofDrawer
            isOpen={open}
            onClose={() => setOpen(false)}
            returnFocusEl={triggerEl}
            screenState={{ kind: "populated", data: SAMPLE_PROOF }}
          />
        </div>
      );
    }

    render(<RemountingRowHarness />);
    const initialBtn = screen.getByTestId("remounted-inspect-btn");
    fireEvent.click(initialBtn);
    fireEvent.click(screen.getByTestId("force-remount-row"));
    expect(initialBtn.isConnected).toBe(false);

    fireEvent.keyDown(document, { key: "Escape" });
    const replacementBtn = screen.getByTestId("remounted-inspect-btn");
    expect(replacementBtn.isConnected).toBe(true);
    expect(document.activeElement).toBe(replacementBtn);
  });

  it("renders loading, stale_or_embargoed, empty, error, and populated states plus dispute validation", async () => {
    const onSubmitDispute = vi.fn();
    const { rerender } = render(
      <TamperProofDrawer
        isOpen={true}
        onClose={vi.fn()}
        screenState={{ kind: "loading" }}
      />,
    );
    expect(screen.getByTestId("proof-state-loading")).toBeDefined();

    rerender(
      <TamperProofDrawer
        isOpen={true}
        onClose={vi.fn()}
        screenState={{
          kind: "stale_or_embargoed",
          embargoLiftsAtIst: "15:45 IST",
          data: null,
        }}
      />,
    );
    expect(screen.getByTestId("proof-state-embargoed")).toBeDefined();

    rerender(
      <TamperProofDrawer
        isOpen={true}
        onClose={vi.fn()}
        screenState={{ kind: "empty", message: "Zero market fills" }}
      />,
    );
    expect(screen.getByTestId("proof-state-empty")).toBeDefined();

    rerender(
      <TamperProofDrawer
        isOpen={true}
        onClose={vi.fn()}
        screenState={{ kind: "error", errorCode: "HTTP_500", message: "Proof read timeout" }}
      />,
    );
    expect(screen.getByTestId("proof-state-error")).toBeDefined();

    rerender(
      <TamperProofDrawer
        isOpen={true}
        onClose={vi.fn()}
        onSubmitDisputeNote={onSubmitDispute}
        screenState={{
          kind: "populated",
          data: { ...SAMPLE_PROOF, noforwards_active: false },
        }}
      />,
    );
    expect(screen.getByTestId("proof-state-populated")).toBeDefined();
    const textarea = screen.getByLabelText(/Explain the parse discrepancy/i);
    fireEvent.change(textarea, {
      target: { value: "Contract referred to next weekly series rather than current expiry." },
    });
    await act(async () => {
      fireEvent.click(screen.getByTestId("submit-dispute-btn"));
    });
    expect(onSubmitDispute).toHaveBeenCalledWith(
      "Contract referred to next weekly series rather than current expiry.",
    );
  });
});

describe("TelegramQrLinkModal Flow 4 statechart transitions", () => {
  it("gates QR generation on DPDP consent, exposes local simulation controls, binds with quarantine notice, and confirms unlink", () => {
    const onStart = vi.fn();
    const onSim = vi.fn();
    const onBind = vi.fn();
    const onUnlink = vi.fn();

    const { rerender, container } = render(
      <TelegramQrLinkModal
        isOpen={true}
        onClose={vi.fn()}
        screenState={{ kind: "empty" }}
        onStartSession={onStart}
        onSimulateStep={onSim}
        onBindChannel={onBind}
        onUnlinkChannel={onUnlink}
      />,
    );

    const genBtn = screen.getByTestId("generate-qr-token-btn");
    expect(genBtn.hasAttribute("disabled")).toBe(true);

    fireEvent.click(screen.getByTestId("dpdp-consent-checkbox"));
    expect(genBtn.hasAttribute("disabled")).toBe(false);
    fireEvent.click(genBtn);
    expect(onStart).toHaveBeenCalledTimes(1);

    rerender(
      <TelegramQrLinkModal
        isOpen={true}
        onClose={vi.fn()}
        screenState={{
          kind: "populated",
          data: {
            state: "AWAITING_SCAN",
            qr_login_uri: "tg://login?token=demo_buildathon",
            expires_in_sec: 30,
          },
        }}
        onStartSession={onStart}
        onSimulateStep={onSim}
        onBindChannel={onBind}
      />,
    );
    fireEvent.click(screen.getByTestId("sim-qr-scan-btn"));
    expect(onSim).toHaveBeenCalledWith("scan");
    fireEvent.click(screen.getByTestId("sim-qr-expire-btn"));
    expect(onSim).toHaveBeenCalledWith("expire");
    fireEvent.click(screen.getByTestId("sim-qr-flood-btn"));
    expect(onSim).toHaveBeenCalledWith("flood_wait");

    rerender(
      <TelegramQrLinkModal
        isOpen={true}
        onClose={vi.fn()}
        screenState={{
          kind: "populated",
          data: {
            state: "SCANNED_PICK_CHANNEL",
            channels: [
              {
                channel_id: CH_ID,
                title: "Nifty Jackpot King VIP",
                handle: null,
                noforwards: true,
              },
            ],
          },
        }}
        onStartSession={onStart}
        onBindChannel={onBind}
      />,
    );
    fireEvent.click(screen.getByTestId("bind-selected-channel-btn"));
    expect(onBind).toHaveBeenCalledWith(CH_ID);

    rerender(
      <TelegramQrLinkModal
        isOpen={true}
        onClose={vi.fn()}
        screenState={{
          kind: "disputed_or_partial",
          reasons: ["3 pre-link edited messages quarantined."],
          data: {
            state: "BOUND",
            channel_id: CH_ID,
            joined_at_ist: "2026-04-06T11:30:00+05:30",
            quarantined_backfill_edits_count: 3,
          },
        }}
        onStartSession={onStart}
        onBindChannel={onBind}
        onUnlinkChannel={onUnlink}
      />,
    );
    expect(screen.getByTestId("quarantined-backfill-notice")).toBeDefined();
    fireEvent.click(screen.getByTestId("unlink-channel-btn"));
    expect(onUnlink).toHaveBeenCalledWith(CH_ID);

    rerender(
      <TelegramQrLinkModal
        isOpen={true}
        onClose={vi.fn()}
        screenState={{ kind: "empty" }}
        onStartSession={onStart}
        onBindChannel={onBind}
        unlinkResult={{
          unlinked: true,
          mtproto_logged_out: true,
          dek_destroyed: true,
          channel_chain_preserved: true,
        }}
      />,
    );
    const unlinkCard = screen.getByTestId("unlink-confirmation-card");
    expect(unlinkCard.textContent).toContain("Channel Disconnected");
    expect(unlinkCard.textContent).toContain("Logged out of Telegram device");
    expect(unlinkCard.textContent).toContain("Session encryption key deleted");
    expect(unlinkCard.textContent).toContain("Channel link removed");
    expect(unlinkCard.textContent).toContain("Public trade history kept");
    expect(unlinkCard.textContent).not.toContain(": true");
    const qrDialog = screen.getByTestId("telegram-qr-link-modal");
    expect(qrDialog.parentElement?.className).toContain("bg-slate-900/50");
    expect(qrDialog.parentElement?.className).not.toContain("bg-ink-primary/40");
    expect(findBns356Violations(container.textContent ?? "")).toEqual([]);
    expect(container.textContent ?? "").not.toMatch(/[\u2014\u2013]/);
  });
});

describe("BotQuickCheckPanel Core Forensic Scenarios (4) and Real Indian Corpus Samples (6)", () => {
  it("renders all 10 presets across both groups, submits preset payloads, and renders all 3 verdict cards", () => {
    const onSubmit = vi.fn();
    const { rerender, container } = render(
      <BotQuickCheckPanel
        screenState={{ kind: "empty" }}
        onSubmitCheck={onSubmit}
        evalClockIst="2026-04-06T11:30:00+05:30"
      />,
    );

    expect(BOT_CHECK_PRESETS).toHaveLength(10);
    for (const preset of BOT_CHECK_PRESETS) {
      expect(screen.getByTestId(`preset-${preset.preset_id}`)).toBeDefined();
    }

    fireEvent.click(screen.getByTestId("preset-preset_corpus_sensex_piad_sl"));
    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({
        raw_text: "SENSEX 82800 CE ABOVE - 400 TRG - 420/450/470+++ SL - PIAD WAIT FOR LEVEL",
        eval_clock_ist: "2026-04-06T11:30:00+05:30",
      }),
    );

    rerender(
      <BotQuickCheckPanel
        screenState={{
          kind: "populated",
          data: {
            verdict: "SETTLED_3LINE_VERDICT",
            instrument_display: "NIFTY 31MAR 24500 CE",
            execution_status: "CLOSED",
            claimed_entry_inr: 140,
            realistic_60s_fill_inr: 145.5,
            claimed_pnl_inr: 600,
            realistic_60s_net_pnl_inr: 122,
            forgot_1515_net_pnl_inr: -2850,
            statutory_and_brokerage_inr: 65.5,
            danger_badges: ["FAKE_RUNNING_PRICE"],
            scam_flags: [],
            objective_summary_copy: "Claimed entry sat below prevailing 1-minute candle low.",
          },
        }}
        onSubmitCheck={onSubmit}
      />,
    );
    expect(screen.getByTestId("bot-verdict-settled")).toBeDefined();

    rerender(
      <BotQuickCheckPanel
        screenState={{
          kind: "stale_or_embargoed",
          embargoLiftsAtIst: "2026-04-06T15:45:00+05:30",
          data: {
            verdict: "INTRADAY_EMBARGO_MASKED",
            embargo_lifts_at_ist: "2026-04-06T15:45:00+05:30",
            fake_running_price_detected: true,
            danger_badges: ["MISSING_STOP_LOSS"],
            scam_flags: [],
            sebi_status: "UNREGISTERED",
            objective_summary_copy:
              "Active same-day option strike and live ticks remain masked until 15:45 IST.",
          },
        }}
        onSubmitCheck={onSubmit}
      />,
    );
    expect(screen.getByTestId("bot-verdict-embargo")).toBeDefined();

    rerender(
      <BotQuickCheckPanel
        screenState={{
          kind: "disputed_or_partial",
          reasons: ["Sideloaded APK binary detected."],
          data: {
            verdict: "NON_SIGNAL_SCAM_OR_NOISE",
            classification: "SCAM_BAIT_ALERT",
            danger_badges: [],
            scam_flags: ["MALICIOUS_APK_BINARY", "NON_VALID_UPI_HANDLE"],
            objective_summary_copy:
              "Message contains a sideloaded Android .apk binary and non-@valid UPI handle.",
          },
        }}
        onSubmitCheck={onSubmit}
      />,
    );
    expect(screen.getByTestId("bot-verdict-non-signal")).toBeDefined();

    expect(container.innerHTML).not.toMatch(
      /(canvas|surface|subtle|hairline|ink|chart|severity)(-[a-z-]+)?\/[0-9]+/,
    );
    const renderedCopy = container.textContent ?? "";
    expect(renderedCopy).not.toContain("[SETTLED 3-LINE AUDIT]");
    expect(renderedCopy).not.toContain("[FAKE_RUNNING_PRICE]");
    expect(findBns356Violations(renderedCopy)).toEqual([]);
    expect(renderedCopy).not.toMatch(/[\u2014\u2013]/);
  });
});
