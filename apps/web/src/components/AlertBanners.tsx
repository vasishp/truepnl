"use client";

import React from "react";
import { Activity, AlertTriangle, FileWarning, Lock, ShieldAlert } from "lucide-react";
import type { ForensicScorecard5Badges, UnparsedMediaTelemetry } from "@truepnl/contracts";
import { formatIstDateTime, formatUnsignedPct } from "../lib/formatters";

export interface AlertBannersProps {
  readonly forensicBadges: ForensicScorecard5Badges;
  readonly unparsedMedia: UnparsedMediaTelemetry;
  readonly embargoedOpenTradesCount: number;
  readonly embargoUntilIst?: string;
  readonly hasStreamGapWarning: boolean;
  readonly disputedTradesCount?: number;
}

export function AlertBanners({
  forensicBadges,
  unparsedMedia,
  embargoedOpenTradesCount,
  embargoUntilIst,
  hasStreamGapWarning,
  disputedTradesCount = 0,
}: AlertBannersProps): React.JSX.Element | null {
  const scamBadge = forensicBadges.badge_5_scam_and_sebi;
  const hasScamOrImpersonation =
    scamBadge.malicious_apk_count > 0 ||
    scamBadge.non_valid_upi_count > 0 ||
    scamBadge.sebi_status === "SEBI_IMPERSONATION_MISMATCH";

  const hasElevatedMedia = unparsedMedia.unparsed_media_call_rate_pct > 10;
  const hasEmbargo = embargoedOpenTradesCount > 0;

  if (
    !hasScamOrImpersonation &&
    !hasEmbargo &&
    !hasElevatedMedia &&
    !hasStreamGapWarning &&
    disputedTradesCount === 0
  ) {
    return null;
  }

  const scamReasons: string[] = [];
  if (scamBadge.sebi_status === "SEBI_IMPERSONATION_MISMATCH") {
    const idNote = scamBadge.claimed_sebi_id ? ` (${scamBadge.claimed_sebi_id})` : "";
    scamReasons.push(
      `Channel bio cites a SEBI registration number${idNote} that does not match this channel entity in the verified SEBI directory.`,
    );
  }
  if (scamBadge.malicious_apk_count > 0) {
    scamReasons.push(
      `${scamBadge.malicious_apk_count} sideloaded Android .apk binary attachment(s) detected in archived posts.`,
    );
  }
  if (scamBadge.non_valid_upi_count > 0) {
    const handles =
      scamBadge.detected_upi_handles.length > 0
        ? ` (${scamBadge.detected_upi_handles.join(", ")})`
        : "";
    scamReasons.push(
      `${scamBadge.non_valid_upi_count} non-@valid personal or unverified UPI collection handle(s) detected${handles}. SEBI-registered intermediaries collect fees only via @valid bank handles.`,
    );
  }

  return (
    <section
      aria-label="Channel forensic and regulatory alerts"
      data-testid="alert-banners-stack"
      className="flex flex-col gap-3"
    >
      {hasScamOrImpersonation && (
        <div
          role="alert"
          data-testid="alert-banner-scam"
          className="rounded-lg border border-severity-critical-border bg-severity-critical-bg p-4 text-severity-critical-ink"
        >
          <div className="flex items-start gap-3">
            <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
            <div className="min-w-0 flex-1 space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-xs font-bold uppercase tracking-wider">
                  [CRITICAL]
                </span>
                <h2 className="text-sm font-semibold">
                  SCAM_BAIT_ALERT: Unverified UPI, APK Binary, or SEBI Registry Mismatch
                </h2>
              </div>
              <p className="text-sm leading-relaxed">{scamReasons.join(" ")}</p>
            </div>
          </div>
        </div>
      )}

      {hasEmbargo && (
        <div
          role="status"
          aria-live="polite"
          data-testid="alert-banner-embargo"
          className="rounded-lg border border-severity-embargo-border bg-severity-embargo-bg p-4 text-severity-embargo-ink"
        >
          <div className="flex items-start gap-3">
            <Lock className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
            <div className="min-w-0 flex-1 space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-xs font-bold uppercase tracking-wider">
                  [15:45 IST EMBARGO]
                </span>
                <h2 className="text-sm font-semibold tabular-nums">
                  {embargoedOpenTradesCount} Active Intraday Call(s) Redacted Until Post-Market Close
                </h2>
              </div>
              <p className="text-sm leading-relaxed tabular-nums">
                Same-day option strikes, entry levels, targets, stop-losses, and live LTP ticks
                remain masked until{" "}
                {embargoUntilIst ? formatIstDateTime(embargoUntilIst) : "15:45 IST"} under SEBI
                research distribution rules. Historical settled trades remain visible below.
              </p>
            </div>
          </div>
        </div>
      )}

      {hasElevatedMedia && (
        <div
          role="status"
          aria-live="polite"
          data-testid="alert-banner-unparsed-media"
          className="rounded-lg border border-severity-warning-border bg-severity-warning-bg p-4 text-severity-warning-ink"
        >
          <div className="flex items-start gap-3">
            <FileWarning className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
            <div className="min-w-0 flex-1 space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-xs font-bold uppercase tracking-wider">
                  [WARNING]
                </span>
                <h2 className="text-sm font-semibold tabular-nums">
                  Unparsed Media Call Rate:{" "}
                  {formatUnsignedPct(unparsedMedia.unparsed_media_call_rate_pct, 1)}
                </h2>
              </div>
              <p className="text-sm leading-relaxed tabular-nums">
                Recorded {unparsedMedia.unparsed_photo_count} image screenshot(s),{" "}
                {unparsedMedia.unparsed_voice_or_video_note_count} voice or video note(s), and{" "}
                {unparsedMedia.open_trade_celebration_sticker_count} open-trade sticker(s) alongside{" "}
                {unparsedMedia.executable_text_signal_count} auditable text call(s). Screenshot and
                audio posts cannot be paper-traded deterministically in text-only mode.
              </p>
            </div>
          </div>
        </div>
      )}

      {hasStreamGapWarning && (
        <div
          role="status"
          aria-live="polite"
          data-testid="alert-banner-stream-gap"
          className="rounded-lg border border-severity-warning-border bg-severity-warning-bg p-4 text-severity-warning-ink"
        >
          <div className="flex items-start gap-3">
            <Activity className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
            <div className="min-w-0 flex-1 space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-xs font-bold uppercase tracking-wider">
                  [WARNING]
                </span>
                <h2 className="text-sm font-semibold">
                  MTProto Stream Gap Boundary Recorded in Chain
                </h2>
              </div>
              <p className="text-sm leading-relaxed">
                At least one sequence gap was detected and recovered via backfill. Any message
                edited while disconnected is flagged in the verification tier rather than credited
                as live-stream witnessed.
              </p>
            </div>
          </div>
        </div>
      )}

      {disputedTradesCount > 0 && (
        <div
          role="status"
          aria-live="polite"
          data-testid="alert-banner-dispute"
          className="rounded-lg border border-severity-neutral-border bg-severity-neutral-bg p-4 text-severity-neutral-ink"
        >
          <div className="flex items-start gap-3">
            <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
            <div className="min-w-0 flex-1 space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-xs font-bold uppercase tracking-wider">
                  [PARTIAL OR QUARANTINED]
                </span>
                <h2 className="text-sm font-semibold tabular-nums">
                  {disputedTradesCount} Settled Call(s) Carry Parse Dispute Notes
                </h2>
              </div>
              <p className="text-sm leading-relaxed">
                Non-destructive dispute annotations are preserved alongside the immutable v0 paper
                trade ledger. Inspect individual proof drawers for event notes.
              </p>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
