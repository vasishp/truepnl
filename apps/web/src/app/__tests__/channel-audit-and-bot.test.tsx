import React from "react";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  DEFAULT_LOCAL_REF_CLOCK_IST,
  STATUTORY_DISCLAIMER_TEXT,
  findBns356Violations,
} from "@truepnl/contracts";
import { DEMO_CLOCK_POST_MARKET_IST } from "../../components";
import * as apiClient from "../../lib/api-client";
import { AppShell } from "../_shell/AppShell";
import BotCheckPage from "../bot-check/page";
import ChannelAuditPage from "../channels/[channelId]/page";
import {
  MOCK_BOT_EMBARGO_RESPONSE,
  MOCK_BOT_SETTLED_RESPONSE,
  MOCK_DISPUTE_RESPONSE,
  MOCK_EMPTY_AUDIT,
  MOCK_UNLINK_RESPONSE,
  buildMockPopulatedAudit,
  buildMockTradeProof,
} from "./test-fixtures";

const mockPush = vi.fn();
const mockReplace = vi.fn();
let currentPathname = "/channels/tg_1845120987";
let currentSearchString = "";
let currentParams: Record<string, string> = { channelId: "tg_1845120987" };

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push: mockPush,
    replace: mockReplace,
    prefetch: vi.fn(),
  }),
  usePathname: () => currentPathname,
  useSearchParams: () => new URLSearchParams(currentSearchString),
  useParams: () => currentParams,
}));

vi.mock("next/link", () => ({
  default: ({
    href,
    children,
    ...rest
  }: {
    readonly href: string;
    readonly children: React.ReactNode;
  } & React.AnchorHTMLAttributes<HTMLAnchorElement>) => (
    <a href={href} {...rest}>
      {children}
    </a>
  ),
}));

beforeEach(() => {
  currentPathname = "/channels/tg_1845120987";
  currentSearchString = "";
  currentParams = { channelId: "tg_1845120987" };
  mockPush.mockReset();
  mockReplace.mockReset();
  vi.restoreAllMocks();
});

afterEach(() => {
  cleanup();
});

describe("Route /channels/[channelId]", () => {
  it("rejects invalid channelId via ChannelIdSchema.safeParse without calling fetchChannelAudit", () => {
    currentPathname = "/channels/not_a_telegram_id";
    currentParams = { channelId: "not_a_telegram_id" };
    const fetchAuditSpy = vi.spyOn(apiClient, "fetchChannelAudit");

    const { container } = render(
      <AppShell>
        <ChannelAuditPage />
      </AppShell>,
    );

    expect(screen.getByTestId("audit-state-invalid-channel")).toBeDefined();
    expect(screen.getByTestId("error-back-to-channels-link")).toBeDefined();
    expect(fetchAuditSpy).not.toHaveBeenCalled();

    const text = container.textContent ?? "";
    expect(findBns356Violations(text)).toEqual([]);
    expect(text).not.toContain("\u2014");
    expect(text).not.toContain("\u2013");
  });

  it("renders empty channel state for tg_1600000001 with demo channel quick links and /bot-check CTA", async () => {
    currentPathname = "/channels/tg_1600000001";
    currentParams = { channelId: "tg_1600000001" };
    vi.spyOn(apiClient, "fetchChannelAudit").mockResolvedValue(MOCK_EMPTY_AUDIT);

    render(
      <AppShell>
        <ChannelAuditPage />
      </AppShell>,
    );

    await waitFor(() => {
      expect(screen.getByTestId("audit-state-empty")).toBeDefined();
    });

    expect(screen.getByTestId("empty-cta-bot-check").getAttribute("href")).toContain(
      "/bot-check",
    );
    expect(screen.getByTestId("empty-demo-link-tg_1987654321")).toBeDefined();
    expect(screen.getByTestId("empty-demo-link-tg_1845120987")).toBeDefined();
    expect(screen.getByTestId("empty-demo-link-tg_1770043210")).toBeDefined();
  });

  it("handles stale_or_embargoed -> populated via DemoClockSwitcher and error -> retry recovery", async () => {
    currentPathname = "/channels/tg_1770043210";
    currentParams = { channelId: "tg_1770043210" };
    let failFirst = true;

    vi.spyOn(apiClient, "fetchChannelAudit").mockImplementation(async (_id, params) => {
      if (failFirst) {
        failFirst = false;
        throw new apiClient.ApiClientError(503, "UPSTREAM_TIMEOUT", "Audit backend unavailable");
      }
      const isPostMarket = params?.evalClockIst === DEMO_CLOCK_POST_MARKET_IST;
      return buildMockPopulatedAudit({
        embargoedCount: isPostMarket ? 0 : 1,
      });
    });

    render(
      <AppShell>
        <ChannelAuditPage />
      </AppShell>,
    );

    await waitFor(() => {
      expect(screen.getByTestId("audit-state-error")).toBeDefined();
    });

    fireEvent.click(screen.getByTestId("audit-retry-btn"));

    await waitFor(() => {
      expect(screen.getByTestId("audit-state-stale_or_embargoed")).toBeDefined();
    });

    fireEvent.click(screen.getByTestId("clock-btn-1600-postmarket"));

    await waitFor(() => {
      expect(screen.getByTestId("audit-state-populated")).toBeDefined();
    });
  });

  it("syncs lag/window controls to URL, handles Unlink Channel, and wires TamperProofDrawer 403 embargo + dispute refresh", async () => {
    let isDisputed = false;
    const fetchAuditSpy = vi
      .spyOn(apiClient, "fetchChannelAudit")
      .mockImplementation(async (_id, params) =>
        buildMockPopulatedAudit({
          lagSec: params?.lagSec ?? 60,
          window: params?.window === "since_joined" ? "since_joined" : "90d",
          disputed: isDisputed,
          isUserLinked: true,
        }),
      );

    let proofCallCount = 0;
    const fetchProofSpy = vi
      .spyOn(apiClient, "fetchTradeProof")
      .mockImplementation(async () => {
        proofCallCount += 1;
        if (proofCallCount === 1) {
          throw new apiClient.ApiClientError(
            403,
            "EMBARGO_ACTIVE",
            "Trade proof locked until 15:45 IST",
          );
        }
        return buildMockTradeProof(
          isDisputed
            ? ["Message text cited next-week contract cycle in thread reply."]
            : [],
        );
      });

    const submitDisputeSpy = vi
      .spyOn(apiClient, "submitTradeDispute")
      .mockImplementation(async () => {
        isDisputed = true;
        return MOCK_DISPUTE_RESPONSE;
      });

    const unlinkSpy = vi
      .spyOn(apiClient, "unlinkTelegramChannel")
      .mockResolvedValue(MOCK_UNLINK_RESPONSE);

    const { container } = render(
      <AppShell>
        <ChannelAuditPage />
      </AppShell>,
    );

    await waitFor(() => {
      expect(screen.getByTestId("audit-state-populated")).toBeDefined();
    });

    expect(screen.getByTestId("header-chain-head-pill")).toBeDefined();
    expect(screen.getByTestId("header-merkle-root-pill")).toBeDefined();
    expect(screen.getByTestId("rupee-simulator-hero")).toBeDefined();
    expect(screen.getByTestId("three-line-reality-chart")).toBeDefined();
    expect(screen.getByTestId("forensic-scorecard-grid")).toBeDefined();
    expect(screen.getByTestId("audited-trade-ledger")).toBeDefined();

    // Switch reaction lag to 30s and verify URL sync + refetch
    fireEvent.click(screen.getByTestId("lag-pill-30"));
    expect(mockReplace).toHaveBeenCalledWith(
      expect.stringContaining("window=90d&lag=30&excludeNoSl=false"),
      { scroll: false },
    );
    await waitFor(() => {
      expect(fetchAuditSpy).toHaveBeenCalledWith(
        expect.anything(),
        expect.objectContaining({ lagSec: 30 }),
      );
    });

    // Switch window to since_joined
    fireEvent.click(screen.getByTestId("window-tab-since_joined"));
    expect(mockReplace).toHaveBeenCalledWith(
      expect.stringContaining("window=since_joined&lag=30"),
      { scroll: false },
    );

    // Open TamperProofDrawer -> first call returns 403 EMBARGO_ACTIVE -> stale_or_embargoed
    const inspectBtn = await waitFor(() =>
      screen.getByTestId("inspect-proof-trd_tg_1845120987_101_v1"),
    );
    inspectBtn.focus();
    fireEvent.click(inspectBtn);

    await waitFor(() => {
      expect(screen.getByTestId("proof-state-embargoed")).toBeDefined();
    });

    // Advance DemoClockSwitcher -> automatically re-fetches proof -> 200 OK populated
    fireEvent.click(screen.getByTestId("clock-btn-1600-postmarket"));

    await waitFor(() => {
      expect(fetchProofSpy).toHaveBeenCalledWith(
        expect.anything(),
        expect.anything(),
        expect.objectContaining({ evalClockIst: DEMO_CLOCK_POST_MARKET_IST }),
      );
      expect(screen.getByTestId("proof-state-populated")).toBeDefined();
    });

    // Submit 10..500 char dispute note -> refreshes both proof drawer and channel audit in place without unmounting
    const textarea = screen.getByLabelText(
      /Explain the parse discrepancy/i,
    );
    fireEvent.change(textarea, {
      target: {
        value: "Message text cited next-week contract cycle in thread reply.",
      },
    });
    fireEvent.click(screen.getByTestId("submit-dispute-btn"));
    expect(screen.queryByTestId("audit-state-loading")).toBeNull();
    expect(screen.getByTestId("tamper-proof-drawer")).toBeDefined();

    await waitFor(() => {
      expect(submitDisputeSpy).toHaveBeenCalledTimes(1);
      expect(screen.getByTestId("proof-state-disputed")).toBeDefined();
      expect(screen.getByTestId("audit-state-disputed_or_partial")).toBeDefined();
    });

    // Press Escape -> closes drawer and restores focus to the never-unmounted trigger button
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByTestId("tamper-proof-drawer")).toBeNull();
    expect(document.activeElement).toBe(inspectBtn);

    // Click Unlink Channel in header
    fireEvent.click(screen.getByTestId("header-unlink-channel-btn"));

    await waitFor(() => {
      expect(unlinkSpy).toHaveBeenCalledTimes(1);
      expect(screen.getByTestId("header-unlink-banner")).toBeDefined();
    });

    const fullText = container.textContent ?? "";
    expect(fullText.split(STATUTORY_DISCLAIMER_TEXT).length - 1).toBe(1);
    expect(findBns356Violations(fullText)).toEqual([]);
    expect(fullText).not.toContain("\u2014");
    expect(fullText).not.toContain("\u2013");
  });
});

describe("Route /bot-check (@TruePnLBot 5s Verifier)", () => {
  it("evaluates active intraday preset as embargoed at 11:30 IST and auto-transitions to settled 3-line verdict when Demo Clock switches to 16:00 IST", async () => {
    currentPathname = "/bot-check";
    const runBotSpy = vi
      .spyOn(apiClient, "runBotForwardCheck")
      .mockImplementation(async (req) => {
        if (req.eval_clock_ist === DEMO_CLOCK_POST_MARKET_IST) {
          return MOCK_BOT_SETTLED_RESPONSE;
        }
        return MOCK_BOT_EMBARGO_RESPONSE;
      });

    const { container } = render(
      <AppShell>
        <BotCheckPage />
      </AppShell>,
    );

    expect(
      screen.getByRole("heading", {
        level: 1,
        name: "@TruePnLBot Forward-a-Tip 5-Second Forensic Verifier",
      }),
    ).toBeDefined();

    // Tap active 2026-04-06 11:20 IST intraday preset chip
    fireEvent.click(screen.getByTestId("preset-preset_intraday_embargo_active"));

    await waitFor(() => {
      expect(runBotSpy).toHaveBeenCalledWith(
        expect.objectContaining({
          eval_clock_ist: DEFAULT_LOCAL_REF_CLOCK_IST,
        }),
        expect.objectContaining({
          evalClockIst: DEFAULT_LOCAL_REF_CLOCK_IST,
        }),
      );
      expect(screen.getByTestId("bot-verdict-embargo")).toBeDefined();
    });

    // Switch header Demo Clock to 16:00 IST -> automatically re-evaluates to SETTLED_3LINE_VERDICT
    fireEvent.click(screen.getByTestId("clock-btn-1600-postmarket"));

    await waitFor(() => {
      expect(runBotSpy).toHaveBeenCalledWith(
        expect.objectContaining({
          eval_clock_ist: DEMO_CLOCK_POST_MARKET_IST,
        }),
        expect.objectContaining({
          evalClockIst: DEMO_CLOCK_POST_MARKET_IST,
        }),
      );
      expect(screen.getByTestId("bot-verdict-settled")).toBeDefined();
    });

    const fullText = container.textContent ?? "";
    expect(fullText.split(STATUTORY_DISCLAIMER_TEXT).length - 1).toBe(1);
    expect(findBns356Violations(fullText)).toEqual([]);
    expect(fullText).not.toContain("\u2014");
    expect(fullText).not.toContain("\u2013");
  });
});
