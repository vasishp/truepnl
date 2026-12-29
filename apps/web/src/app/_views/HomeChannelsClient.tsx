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

  const handleOpenBotCheck = useCallback((): void => {
    router.push(buildHrefWithClock("/bot-check", evalClockIst));
  }, [evalClockIst, router]);

  const handleRetry = useCallback((): void => {
    setRetryNonce((prev) => prev + 1);
  }, []);

  return (
    <div className="space-y-8">
      <section
        aria-labelledby="home-hero-heading"
        data-testid="home-hero-section"
        className="rounded-2xl border border-hairline bg-surface p-5 shadow-sm sm:p-8"
      >
        <div className="max-w-4xl space-y-4">
          <p className="font-mono text-xs font-bold uppercase tracking-wider text-ink-muted">
            Append-Only SHA-256 Archive &amp; Standardized Paper-Trade Engine
          </p>

          <h1
            id="home-hero-heading"
            className="text-2xl font-extrabold tracking-tight text-ink-primary sm:text-4xl"
          >
            See What ₹1,00,000 Actually Became on Telegram Tip Channels
          </h1>

          <p className="text-sm leading-relaxed text-ink-secondary sm:text-base">
            TrueP&amp;L reconciles every archived Telegram message edit, deletion, and market candle
            across a 3-Line Reality comparison: <strong>Tipster Claimed</strong> at zero human
            delay, <strong>Realistic Follower t+60s</strong> net of NSE and BSE candle slippage plus
            brokerage, STT, stamp duty, and GST, and{" "}
            <strong>&quot;Took Tip &amp; Forgot&quot; 15:15 IST</strong> when retail followers miss
            fast chat exit alerts before auto-square-off or contract expiry.
          </p>

          <div className="grid grid-cols-1 gap-3 pt-1 sm:grid-cols-3">
            <div className="rounded-lg border border-dashed border-hairline bg-subtle p-3">
              <span className="font-mono text-[11px] font-bold uppercase text-ink-muted">
                Line 1: Tipster Claimed
              </span>
              <p className="mt-1 text-xs text-ink-secondary">
                Zero-latency entry and peak chat exit claims before taxes or spread friction.
              </p>
            </div>

            <div className="rounded-lg border border-severity-verified-border bg-severity-verified-bg p-3">
              <span className="font-mono text-[11px] font-bold uppercase text-severity-verified-ink">
                Line 2: Realistic Follower t+60s
              </span>
              <p className="mt-1 text-xs text-ink-secondary">
                1-minute human entry lag on exchange candles minus full statutory transaction fees.
              </p>
            </div>

            <div className="rounded-lg border border-severity-critical-border bg-severity-critical-bg p-3">
              <span className="font-mono text-[11px] font-bold uppercase text-severity-critical-ink">
                Line 3: &quot;Took Tip &amp; Forgot&quot; 15:15 IST
              </span>
              <p className="mt-1 text-xs text-ink-secondary">
                Enters at t+60s and holds passively until 15:15 IST square-off or 15:29 IST expiry.
              </p>
            </div>
          </div>

          <div className="flex flex-col gap-3 pt-2 sm:flex-row sm:flex-wrap">
            <Link
              href={buildHrefWithClock("/bot-check", evalClockIst)}
              data-testid="hero-cta-bot-check"
              className="min-h-tap min-w-tap inline-flex items-center justify-center gap-2 rounded-lg bg-ink-primary px-5 py-3 text-sm font-semibold text-surface transition-opacity hover:opacity-90"
            >
              <Terminal className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>Check a Single Tip (5s, No Login)</span>
            </Link>

            <button
              type="button"
              data-testid="hero-cta-link-qr"
              onClick={openQrModal}
              className="min-h-tap min-w-tap inline-flex items-center justify-center gap-2 rounded-lg border border-hairline bg-subtle px-5 py-3 text-sm font-semibold text-ink-primary transition-colors hover:bg-surface"
            >
              <QrCode className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>Link Selected Telegram Channel (QR)</span>
            </button>
          </div>
        </div>
      </section>

      <ChannelSelectorCards
        screenState={screenState}
        onSelectChannel={handleSelectChannel}
        selectedFilter={selectedFilter}
        onFilterChange={setSelectedFilter}
        onOpenBotQuickCheck={handleOpenBotCheck}
        onRetry={handleRetry}
        hideInlineDisclaimer={true}
      />
    </div>
  );
}
