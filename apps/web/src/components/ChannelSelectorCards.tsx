"use client";

import React, { useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  ChevronDown,
  FileWarning,
  Lock,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import type { ChannelId, ChannelSummaryCard } from "@truepnl/contracts";
import {
  UI_STATE_DESCRIPTORS,
  assertNeverUiState,
  type UiScreenState,
} from "../../tokens/ui-states";
import { formatInr, formatSignedInr, formatUnsignedPct } from "../lib/formatters";
import { STATUTORY_DISCLAIMER_TEXT, formatSebiStatusBadge } from "../lib/bns356-copy";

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

function renderDeltaLabel(endingInr: number | null): string {
  if (endingInr === null) {
    return "No settled history";
  }
  return `${formatInr(endingInr)} (${formatSignedInr(endingInr - 100000)})`;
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
            className="space-y-3"
          >
            <p className="text-xs font-mono uppercase tracking-wider text-ink-muted">
              {UI_STATE_DESCRIPTORS.loading.badgeLabel} {UI_STATE_DESCRIPTORS.loading.defaultHeadline}
            </p>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {[0, 1, 2, 3].map((idx) => (
                <div
                  key={idx}
                  className="min-h-[248px] animate-pulse rounded-xl border border-hairline bg-surface p-5"
                >
                  <div className="h-4 w-28 rounded bg-subtle" />
                  <div className="mt-3 h-6 w-3/4 rounded bg-subtle" />
                  <div className="mt-6 grid grid-cols-3 gap-2">
                    <div className="h-16 rounded bg-subtle" />
                    <div className="h-16 rounded bg-subtle" />
                    <div className="h-16 rounded bg-subtle" />
                  </div>
                  <div className="mt-5 h-12 w-full rounded bg-subtle" />
                </div>
              ))}
            </div>
          </div>
        );

      case "error":
        return (
          <div
            role="alert"
            data-testid="channels-state-error"
            className="rounded-xl border border-severity-critical-border bg-severity-critical-bg p-6 text-severity-critical-ink"
          >
            <div className="flex items-start gap-3">
              <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
              <div className="space-y-3">
                <div className="space-y-1">
                  <span className="font-mono text-xs font-bold">
                    {UI_STATE_DESCRIPTORS.error.badgeLabel}
                  </span>
                  <h3 className="text-base font-semibold">
                    {UI_STATE_DESCRIPTORS.error.defaultHeadline}
                  </h3>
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
                    <span>Retry Request</span>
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
            <span className="font-mono text-xs font-bold text-ink-muted">
              {UI_STATE_DESCRIPTORS.empty.badgeLabel}
            </span>
            <h3 className="mt-1 text-base font-semibold">
              {UI_STATE_DESCRIPTORS.empty.defaultHeadline}
            </h3>
            <p className="mt-1 text-sm text-ink-secondary">
              {screenState.message ?? UI_STATE_DESCRIPTORS.empty.defaultBody}
            </p>
            <div className="mt-4 flex flex-wrap gap-3">
              {onOpenBotQuickCheck && (
                <button
                  type="button"
                  onClick={onOpenBotQuickCheck}
                  className="min-h-tap min-w-tap inline-flex items-center gap-2 rounded-lg bg-ink-primary px-4 py-2.5 text-sm font-semibold text-surface"
                >
                  <span>Check a Single Tip</span>
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </button>
              )}
              {onRetry && (
                <button
                  type="button"
                  onClick={onRetry}
                  className="min-h-tap min-w-tap inline-flex items-center gap-2 rounded-lg border border-hairline bg-subtle px-4 py-2.5 text-sm font-semibold text-ink-primary"
                >
                  <RefreshCw className="h-4 w-4" aria-hidden="true" />
                  <span>Reload Demo Channels</span>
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
            {screenState.kind === "stale_or_embargoed" && (
              <div
                role="status"
                aria-live="polite"
                className="flex items-center gap-2.5 rounded-lg border border-severity-embargo-border bg-severity-embargo-bg px-4 py-3 text-xs font-medium text-severity-embargo-ink"
              >
                <Lock className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>
                  [15:45 IST EMBARGO] Active same-day option strikes remain redacted until{" "}
                  {screenState.embargoLiftsAtIst}. Historical 90-day settled audits are live below.
                </span>
              </div>
            )}

            {screenState.kind === "disputed_or_partial" && (
              <div
                role="status"
                aria-live="polite"
                className="flex items-center gap-2.5 rounded-lg border border-severity-warning-border bg-severity-warning-bg px-4 py-3 text-xs font-medium text-severity-warning-ink"
              >
                <FileWarning className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>[PARTIAL OR QUARANTINED] {screenState.reasons.join(" ")}</span>
              </div>
            )}

            {visibleList.length === 0 ? (
              <div className="rounded-xl border border-hairline bg-surface p-6 text-sm text-ink-secondary">
                Zero channels match the active SEBI filter. Switch to All Channels to view every
                archived feed.
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                {visibleList.map((card) => {
                  const sebi = formatSebiStatusBadge(card.sebi_status);
                  const realisticDelta =
                    card.summary_90d_realistic_60s_inr !== null
                      ? card.summary_90d_realistic_60s_inr - 100000
                      : null;

                  return (
                    <article
                      key={card.channel_id}
                      data-testid={`channel-card-${card.channel_id}`}
                      className="flex flex-col justify-between rounded-xl border border-hairline bg-surface p-5 shadow-sm transition-shadow hover:shadow-md"
                    >
                      <div className="space-y-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span
                            className={`inline-flex items-center gap-1.5 rounded border px-2.5 py-1 font-mono text-xs font-bold ${
                              sebi.tone === "verified"
                                ? "border-severity-verified-border bg-severity-verified-bg text-severity-verified-ink"
                                : sebi.tone === "critical"
                                  ? "border-severity-critical-border bg-severity-critical-bg text-severity-critical-ink"
                                  : "border-severity-warning-border bg-severity-warning-bg text-severity-warning-ink"
                            }`}
                          >
                            {sebi.tone === "verified" ? (
                              <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                            ) : (
                              <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
                            )}
                            <span>
                              {sebi.bracketTag} {sebi.label}
                            </span>
                          </span>

                          <span className="rounded border border-hairline bg-subtle px-2 py-0.5 font-mono text-[11px] font-medium text-ink-secondary">
                            {card.is_user_linked ? "QR Scoped VIP" : "Seeded Archive"}
                          </span>
                        </div>

                        <div>
                          <h3 className="text-lg font-bold tracking-tight text-ink-primary">
                            {card.title}
                          </h3>
                          <p className="font-mono text-xs text-ink-muted">
                            {card.handle ?? "Private Invite Channel"} ({card.channel_id})
                          </p>
                        </div>

                        <div className="flex flex-wrap gap-1.5">
                          {card.has_scam_alert && (
                            <span className="rounded border border-severity-critical-border bg-severity-critical-bg px-2 py-0.5 font-mono text-[11px] font-semibold text-severity-critical-ink">
                              [CRITICAL] APK / Unverified UPI Alert
                            </span>
                          )}
                          {card.embargoed_open_trades_count > 0 && (
                            <span className="rounded border border-severity-embargo-border bg-severity-embargo-bg px-2 py-0.5 font-mono text-[11px] font-semibold text-severity-embargo-ink tabular-nums">
                              [15:45 IST] {card.embargoed_open_trades_count} Embargoed Open
                            </span>
                          )}
                          {card.unparsed_media_call_rate_pct > 20 && (
                            <span className="rounded border border-severity-warning-border bg-severity-warning-bg px-2 py-0.5 font-mono text-[11px] font-semibold text-severity-warning-ink tabular-nums">
                              [WARNING] Media Rate{" "}
                              {formatUnsignedPct(card.unparsed_media_call_rate_pct, 0)}
                            </span>
                          )}
                        </div>

                        {card.settled_signals_count === 0 ? (
                          <div className="rounded-lg border border-hairline bg-subtle p-3.5 text-xs text-ink-secondary">
                            Zero executable trade signals recorded yet. Archive chain is active and
                            ready for incoming messages.
                          </div>
                        ) : (
                          <div className="grid grid-cols-1 gap-2 rounded-lg border border-hairline bg-subtle p-3 sm:grid-cols-3">
                            <div>
                              <span className="block text-[11px] font-medium text-ink-muted">
                                Claimed (t+0s)
                              </span>
                              <span className="block text-xs font-semibold text-ink-secondary tabular-nums">
                                {renderDeltaLabel(card.summary_90d_claimed_inr)}
                              </span>
                            </div>
                            <div>
                              <span className="block text-[11px] font-medium text-ink-muted">
                                Realistic (t+60s)
                              </span>
                              <span
                                className={`block text-xs font-bold tabular-nums ${
                                  realisticDelta !== null && realisticDelta >= 0
                                    ? "text-chart-realistic-pos"
                                    : "text-chart-realistic-neg"
                                }`}
                              >
                                {renderDeltaLabel(card.summary_90d_realistic_60s_inr)}
                              </span>
                            </div>
                            <div>
                              <span className="block text-[11px] font-medium text-ink-muted">
                                Forgot (15:15 IST)
                              </span>
                              <span className="block text-xs font-semibold text-chart-forgot tabular-nums">
                                {renderDeltaLabel(card.summary_90d_forgot_1515_inr)}
                              </span>
                            </div>
                          </div>
                        )}
                      </div>

                      <div className="mt-4 flex items-center justify-between gap-3 border-t border-subtle pt-3">
                        <span className="text-xs text-ink-muted tabular-nums">
                          {card.settled_signals_count} settled signal(s)
                        </span>
                        <button
                          type="button"
                          onClick={() => onSelectChannel(card.channel_id)}
                          data-testid={`open-audit-${card.channel_id}`}
                          className="min-h-tap min-w-tap inline-flex items-center gap-2 rounded-lg bg-ink-primary px-4 py-2.5 text-sm font-semibold text-surface transition-opacity hover:opacity-90"
                        >
                          <span>Inspect Forensic Audit</span>
                          <ArrowRight className="h-4 w-4" aria-hidden="true" />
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
    <section aria-labelledby="channel-selector-heading" className="space-y-5">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <h2 id="channel-selector-heading" className="text-lg font-bold text-ink-primary">
            Audited Telegram Channel Archives
          </h2>
          <p className="text-xs text-ink-muted">
            Ordered deterministically by link status and channel ID. Never ranked by return.
          </p>
        </div>

        <div
          role="group"
          aria-label="Filter channels by SEBI registry status"
          className="flex flex-wrap gap-2"
        >
          {(
            [
              { id: "ALL", label: "All" },
              { id: "SEBI_REGISTERED_RA", label: "SEBI Registered RA" },
              {
                id: "UNREGISTERED_OR_ALERT",
                label: "Unregistered / Impersonation Alert",
              },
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
          className="min-h-tap flex w-full items-center justify-between px-5 py-3.5 text-left text-sm font-semibold text-ink-primary"
        >
          <span>Paper-Trade Audit Methodology & SEBI 15:45 IST Embargo Rules</span>
          <ChevronDown
            aria-hidden="true"
            className={`h-4 w-4 shrink-0 text-ink-muted transition-transform ${
              methodologyOpen ? "rotate-180" : ""
            }`}
          />
        </button>
        {methodologyOpen && (
          <div className="space-y-2 border-t border-hairline px-5 py-4 text-xs leading-relaxed text-ink-secondary">
            <p>
              <strong>Line 1 (Tipster Claimed t+0s):</strong> Credits quoted entry and peak chat
              exit without human delay or statutory tax friction.
            </p>
            <p>
              <strong>Line 2 (Realistic Follower t+60s):</strong> Fills at actual NSE and BSE
              candles 60 seconds after the Telegram timestamp and deducts discount brokerage, STT,
              exchange turnover charges, SEBI fees, stamp duty, GST, and bid-ask slippage.
            </p>
            <p>
              <strong>Line 3 (&quot;Took Tip &amp; Forgot&quot; 15:15 IST / Expiry):</strong>{" "}
              Enters at t+60s and ignores fast chat exit alerts, holding until 15:15 IST intraday
              broker auto-square-off or 15:29 IST weekly/monthly contract expiry.
            </p>
          </div>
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
