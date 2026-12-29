"use client";

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { QrCode, ShieldCheck, Terminal } from "lucide-react";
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
  const isBotCheckActive = pathname.startsWith("/bot-check");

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
        <div className="mx-auto max-w-7xl space-y-3 px-4 py-3 sm:px-6 lg:px-8">
          <div className="flex flex-col justify-between gap-3 lg:flex-row lg:items-center">
            <div className="flex items-center justify-between gap-3">
              <Link
                href={buildHrefWithClock("/", evalClockIst)}
                data-testid="brand-home-link"
                className="min-h-tap min-w-tap inline-flex items-center gap-2.5 rounded-lg py-1 pr-2 text-left"
              >
                <span
                  aria-hidden="true"
                  className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-ink-primary text-surface"
                >
                  <ShieldCheck className="h-5 w-5" />
                </span>
                <span className="min-w-0">
                  <span className="block text-lg font-extrabold tracking-tight text-ink-primary">
                    TrueP&amp;L
                  </span>
                  <span className="block text-xs font-medium text-ink-muted">
                    Indian Telegram Paper-Trade Forensic Audit
                  </span>
                </span>
              </Link>
            </div>

            <nav
              aria-label="Primary audit navigation"
              className="flex flex-wrap items-center gap-2"
            >
              <Link
                href={buildHrefWithClock("/", evalClockIst)}
                aria-current={isChannelsActive ? "page" : undefined}
                data-testid="nav-link-channels"
                className={`min-h-tap min-w-tap inline-flex items-center justify-center rounded-lg border px-3.5 py-2.5 text-xs font-semibold transition-colors sm:text-sm ${
                  isChannelsActive
                    ? "border-ink-primary bg-ink-primary text-surface"
                    : "border-hairline bg-subtle text-ink-secondary hover:bg-surface hover:text-ink-primary"
                }`}
              >
                Channels
              </Link>

              <Link
                href={buildHrefWithClock("/bot-check", evalClockIst)}
                aria-current={isBotCheckActive ? "page" : undefined}
                data-testid="nav-link-bot-check"
                className={`min-h-tap min-w-tap inline-flex items-center justify-center gap-1.5 rounded-lg border px-3.5 py-2.5 text-xs font-semibold transition-colors sm:text-sm ${
                  isBotCheckActive
                    ? "border-ink-primary bg-ink-primary text-surface"
                    : "border-hairline bg-subtle text-ink-secondary hover:bg-surface hover:text-ink-primary"
                }`}
              >
                <Terminal className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>5s Tip Check (@TruePnLBot)</span>
              </Link>

              <button
                type="button"
                data-testid="nav-open-qr-modal-btn"
                onClick={openQrModal}
                className="min-h-tap min-w-tap inline-flex items-center justify-center gap-1.5 rounded-lg border border-hairline bg-surface px-3.5 py-2.5 text-xs font-semibold text-ink-primary transition-colors hover:bg-subtle sm:text-sm"
              >
                <QrCode className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>Link Telegram Channel (QR)</span>
              </button>
            </nav>
          </div>

          <div className="border-t border-subtle pt-2.5">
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
        className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 lg:px-8 focus:outline-none"
      >
        {children}
      </main>

      <footer
        data-testid="app-shell-statutory-footer"
        className="mt-10 border-t border-hairline bg-surface"
      >
        <div className="mx-auto max-w-7xl space-y-2 px-4 py-6 text-xs leading-relaxed text-ink-muted sm:px-6 lg:px-8">
          <p className="font-mono text-[11px] font-semibold uppercase tracking-wider text-ink-secondary">
            Statutory &amp; Regulatory Disclosure (Non-PaRRVA / Non-Advisory)
          </p>
          <p>{STATUTORY_DISCLAIMER_TEXT}</p>
          <p>
            Intraday option strikes, entry levels, targets, stop-losses, and live LTP figures remain
            masked until 15:45 IST post-market close on trade closure date per SEBI research
            distribution rules. All observations report objective archived message events and
            standardized exchange candle fills.
          </p>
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
