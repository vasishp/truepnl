import React from "react";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  DEFAULT_LOCAL_REF_CLOCK_IST,
  SEED_CHANNEL_IDS,
  STATUTORY_DISCLAIMER_TEXT,
  findBns356Violations,
} from "@truepnl/contracts";
import { DEMO_CLOCK_POST_MARKET_IST } from "../../components";
import * as apiClient from "../../lib/api-client";
import { AppShell } from "../_shell/AppShell";
import HomePage from "../page";
import {
  MOCK_CHANNELS_LIST_1130,
  MOCK_QR_BOUND,
  MOCK_QR_SCANNED,
  MOCK_QR_STARTED,
} from "./test-fixtures";

const mockPush = vi.fn();
const mockReplace = vi.fn();
let currentPathname = "/";
let currentSearchString = "";

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push: mockPush,
    replace: mockReplace,
    prefetch: vi.fn(),
  }),
  usePathname: () => currentPathname,
  useSearchParams: () => new URLSearchParams(currentSearchString),
  useParams: () => ({}),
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
  currentPathname = "/";
  currentSearchString = "";
  mockPush.mockReset();
  mockReplace.mockReset();
  vi.restoreAllMocks();
});

afterEach(() => {
  cleanup();
});

describe("AppShell + Route / (Home Channel Selector)", () => {
  it("renders skip link, navigation tap targets, statutory disclaimer, and all 4 seeded channels", async () => {
    const fetchChannelsSpy = vi
      .spyOn(apiClient, "fetchChannelsList")
      .mockResolvedValue(MOCK_CHANNELS_LIST_1130);

    const { container } = render(
      <AppShell>
        <HomePage />
      </AppShell>,
    );

    expect(screen.getByTestId("skip-to-content-link").getAttribute("href")).toBe(
      "#main-content",
    );
    expect(
      screen.getByRole("heading", {
        level: 1,
        name: "See What ₹1,00,000 Actually Became on Telegram Tip Channels",
      }),
    ).toBeDefined();

    const navChannels = screen.getByTestId("nav-link-channels");
    const navBot = screen.getByTestId("nav-link-bot-check");
    const navQr = screen.getByTestId("nav-open-qr-modal-btn");
    const heroBot = screen.getByTestId("hero-cta-bot-check");
    const heroQr = screen.getByTestId("hero-cta-link-qr");

    for (const el of [navChannels, navBot, navQr, heroBot, heroQr]) {
      expect(el.className).toContain("min-h-tap");
      expect(el.className).toContain("min-w-tap");
    }

    await waitFor(() => {
      for (const seedId of SEED_CHANNEL_IDS) {
        expect(screen.getByTestId(`channel-card-${seedId}`)).toBeDefined();
      }
    });

    expect(fetchChannelsSpy).toHaveBeenCalledWith(
      expect.objectContaining({
        evalClockIst: DEFAULT_LOCAL_REF_CLOCK_IST,
      }),
    );

    expect(
      screen.getByTestId("app-shell-statutory-footer").textContent,
    ).toContain(STATUTORY_DISCLAIMER_TEXT);

    const fullRenderedText = container.textContent ?? "";
    expect(fullRenderedText.split(STATUTORY_DISCLAIMER_TEXT).length - 1).toBe(1);
    expect(findBns356Violations(fullRenderedText)).toEqual([]);
    expect(fullRenderedText).not.toContain("\u2014");
    expect(fullRenderedText).not.toContain("\u2013");
  });

  it("toggles DemoClockSwitcher, updates URL ?eval_clock_ist=, and preserves clock on channel navigation", async () => {
    const fetchChannelsSpy = vi
      .spyOn(apiClient, "fetchChannelsList")
      .mockResolvedValue(MOCK_CHANNELS_LIST_1130);

    render(
      <AppShell>
        <HomePage />
      </AppShell>,
    );

    await waitFor(() => {
      expect(screen.getByTestId("open-audit-tg_1987654321")).toBeDefined();
    });

    fireEvent.click(screen.getByTestId("clock-btn-1600-postmarket"));

    expect(mockReplace).toHaveBeenCalledWith(
      `/?eval_clock_ist=${encodeURIComponent(DEMO_CLOCK_POST_MARKET_IST)}`,
      { scroll: false },
    );

    await waitFor(() => {
      expect(fetchChannelsSpy).toHaveBeenCalledWith(
        expect.objectContaining({
          evalClockIst: DEMO_CLOCK_POST_MARKET_IST,
        }),
      );
    });

    await waitFor(() => {
      expect(screen.getByTestId("open-audit-tg_1987654321")).toBeDefined();
    });

    fireEvent.click(screen.getByTestId("open-audit-tg_1987654321"));

    expect(mockPush).toHaveBeenCalledWith(
      `/channels/tg_1987654321?eval_clock_ist=${encodeURIComponent(DEMO_CLOCK_POST_MARKET_IST)}`,
    );
  });

  it("opens TelegramQrLinkModal from hero CTA and executes consent -> scan -> bind flow", async () => {
    vi.spyOn(apiClient, "fetchChannelsList").mockResolvedValue(MOCK_CHANNELS_LIST_1130);
    const startQrSpy = vi
      .spyOn(apiClient, "startQrSession")
      .mockResolvedValue(MOCK_QR_STARTED);
    const pollQrSpy = vi
      .spyOn(apiClient, "pollQrSessionStatus")
      .mockResolvedValue(MOCK_QR_SCANNED);
    const bindQrSpy = vi
      .spyOn(apiClient, "bindQrChannel")
      .mockResolvedValue(MOCK_QR_BOUND);

    render(
      <AppShell>
        <HomePage />
      </AppShell>,
    );

    await waitFor(() => {
      expect(screen.getByTestId("hero-cta-link-qr")).toBeDefined();
    });

    fireEvent.click(screen.getByTestId("hero-cta-link-qr"));
    expect(screen.getByTestId("telegram-qr-link-modal")).toBeDefined();

    fireEvent.click(screen.getByTestId("dpdp-consent-checkbox"));
    fireEvent.click(screen.getByTestId("generate-qr-token-btn"));

    await waitFor(() => {
      expect(startQrSpy).toHaveBeenCalledWith(
        { dpdp_consent_accepted: true },
        expect.objectContaining({ evalClockIst: DEFAULT_LOCAL_REF_CLOCK_IST }),
      );
      expect(screen.getByTestId("qr-state-awaiting-scan")).toBeDefined();
    });

    fireEvent.click(screen.getByTestId("sim-qr-scan-btn"));

    await waitFor(() => {
      expect(pollQrSpy).toHaveBeenCalledWith(
        "qrs_demo_001",
        expect.objectContaining({ simulateStep: "scan" }),
      );
      expect(screen.getByTestId("qr-state-pick-channel")).toBeDefined();
    });

    fireEvent.click(screen.getByTestId("bind-selected-channel-btn"));

    await waitFor(() => {
      expect(bindQrSpy).toHaveBeenCalledWith(
        "qrs_demo_001",
        { channel_id: MOCK_QR_BOUND.channel_id },
        expect.objectContaining({ evalClockIst: DEFAULT_LOCAL_REF_CLOCK_IST }),
      );
      expect(screen.getByTestId("qr-state-bound")).toBeDefined();
    });
  });
});
