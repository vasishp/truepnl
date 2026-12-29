"use client";

import React from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Hash,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Terminal,
  Unlink,
} from "lucide-react";
import type {
  ChannelAuditApiResponse,
  ChannelId,
  SebiStatus,
  UnlinkChannelResponse,
} from "@truepnl/contracts";
import { UI_STATE_DESCRIPTORS, type UiStateKind } from "../../../../tokens/ui-states";
import { formatSebiStatusBadge } from "../../../lib/bns356-copy";
import { formatIstDateTime, shortenSha256 } from "../../../lib/formatters";
import { buildHrefWithClock } from "../../_shell/url-params";

export function ChannelAuditLoadingSkeleton(): React.JSX.Element {
  return (
    <div
      role="status"
      aria-live="polite"
      data-testid="audit-state-loading"
      className="space-y-6"
    >
      <div className="min-h-[124px] animate-pulse rounded-xl border border-hairline bg-surface p-5">
        <div className="h-4 w-44 rounded bg-subtle" />
        <div className="mt-3 h-7 w-72 rounded bg-subtle" />
        <div className="mt-3 flex flex-wrap gap-2">
          <div className="h-6 w-36 rounded bg-subtle" />
          <div className="h-6 w-40 rounded bg-subtle" />
        </div>
      </div>

      <div className="min-h-[380px] animate-pulse rounded-xl border border-hairline bg-surface p-6">
        <div className="h-6 w-64 rounded bg-subtle" />
        <div className="mt-6 grid grid-cols-1 gap-4 md:grid-cols-3">
          <div className="h-32 rounded-xl bg-subtle" />
          <div className="h-32 rounded-xl bg-subtle" />
          <div className="h-32 rounded-xl bg-subtle" />
        </div>
        <div className="mt-6 h-24 rounded-xl bg-subtle" />
      </div>

      <div className="min-h-[320px] animate-pulse rounded-xl border border-hairline bg-surface p-6" />

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
        {[0, 1, 2, 3, 4].map((idx) => (
          <div
            key={idx}
            className="min-h-[156px] animate-pulse rounded-lg border border-hairline bg-surface p-4"
          />
        ))}
      </div>
    </div>
  );
}

function getScreenBadgeClasses(kind: UiStateKind): string {
  switch (kind) {
    case "populated":
      return "border-severity-verified-border bg-severity-verified-bg text-severity-verified-ink";
    case "stale_or_embargoed":
      return "border-severity-embargo-border bg-severity-embargo-bg text-severity-embargo-ink";
    case "disputed_or_partial":
      return "border-severity-warning-border bg-severity-warning-bg text-severity-warning-ink";
    case "error":
      return "border-severity-critical-border bg-severity-critical-bg text-severity-critical-ink";
    case "loading":
    case "empty":
      return "border-severity-neutral-border bg-severity-neutral-bg text-severity-neutral-ink";
    default: {
      const _exhaustive: never = kind;
      return _exhaustive;
    }
  }
}

export interface ChannelAuditHeaderProps {
  readonly channelId: ChannelId;
  readonly title: string;
  readonly handle: string | null;
  readonly sebiStatus: SebiStatus;
  readonly claimedSebiId?: string | null;
  readonly screenStateKind: UiStateKind;
  readonly latestChainHeadSha256: string;
  readonly wormMerkleRootSha256?: string;
  readonly isUserLinked: boolean;
  readonly isUnlinking: boolean;
  readonly unlinkResult: UnlinkChannelResponse | null;
  readonly onUnlinkChannel: () => void;
  readonly evalClockIst: string;
}

export function ChannelAuditHeader({
  channelId,
  title,
  handle,
  sebiStatus,
  claimedSebiId,
  screenStateKind,
  latestChainHeadSha256,
  wormMerkleRootSha256,
  isUserLinked,
  isUnlinking,
  unlinkResult,
  onUnlinkChannel,
  evalClockIst,
}: ChannelAuditHeaderProps): React.JSX.Element {
  const sebi = formatSebiStatusBadge(sebiStatus, claimedSebiId);
  const stateDescriptor = UI_STATE_DESCRIPTORS[screenStateKind];

  return (
    <header
      data-testid="channel-audit-header"
      className="space-y-4 rounded-xl border border-hairline bg-surface p-4 shadow-sm sm:p-6"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Link
          href={buildHrefWithClock("/", evalClockIst)}
          data-testid="back-to-channels-link"
          className="min-h-tap min-w-tap inline-flex items-center gap-1.5 rounded-lg border border-hairline bg-subtle px-3.5 py-2 text-xs font-semibold text-ink-primary hover:bg-surface"
        >
          <ArrowLeft className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>All Audited Channels</span>
        </Link>

        <div className="flex flex-wrap items-center gap-2">
          <span
            data-testid="audit-screen-state-badge"
            className={`inline-flex items-center rounded border px-2.5 py-1 font-mono text-xs font-bold ${getScreenBadgeClasses(screenStateKind)}`}
          >
            {stateDescriptor.badgeLabel}
          </span>

          {isUserLinked && unlinkResult === null && (
            <button
              type="button"
              disabled={isUnlinking}
              data-testid="header-unlink-channel-btn"
              onClick={onUnlinkChannel}
              className="min-h-tap min-w-tap inline-flex items-center gap-1.5 rounded-lg border border-severity-critical-border bg-severity-critical-bg px-3.5 py-2 text-xs font-semibold text-severity-critical-ink disabled:opacity-60"
            >
              <Unlink className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span>{isUnlinking ? "Unlinking..." : "Unlink Channel"}</span>
            </button>
          )}
        </div>
      </div>

      <div className="space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="text-xl font-extrabold tracking-tight text-ink-primary sm:text-2xl">
            {title}
          </h1>
          <span className="rounded border border-hairline bg-subtle px-2 py-0.5 font-mono text-xs text-ink-secondary">
            {channelId}
          </span>
          {handle && (
            <span className="font-mono text-xs text-ink-muted">{handle}</span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2 pt-1">
          <span
            data-testid="header-sebi-badge"
            className={`inline-flex items-center gap-1.5 rounded border px-2.5 py-1 font-mono text-xs font-bold ${
              sebi.tone === "verified"
                ? "border-severity-verified-border bg-severity-verified-bg text-severity-verified-ink"
                : sebi.tone === "critical"
                  ? "border-severity-critical-border bg-severity-critical-bg text-severity-critical-ink"
                  : "border-severity-warning-border bg-severity-warning-bg text-severity-warning-ink"
            }`}
          >
            {sebi.tone === "verified" ? (
              <ShieldCheck className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            ) : (
              <ShieldAlert className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            )}
            <span>
              {sebi.bracketTag} {sebi.label}
            </span>
          </span>

          <span
            title={latestChainHeadSha256}
            data-testid="header-chain-head-pill"
            className="inline-flex items-center gap-1 rounded border border-hairline bg-subtle px-2.5 py-1 font-mono text-xs text-ink-secondary"
          >
            <Hash className="h-3.5 w-3.5 shrink-0 text-ink-muted" aria-hidden="true" />
            <span>Chain Head: {shortenSha256(latestChainHeadSha256)}</span>
          </span>

          {wormMerkleRootSha256 !== undefined && (
            <span
              title={wormMerkleRootSha256}
              data-testid="header-merkle-root-pill"
              className="inline-flex items-center gap-1 rounded border border-hairline bg-subtle px-2.5 py-1 font-mono text-xs text-ink-secondary"
            >
              <ShieldCheck className="h-3.5 w-3.5 shrink-0 text-severity-verified-ink" aria-hidden="true" />
              <span>WORM Merkle: {shortenSha256(wormMerkleRootSha256)}</span>
            </span>
          )}
        </div>
      </div>

      {unlinkResult !== null && (
        <div
          role="status"
          aria-live="polite"
          data-testid="header-unlink-banner"
          className="flex items-start gap-2.5 rounded-lg border border-severity-verified-border bg-severity-verified-bg p-3.5 text-xs text-severity-verified-ink"
        >
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <div className="space-y-0.5">
            <p className="font-bold">
              [UNLINKED] Scoped MTProto device session logged out and encryption key destroyed.
            </p>
            <p className="font-mono text-[11px]">
              mtproto_logged_out={String(unlinkResult.mtproto_logged_out)} | dek_destroyed=
              {String(unlinkResult.dek_destroyed)} | channel_chain_preserved=
              {String(unlinkResult.channel_chain_preserved)}
            </p>
          </div>
        </div>
      )}
    </header>
  );
}

export function ChannelAuditEmptyState({
  emptyAudit,
  evalClockIst,
}: {
  readonly emptyAudit: Extract<ChannelAuditApiResponse, { status: "EMPTY_CHANNEL" }>;
  readonly evalClockIst: string;
}): React.JSX.Element {
  const demoLinks = [
    { id: "tg_1987654321", label: "Inspect Nifty Jackpot King VIP" },
    { id: "tg_1845120987", label: "Inspect Alpha Quant Index Desk (RA)" },
    { id: "tg_1770043210", label: "Inspect Institutional QIB Block Pool" },
  ] as const;

  return (
    <section
      role="status"
      aria-live="polite"
      data-testid="audit-state-empty"
      className="space-y-4 rounded-xl border border-hairline bg-surface p-6 shadow-sm"
    >
      <div className="space-y-1">
        <p className="font-mono text-xs font-bold text-ink-muted">
          {UI_STATE_DESCRIPTORS.empty.badgeLabel}
        </p>
        <h2 className="text-lg font-bold text-ink-primary">
          {UI_STATE_DESCRIPTORS.empty.defaultHeadline}
        </h2>
        <p className="text-sm text-ink-secondary">
          Archive verified {emptyAudit.message_events_count} metadata event(s) through{" "}
          {formatIstDateTime(emptyAudit.last_ingested_at_ist)} with zero executable equity or F&amp;O
          signals posted yet.
        </p>
      </div>

      <div className="flex flex-wrap gap-3 pt-1">
        <Link
          href={buildHrefWithClock("/bot-check", evalClockIst)}
          data-testid="empty-cta-bot-check"
          className="min-h-tap min-w-tap inline-flex items-center gap-2 rounded-lg bg-ink-primary px-4 py-2.5 text-sm font-semibold text-surface"
        >
          <Terminal className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>Check a Single Tip (5s)</span>
        </Link>

        {demoLinks.map((demo) => (
          <Link
            key={demo.id}
            href={buildHrefWithClock(`/channels/${demo.id}`, evalClockIst)}
            data-testid={`empty-demo-link-${demo.id}`}
            className="min-h-tap min-w-tap inline-flex items-center gap-1.5 rounded-lg border border-hairline bg-subtle px-4 py-2.5 text-xs font-semibold text-ink-primary hover:bg-surface"
          >
            <span>{demo.label}</span>
            <ArrowRight className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          </Link>
        ))}
      </div>
    </section>
  );
}

export function ChannelAuditErrorState({
  errorCode,
  message,
  evalClockIst,
  onRetry,
}: {
  readonly errorCode: string;
  readonly message: string;
  readonly evalClockIst: string;
  readonly onRetry?: () => void;
}): React.JSX.Element {
  return (
    <section
      role="alert"
      data-testid="audit-state-error"
      className="space-y-4 rounded-xl border border-severity-critical-border bg-severity-critical-bg p-6 text-severity-critical-ink"
    >
      <div className="flex items-start gap-3">
        <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
        <div className="space-y-1">
          <p className="font-mono text-xs font-bold">
            {UI_STATE_DESCRIPTORS.error.badgeLabel} [{errorCode}]
          </p>
          <h1 className="text-lg font-bold">
            {UI_STATE_DESCRIPTORS.error.defaultHeadline}
          </h1>
          <p className="text-sm">{message}</p>
        </div>
      </div>

      <div className="flex flex-wrap gap-3">
        {onRetry && (
          <button
            type="button"
            data-testid="audit-retry-btn"
            onClick={onRetry}
            className="min-h-tap min-w-tap inline-flex items-center gap-2 rounded-lg border border-severity-critical-ink bg-surface px-4 py-2.5 text-sm font-semibold text-severity-critical-ink hover:bg-subtle"
          >
            <RefreshCw className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>Retry Audit Request</span>
          </button>
        )}

        <Link
          href={buildHrefWithClock("/", evalClockIst)}
          data-testid="error-back-to-channels-link"
          className="min-h-tap min-w-tap inline-flex items-center gap-2 rounded-lg bg-ink-primary px-4 py-2.5 text-sm font-semibold text-surface"
        >
          <ArrowLeft className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>Back to Channels</span>
        </Link>
      </div>
    </section>
  );
}
