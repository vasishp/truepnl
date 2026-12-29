"use client";

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ChevronDown, QrCode, ShieldCheck, Terminal } from "lucide-react";
import { STATUTORY_DISCLAIMER_TEXT } from "@truepnl/contracts";
import { DemoClockSwitcher } from "../../components";
import { AppShellProvider, useAppShell } from "./AppShellContext";
import { buildHrefWithClock } from "./url-params";

function AppShellChrome({
  children,
}: {
  readonly children: React.ReactNode;
}): React.JSX.Element {
  const pathname = usePathname() || "/";
  const { evalClockIst, setEvalClockIst, isLocalDemoMode, openQrModal } = useAppShell();

  const isChannelsActive = pathname === "/" || pathname.startsWith("/channels/");
  const isTipCheckActive =
    pathname.startsWith("/tip-check") || pathname.startsWith("/bot-check");

  return (
    <div className="flex min-h-screen w-full flex-col bg-canvas text-ink-primary">
      <a
        href="#main-content"
        data-testid="skip-to-content-link"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:inline-flex focus:min-h-tap focus:min-w-tap focus:items-center focus:rounded-lg focus:border-2 focus:border-ink-primary focus:bg-surface focus:px-4 focus:py-2.5 focus:text-sm focus:font-semibold focus:text-ink-primary focus:shadow-lg"
      >
        Skip to main content
      </a>

      <header
        data-testid="app-shell-header"
        className="border-b border-hairline bg-surface shadow-sm"
      >
        <div className="mx-auto flex max-w-7xl flex-col justify-between gap-2.5 px-4 py-2.5 sm:px-6 lg:flex-row lg:items-center lg:gap-4 lg:px-8">
          <Link
            href={buildHrefWithClock("/", evalClockIst)}
            data-testid="brand-home-link"
            className="min-h-tap min-w-tap inline-flex shrink-0 items-center gap-2.5 rounded-lg py-1 pr-2 text-left"
          >
            <span
              aria-hidden="true"
              className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-ink-primary text-surface"
            >
              <ShieldCheck className="h-5 w-5" />
            </span>
            <span className="min-w-0">
              <span className="block text-base font-extrabold leading-tight tracking-tight text-ink-primary sm:text-lg">
                TrueP&amp;L
              </span>
              <span className="block text-xs font-medium text-ink-muted">
                Telegram option tips, paper-traded
              </span>
            </span>
          </Link>

          <div className="flex flex-wrap items-center gap-2 lg:justify-end">
            <nav
              aria-label="Primary navigation"
              className="flex flex-wrap items-center gap-1.5 sm:gap-2"
            >
              <Link
                href={buildHrefWithClock("/", evalClockIst)}
                aria-current={isChannelsActive ? "page" : undefined}
                data-testid="nav-link-channels"
                className={`min-h-tap min-w-tap inline-flex items-center justify-center rounded-lg border px-3.5 py-2 text-xs font-semibold transition-colors sm:text-sm ${
                  isChannelsActive
                    ? "border-ink-primary bg-ink-primary text-surface"
                    : "border-hairline bg-subtle text-ink-secondary hover:bg-surface hover:text-ink-primary"
                }`}
              >
                Channels
              </Link>

              <Link
                href={buildHrefWithClock("/tip-check", evalClockIst)}
                aria-current={isTipCheckActive ? "page" : undefined}
                data-testid="nav-link-bot-check"
                className={`min-h-tap min-w-tap inline-flex items-center justify-center gap-1.5 rounded-lg border px-3.5 py-2 text-xs font-semibold transition-colors sm:text-sm ${
                  isTipCheckActive
                    ? "border-ink-primary bg-ink-primary text-surface"
                    : "border-hairline bg-subtle text-ink-secondary hover:bg-surface hover:text-ink-primary"
                }`}
              >
                <Terminal className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>Check a Tip</span>
              </Link>

              <button
                type="button"
                data-testid="nav-open-qr-modal-btn"
                onClick={openQrModal}
                className="min-h-tap min-w-tap inline-flex items-center justify-center gap-1.5 rounded-lg border border-hairline bg-surface px-3.5 py-2 text-xs font-semibold text-ink-primary transition-colors hover:bg-subtle sm:text-sm"
              >
                <QrCode className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>Connect Telegram</span>
              </button>
            </nav>

            <DemoClockSwitcher
              evalClockIst={evalClockIst}
              onChangeEvalClockIst={setEvalClockIst}
              isLocalDemoMode={isLocalDemoMode}
            />
          </div>
        </div>
      </header>

      <main
        id="main-content"
        tabIndex={-1}
        className="mx-auto w-full max-w-7xl flex-1 px-4 py-5 sm:px-6 lg:px-8 focus:outline-none"
      >
        {children}
      </main>

      <footer
        data-testid="app-shell-statutory-footer"
        className="mt-8 border-t border-hairline bg-surface"
      >
        <div className="mx-auto max-w-7xl px-4 py-4 text-xs leading-relaxed text-ink-muted sm:px-6 lg:px-8">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <p className="text-ink-secondary">
              Independent paper-trade software utility. Not a SEBI-registered Research Analyst,
              Investment Adviser, or PaRRVA agency.
            </p>
          </div>

          <details
            data-testid="footer-disclaimer-details"
            className="group mt-1.5 rounded-lg border border-hairline bg-subtle"
          >
            <summary className="min-h-tap flex cursor-pointer list-none items-center justify-between gap-2 px-3.5 py-2 text-xs font-semibold text-ink-secondary hover:text-ink-primary">
              <span>Regulatory &amp; Simulation Methodology Disclosure</span>
              <ChevronDown
                aria-hidden="true"
                className="h-4 w-4 shrink-0 text-ink-muted transition-transform group-open:rotate-180"
              />
            </summary>
            <div className="space-y-2 border-t border-hairline px-3.5 py-3 text-xs leading-relaxed text-ink-muted">
              <p>{STATUTORY_DISCLAIMER_TEXT}</p>
              <p>
                Intraday option strikes, entry levels, targets, stop-losses, and live LTP figures
                remain masked until 15:45 IST post-market close on trade closure date per SEBI
                research distribution rules. All observations report objective archived message
                events and standardized exchange candle fills.
              </p>
            </div>
          </details>
        </div>
      </footer>
    </div>
  );
}

export interface AppShellProps {
  readonly children: React.ReactNode;
  readonly initialEvalClockIst?: string;
}

export function AppShell({
  children,
  initialEvalClockIst,
}: AppShellProps): React.JSX.Element {
  return (
    <AppShellProvider
      {...(initialEvalClockIst !== undefined
        ? { initialEvalClockIst }
        : {})}
    >
      <AppShellChrome>{children}</AppShellChrome>
    </AppShellProvider>
  );
}
