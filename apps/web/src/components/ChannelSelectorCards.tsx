"use client";

import React, { useState } from "react";
import {
  AlertTriangle,
  ChevronDown,
  Lock,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import type { ChannelId, ChannelSummaryCard } from "@truepnl/contracts";
import { assertNeverUiState, type UiScreenState } from "../../tokens/ui-states";
import { formatInr, formatSignedInr, formatUnsignedPct } from "../lib/formatters";
import { STATUTORY_DISCLAIMER_TEXT } from "../lib/bns356-copy";

export type ChannelSebiFilter =
  | "ALL"
  | "SEBI_REGISTERED_RA"
  | "UNREGISTERED_OR_ALERT";

export interface ChannelSelectorCardsProps {
  readonly screenState: UiScreenState<readonly ChannelSummaryCard[]>;
  readonly onSelectChannel: (channelId: ChannelId) => void;
  readonly selectedFilter?: ChannelSebiFilter;
  readonly onFilterChange?: (nextFilter: ChannelSebiFilter) => void;
  readonly onOpenBotQuickCheck?: () => void;
  readonly onRetry?: () => void;
  readonly hideInlineDisclaimer?: boolean;
}

function filterChannels(
  channels: readonly ChannelSummaryCard[],
  filter: ChannelSebiFilter,
): readonly ChannelSummaryCard[] {
  switch (filter) {
    case "ALL":
      return channels;
    case "SEBI_REGISTERED_RA":
      return channels.filter((c) => c.sebi_status === "REGISTRY_MATCH");
    case "UNREGISTERED_OR_ALERT":
      return channels.filter((c) => c.sebi_status !== "REGISTRY_MATCH");
    default: {
      const _exhaustive: never = filter;
      return _exhaustive;
    }
  }
}

function deriveMonogram(title: string): string {
  const words = title
    .trim()
    .split(/\s+/)
    .filter((w) => w.length > 0);
  if (words.length >= 2) {
    return `${words[0]?.[0] ?? "T"}${words[1]?.[0] ?? "P"}`.toUpperCase();
  }
  return (title.trim().slice(0, 2) || "TP").toUpperCase();
}

function getPrimaryStatusPill(card: ChannelSummaryCard): {
  readonly label: string;
  readonly classes: string;
  readonly isVerified: boolean;
} {
  if (card.sebi_status === "REGISTRY_MATCH") {
    return {
      label: "SEBI Verified",
      classes: "border-severity-verified-border bg-severity-verified-bg text-severity-verified-ink",
      isVerified: true,
    };
  }
  if (card.sebi_status === "SEBI_IMPERSONATION_MISMATCH") {
    return {
      label: "Unverified SEBI ID",
      classes: "border-severity-critical-border bg-severity-critical-bg text-severity-critical-ink",
      isVerified: false,
    };
  }
  if (card.has_scam_alert) {
    return {
      label: "APK & UPI Alert",
      classes: "border-severity-critical-border bg-severity-critical-bg text-severity-critical-ink",
      isVerified: false,
    };
  }
  return {
    label: "Unregistered",
    classes: "border-severity-warning-border bg-severity-warning-bg text-severity-warning-ink",
    isVerified: false,
  };
}

function getSecondaryTag(card: ChannelSummaryCard): {
  readonly label: string;
  readonly classes: string;
  readonly isLock: boolean;
} | null {
  if (card.embargoed_open_trades_count > 0) {
    const count = card.embargoed_open_trades_count;
    return {
      label: `${count} open ${count === 1 ? "call" : "calls"} hidden`,
      classes: "border-severity-embargo-border bg-severity-embargo-bg text-severity-embargo-ink",
      isLock: true,
    };
  }
  if (card.unparsed_media_call_rate_pct > 20) {
    return {
      label: `${formatUnsignedPct(card.unparsed_media_call_rate_pct, 0)} image/voice posts`,
      classes: "border-severity-warning-border bg-severity-warning-bg text-severity-warning-ink",
      isLock: false,
    };
  }
  return null;
}

function renderOutcomeCell(label: string, endingInr: number | null): React.JSX.Element {
  if (endingInr === null) {
    return (
      <div className="rounded-lg border border-hairline bg-surface p-2.5">
        <span className="block text-[11px] font-medium text-ink-muted">{label}</span>
        <span className="mt-1 block text-xs font-medium text-ink-muted">0 trades yet</span>
      </div>
    );
  }

  const delta = endingInr - 100000;
  const colorClass =
    endingInr >= 100000 ? "text-severity-verified-ink" : "text-severity-critical-ink";

  return (
    <div className="rounded-lg border border-hairline bg-surface p-2.5">
      <span className="block text-[11px] font-medium text-ink-muted">{label}</span>
      <span className={`mt-0.5 block text-sm font-extrabold tabular-nums ${colorClass}`}>
        {formatInr(endingInr)}
      </span>
      <span className={`block font-mono text-[11px] font-semibold tabular-nums ${colorClass}`}>
        {formatSignedInr(delta)}
      </span>
    </div>
  );
}

export function ChannelSelectorCards({
  screenState,
  onSelectChannel,
  selectedFilter,
  onFilterChange,
  onOpenBotQuickCheck,
  onRetry,
  hideInlineDisclaimer = false,
}: ChannelSelectorCardsProps): React.JSX.Element {
  const [internalFilter, setInternalFilter] = useState<ChannelSebiFilter>("ALL");
  const [methodologyOpen, setMethodologyOpen] = useState<boolean>(false);

  const activeFilter = selectedFilter ?? internalFilter;
  const handleFilterClick = (next: ChannelSebiFilter): void => {
    setInternalFilter(next);
    onFilterChange?.(next);
  };

  const renderStateContent = (): React.JSX.Element => {
    switch (screenState.kind) {
      case "loading":
        return (
          <div
            role="status"
            aria-live="polite"
            data-testid="channels-state-loading"
            className="grid grid-cols-1 gap-4 md:grid-cols-2"
          >
            {[0, 1, 2, 3].map((idx) => (
              <div
                key={idx}
                className="min-h-[224px] animate-pulse rounded-xl border border-hairline bg-surface p-5"
              >
                <div className="flex items-center gap-3">
                  <div className="h-10 w-10 rounded-full bg-subtle" />
                  <div className="space-y-2">
                    <div className="h-4 w-40 rounded bg-subtle" />
                    <div className="h-3 w-24 rounded bg-subtle" />
                  </div>
                </div>
                <div className="mt-4 grid grid-cols-3 gap-2">
                  <div className="h-16 rounded-lg bg-subtle" />
                  <div className="h-16 rounded-lg bg-subtle" />
                  <div className="h-16 rounded-lg bg-subtle" />
                </div>
                <div className="mt-4 h-12 w-full rounded-lg bg-subtle" />
              </div>
            ))}
          </div>
        );

      case "error":
        return (
          <div
            role="alert"
            data-testid="channels-state-error"
            className="rounded-xl border border-severity-critical-border bg-severity-critical-bg p-5 text-severity-critical-ink"
          >
            <div className="flex items-start gap-3">
              <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
              <div className="space-y-3">
                <div className="space-y-1">
                  <h3 className="text-base font-bold">Could not load channels</h3>
                  <p className="text-sm">{screenState.message}</p>
                </div>
                {onRetry && (
                  <button
                    type="button"
                    onClick={onRetry}
                    data-testid="channels-retry-btn"
                    className="min-h-tap min-w-tap inline-flex items-center gap-2 rounded-lg border border-severity-critical-ink bg-surface px-4 py-2.5 text-sm font-semibold text-severity-critical-ink hover:bg-subtle"
                  >
                    <RefreshCw className="h-4 w-4" aria-hidden="true" />
                    <span>Try Again</span>
                  </button>
                )}
              </div>
            </div>
          </div>
        );

      case "empty":
        return (
          <div
            role="status"
            aria-live="polite"
            data-testid="channels-state-empty"
            className="rounded-xl border border-hairline bg-surface p-6 text-ink-primary"
          >
            <h3 className="text-base font-bold">No channels tracked yet</h3>
            <p className="mt-1 text-sm text-ink-secondary">
              {screenState.message ??
                "Connect a Telegram channel or paste a single tip to see what ₹1,00,000 became."}
            </p>
            <div className="mt-4 flex flex-wrap gap-3">
              {onOpenBotQuickCheck && (
                <button
                  type="button"
                  onClick={onOpenBotQuickCheck}
                  className="min-h-tap min-w-tap inline-flex items-center gap-2 rounded-lg bg-ink-primary px-4 py-2.5 text-sm font-semibold text-surface"
                >
                  <span>Check a Single Tip →</span>
                </button>
              )}
              {onRetry && (
                <button
                  type="button"
                  onClick={onRetry}
                  className="min-h-tap min-w-tap inline-flex items-center gap-2 rounded-lg border border-hairline bg-subtle px-4 py-2.5 text-sm font-semibold text-ink-primary"
                >
                  <RefreshCw className="h-4 w-4" aria-hidden="true" />
                  <span>Reload Channels</span>
                </button>
              )}
            </div>
          </div>
        );

      case "stale_or_embargoed":
      case "disputed_or_partial":
      case "populated": {
        const rawList = screenState.data ?? [];
        const visibleList = filterChannels(rawList, activeFilter);

        return (
          <div data-testid={`channels-state-${screenState.kind}`} className="space-y-4">
            {visibleList.length === 0 ? (
              <div className="rounded-xl border border-hairline bg-surface p-6 text-sm text-ink-secondary">
                No channels match this filter. Switch to All Channels to view every tracked channel.
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                {visibleList.map((card) => {
                  const statusPill = getPrimaryStatusPill(card);
                  const secondaryTag = getSecondaryTag(card);
                  const monogram = deriveMonogram(card.title);
                  const tradeCountLabel =
                    card.settled_signals_count === 1
                      ? "1 paper trade"
                      : `${card.settled_signals_count} paper trades`;

                  return (
                    <article
                      key={card.channel_id}
                      data-testid={`channel-card-${card.channel_id}`}
                      className="flex flex-col justify-between rounded-xl border border-hairline bg-surface p-5 shadow-sm transition-shadow hover:shadow-md"
                    >
                      <div className="space-y-4">
                        <div className="flex items-start justify-between gap-3">
                          <div className="flex min-w-0 items-center gap-3">
                            <span
                              aria-hidden="true"
                              className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-full border border-hairline bg-subtle text-xs font-extrabold tracking-tight text-ink-primary"
                            >
                              {monogram}
                            </span>
                            <div className="min-w-0">
                              <h3 className="truncate text-base font-bold tracking-tight text-ink-primary sm:text-lg">
                                {card.title}
                              </h3>
                              <p className="truncate text-xs text-ink-muted">
                                {card.handle ?? "Private Telegram channel"}
                              </p>
                            </div>
                          </div>

                          <div className="flex shrink-0 flex-col items-end gap-1">
                            <span
                              className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${statusPill.classes}`}
                            >
                              {statusPill.isVerified ? (
                                <ShieldCheck className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                              ) : (
                                <ShieldAlert className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                              )}
                              <span>{statusPill.label}</span>
                            </span>

                            {secondaryTag !== null && (
                              <span
                                className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium tabular-nums ${secondaryTag.classes}`}
                              >
                                {secondaryTag.isLock && (
                                  <Lock className="h-3 w-3 shrink-0" aria-hidden="true" />
                                )}
                                <span>{secondaryTag.label}</span>
                              </span>
                            )}
                          </div>
                        </div>

                        <div className="rounded-xl border border-hairline bg-subtle p-2.5">
                          <p className="mb-2 px-0.5 text-[11px] font-semibold text-ink-secondary">
                            90-day outcome on ₹1,00,000
                          </p>
                          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                            {renderOutcomeCell("Channel Claim", card.summary_90d_claimed_inr)}
                            {renderOutcomeCell("Actual (60s)", card.summary_90d_realistic_60s_inr)}
                            {renderOutcomeCell("3:15 PM Hold", card.summary_90d_forgot_1515_inr)}
                          </div>
                        </div>
                      </div>

                      <div className="mt-4 flex items-center justify-between gap-3 border-t border-subtle pt-3">
                        <span className="text-xs font-medium text-ink-muted tabular-nums">
                          {tradeCountLabel}
                        </span>
                        <button
                          type="button"
                          onClick={() => onSelectChannel(card.channel_id)}
                          data-testid={`open-audit-${card.channel_id}`}
                          className="min-h-tap min-w-tap inline-flex items-center justify-center rounded-lg bg-ink-primary px-4 py-2.5 text-sm font-semibold text-surface transition-opacity hover:opacity-90"
                        >
                          View Track Record →
                        </button>
                      </div>
                    </article>
                  );
                })}
              </div>
            )}
          </div>
        );
      }

      default:
        return assertNeverUiState(screenState);
    }
  };

  return (
    <section aria-labelledby="channel-selector-heading" className="space-y-4">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <h2 id="channel-selector-heading" className="text-lg font-bold text-ink-primary">
            Tracked Telegram Channels
          </h2>
          <p className="text-xs text-ink-muted">
            Sorted by connection status, never ranked by return.
          </p>
        </div>

        <div
          role="group"
          aria-label="Filter channels by SEBI verification status"
          className="flex flex-wrap gap-2"
        >
          {(
            [
              { id: "ALL", label: "All Channels" },
              { id: "SEBI_REGISTERED_RA", label: "SEBI Verified" },
              { id: "UNREGISTERED_OR_ALERT", label: "Unregistered / Alerts" },
            ] as const
          ).map((pill) => {
            const active = activeFilter === pill.id;
            return (
              <button
                key={pill.id}
                type="button"
                aria-pressed={active}
                data-testid={`sebi-filter-${pill.id}`}
                onClick={() => handleFilterClick(pill.id)}
                className={`min-h-tap min-w-tap rounded-lg border px-3.5 py-2 text-xs font-semibold transition-colors ${
                  active
                    ? "border-ink-primary bg-ink-primary text-surface"
                    : "border-hairline bg-surface text-ink-secondary hover:bg-subtle"
                }`}
              >
                {pill.label}
              </button>
            );
          })}
        </div>
      </div>

      {renderStateContent()}

      <div className="rounded-xl border border-hairline bg-surface">
        <button
          type="button"
          aria-expanded={methodologyOpen}
          data-testid="methodology-accordion-toggle"
          onClick={() => setMethodologyOpen((prev) => !prev)}
          className="min-h-tap min-w-tap flex w-full items-center justify-between px-5 py-3.5 text-left text-sm font-semibold text-ink-primary"
        >
          <span>How paper-trading works</span>
          <ChevronDown
            aria-hidden="true"
            className={`h-4 w-4 shrink-0 text-ink-muted transition-transform ${
              methodologyOpen ? "rotate-180" : ""
            }`}
          />
        </button>
        {methodologyOpen && (
          <ul className="list-disc space-y-1.5 border-t border-hairline py-3.5 pl-9 pr-5 text-xs leading-relaxed text-ink-secondary">
            <li>
              <strong>Channel Claim:</strong> Assumes instant entry at the quoted price with ₹0
              brokerage or taxes.
            </li>
            <li>
              <strong>Actual (60s):</strong> Buys on real NSE or BSE candles 60 seconds after the
              message and subtracts brokerage, STT, stamp duty, GST, and spread slippage.
            </li>
            <li>
              <strong>3:15 PM Hold:</strong> Enters 60 seconds after the tip and holds till 3:15 PM
              auto-exit or option expiry when you miss fast chat updates.
            </li>
          </ul>
        )}
      </div>

      {!hideInlineDisclaimer && (
        <footer className="rounded-lg border border-hairline bg-subtle p-4 text-xs leading-relaxed text-ink-muted">
          {STATUTORY_DISCLAIMER_TEXT}
        </footer>
      )}
    </section>
  );
}
