"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { QrCode, Terminal } from "lucide-react";
import type { ChannelId, ChannelSummaryCard } from "@truepnl/contracts";
import { ChannelSelectorCards, type ChannelSebiFilter } from "../../components";
import { deriveChannelsScreenState, fetchChannelsList } from "../../lib/api-client";
import { useAppShell } from "../_shell/AppShellContext";
import { buildHrefWithClock } from "../_shell/url-params";

export function HomeChannelsClient(): React.JSX.Element {
  const router = useRouter();
  const { evalClockIst, openQrModal, channelsRefreshNonce } = useAppShell();

  const [channels, setChannels] = useState<readonly ChannelSummaryCard[] | undefined>(undefined);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [error, setError] = useState<unknown>(undefined);
  const [retryNonce, setRetryNonce] = useState<number>(0);
  const [selectedFilter, setSelectedFilter] = useState<ChannelSebiFilter>("ALL");

  useEffect(() => {
    const controller = new AbortController();
    let cancelled = false;

    setIsLoading(true);
    setError(undefined);

    void fetchChannelsList({
      evalClockIst,
      signal: controller.signal,
    })
      .then((res) => {
        if (!cancelled) {
          setChannels(res.channels);
          setIsLoading(false);
        }
      })
      .catch((err: unknown) => {
        if (!cancelled && !controller.signal.aborted) {
          setError(err);
          setIsLoading(false);
        }
      });

    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [evalClockIst, channelsRefreshNonce, retryNonce]);

  const screenState = useMemo(
    () =>
      deriveChannelsScreenState({
        isLoading,
        channels,
        error,
      }),
    [channels, error, isLoading],
  );

  const handleSelectChannel = useCallback(
    (channelId: ChannelId): void => {
      router.push(buildHrefWithClock(`/channels/${channelId}`, evalClockIst));
    },
    [evalClockIst, router],
  );

  const handleOpenTipCheck = useCallback((): void => {
    router.push(buildHrefWithClock("/tip-check", evalClockIst));
  }, [evalClockIst, router]);

  const handleRetry = useCallback((): void => {
    setRetryNonce((prev) => prev + 1);
  }, []);

  return (
    <div className="space-y-6">
      <section
        aria-labelledby="home-hero-heading"
        data-testid="home-hero-section"
        className="rounded-2xl border border-hairline bg-surface p-4 shadow-sm sm:p-6"
      >
        <div className="grid grid-cols-1 items-center gap-5 lg:grid-cols-12 lg:gap-6">
          <div className="space-y-3.5 lg:col-span-6">
            <h1
              id="home-hero-heading"
              className="text-2xl font-extrabold tracking-tight text-ink-primary sm:text-3xl lg:text-[32px] lg:leading-[1.15]"
            >
              See if Telegram tips actually make money.
            </h1>

            <p className="text-sm leading-relaxed text-ink-secondary">
              Every option call is paper-traded on real 1-minute NSE and BSE prices after a
              60-second human delay, brokerage, and taxes.
            </p>

            <div className="flex flex-wrap items-center gap-2.5 pt-1">
              <Link
                href={buildHrefWithClock("/tip-check", evalClockIst)}
                data-testid="hero-cta-bot-check"
                className="min-h-tap min-w-tap inline-flex items-center justify-center gap-2 rounded-lg bg-ink-primary px-4 py-2.5 text-sm font-semibold text-surface transition-opacity hover:opacity-90"
              >
                <Terminal className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>Check a Tip (5s)</span>
              </Link>

              <button
                type="button"
                data-testid="hero-cta-link-qr"
                onClick={openQrModal}
                className="min-h-tap min-w-tap inline-flex items-center justify-center gap-2 rounded-lg border border-hairline bg-subtle px-4 py-2.5 text-sm font-semibold text-ink-primary transition-colors hover:bg-surface"
              >
                <QrCode className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>Connect Telegram</span>
              </button>
            </div>
          </div>

          <div
            data-testid="hero-chat-vs-reality-card"
            className="grid grid-cols-1 gap-2.5 rounded-xl border border-hairline bg-subtle p-3 sm:grid-cols-2 lg:col-span-6"
          >
            <div className="flex flex-col justify-between space-y-2 rounded-lg border border-hairline bg-surface p-3">
              <div className="space-y-2">
                <p className="text-[11px] font-bold uppercase tracking-wider text-ink-muted">
                  Telegram VIP Chat
                </p>

                <div className="rounded-md border border-hairline bg-subtle px-2.5 py-1.5 font-mono text-[11px] text-ink-primary tabular-nums">
                  10:15 AM · BUY NIFTY 24500 CE @ 140
                </div>

                <div className="rounded-md border border-severity-verified-border bg-severity-verified-bg px-2.5 py-1.5 font-mono text-[11px] font-semibold text-severity-verified-ink tabular-nums">
                  10:18 AM · 148 BOOKED!! EASY MONEY
                </div>
              </div>

              <span className="inline-block w-fit rounded-full border border-severity-critical-border bg-severity-critical-bg px-2.5 py-0.5 text-[11px] font-medium text-severity-critical-ink line-through tabular-nums">
                Deleted 3:22 PM: NIFTY 24700 CE
              </span>
            </div>

            <div className="flex flex-col justify-between space-y-2 rounded-lg border border-hairline bg-surface p-3">
              <div className="space-y-2">
                <p className="text-[11px] font-bold uppercase tracking-wider text-ink-primary">
                  Real ₹1,00,000 Paper Record
                </p>

                <div className="flex items-center justify-between gap-2 rounded-md border border-severity-critical-border bg-severity-critical-bg px-2.5 py-1.5">
                  <span className="text-[11px] font-medium text-ink-primary tabular-nums">
                    60s later fill @ ₹142.50 + taxes
                  </span>
                  <strong className="shrink-0 font-mono text-xs font-extrabold text-severity-critical-ink tabular-nums">
                    -₹3,717
                  </strong>
                </div>

                <div className="flex items-center justify-between gap-2 rounded-md border border-severity-critical-border bg-severity-critical-bg px-2.5 py-1.5">
                  <span className="text-[11px] font-medium text-ink-primary tabular-nums">
                    Deleted 24700 CE loser kept
                  </span>
                  <strong className="shrink-0 font-mono text-xs font-extrabold text-severity-critical-ink tabular-nums">
                    -₹10,759
                  </strong>
                </div>
              </div>

              <p className="text-[11px] text-ink-muted">
                Edited and deleted posts stay on record.
              </p>
            </div>
          </div>
        </div>
      </section>

      <ChannelSelectorCards
        screenState={screenState}
        onSelectChannel={handleSelectChannel}
        selectedFilter={selectedFilter}
        onFilterChange={setSelectedFilter}
        onOpenBotQuickCheck={handleOpenTipCheck}
        onRetry={handleRetry}
        hideInlineDisclaimer={true}
      />
    </div>
  );
}
