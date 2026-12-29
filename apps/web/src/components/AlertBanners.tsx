"use client";

import React, { useState } from "react";
import {
  Activity,
  ChevronDown,
  FileText,
  FileWarning,
  Lock,
  ShieldAlert,
} from "lucide-react";
import type { ForensicScorecard5Badges, UnparsedMediaTelemetry } from "@truepnl/contracts";
import { formatIstTime12h, formatUnsignedPct } from "../lib/formatters";

export interface AlertBannersProps {
  readonly forensicBadges: ForensicScorecard5Badges;
  readonly unparsedMedia: UnparsedMediaTelemetry;
  readonly embargoedOpenTradesCount: number;
  readonly embargoUntilIst?: string;
  readonly hasStreamGapWarning: boolean;
  readonly disputedTradesCount?: number;
}

type ChipId = "scam-sebi" | "embargo" | "unparsed-media" | "stream-gap" | "dispute";

interface WarningChipItem {
  readonly id: ChipId;
  readonly testId: string;
  readonly label: string;
  readonly explanation: string;
  readonly pillClasses: string;
  readonly boxClasses: string;
  readonly icon: React.ComponentType<{ readonly className?: string; readonly "aria-hidden"?: boolean }>;
}

export function AlertBanners({
  forensicBadges,
  unparsedMedia,
  embargoedOpenTradesCount,
  embargoUntilIst,
  hasStreamGapWarning,
  disputedTradesCount = 0,
}: AlertBannersProps): React.JSX.Element | null {
  const [expandedId, setExpandedId] = useState<ChipId | null>(null);

  const scamBadge = forensicBadges.badge_5_scam_and_sebi;
  const hasScamOrImpersonation =
    scamBadge.malicious_apk_count > 0 ||
    scamBadge.non_valid_upi_count > 0 ||
    scamBadge.sebi_status === "SEBI_IMPERSONATION_MISMATCH";

  const hasElevatedMedia = unparsedMedia.unparsed_media_call_rate_pct > 10;
  const hasEmbargo = embargoedOpenTradesCount > 0;

  const chips: WarningChipItem[] = [];

  if (hasScamOrImpersonation) {
    const labelParts: string[] = [];
    if (scamBadge.sebi_status === "SEBI_IMPERSONATION_MISMATCH") {
      labelParts.push(
        scamBadge.claimed_sebi_id
          ? `Unverified SEBI ID (${scamBadge.claimed_sebi_id})`
          : "Unverified SEBI ID",
      );
    }
    if (scamBadge.non_valid_upi_count > 0) {
      labelParts.push("Personal UPI");
    }
    if (scamBadge.malicious_apk_count > 0 && labelParts.length < 2) {
      labelParts.push("APK File Alert");
    }

    const detailParts: string[] = [];
    if (scamBadge.sebi_status === "SEBI_IMPERSONATION_MISMATCH") {
      detailParts.push("the quoted SEBI number does not match this channel");
    }
    if (scamBadge.non_valid_upi_count > 0) {
      detailParts.push("payment posts use personal UPI IDs instead of verified @valid bank handles");
    }
    if (scamBadge.malicious_apk_count > 0) {
      detailParts.push(`${scamBadge.malicious_apk_count} sideloaded Android .apk file was posted`);
    }

    chips.push({
      id: "scam-sebi",
      testId: "banner-scam-sebi",
      label: labelParts.join(" & "),
      explanation: `Warning: ${detailParts.join(", and ")}.`,
      pillClasses:
        "border-severity-critical-border bg-severity-critical-bg text-severity-critical-ink",
      boxClasses:
        "border-severity-critical-border bg-severity-critical-bg text-severity-critical-ink",
      icon: ShieldAlert,
    });
  }

  if (hasElevatedMedia) {
    const pct = formatUnsignedPct(unparsedMedia.unparsed_media_call_rate_pct, 0);
    chips.push({
      id: "unparsed-media",
      testId: "banner-unparsed-media",
      label: `${pct} image/voice posts skipped`,
      explanation: `This channel posted ${unparsedMedia.unparsed_photo_count} screenshots and ${unparsedMedia.unparsed_voice_or_video_note_count} voice notes that cannot be paper-traded as clear text tips.`,
      pillClasses:
        "border-severity-warning-border bg-severity-warning-bg text-severity-warning-ink",
      boxClasses:
        "border-severity-warning-border bg-severity-warning-bg text-severity-warning-ink",
      icon: FileWarning,
    });
  }

  if (hasEmbargo) {
    const unlockTime = embargoUntilIst ? formatIstTime12h(embargoUntilIst) : "3:45 PM";
    const callWord = embargoedOpenTradesCount === 1 ? "live call" : "live calls";
    chips.push({
      id: "embargo",
      testId: "banner-embargo",
      label: `${embargoedOpenTradesCount} ${callWord} hidden till ${unlockTime}`,
      explanation: `Open same-day option strikes stay hidden until ${unlockTime} after market close per SEBI rules, while past closed trades are shown below.`,
      pillClasses:
        "border-severity-embargo-border bg-severity-embargo-bg text-severity-embargo-ink",
      boxClasses:
        "border-severity-embargo-border bg-severity-embargo-bg text-severity-embargo-ink",
      icon: Lock,
    });
  }

  if (hasStreamGapWarning) {
    chips.push({
      id: "stream-gap",
      testId: "banner-stream-gap",
      label: "Connection gap recovered",
      explanation:
        "A brief connection drop was filled from Telegram history, and any message edited while offline is marked separately.",
      pillClasses:
        "border-severity-warning-border bg-severity-warning-bg text-severity-warning-ink",
      boxClasses:
        "border-severity-warning-border bg-severity-warning-bg text-severity-warning-ink",
      icon: Activity,
    });
  }

  if (disputedTradesCount > 0) {
    const noteWord = disputedTradesCount === 1 ? "trade note" : "trade notes";
    chips.push({
      id: "dispute",
      testId: "banner-dispute",
      label: `${disputedTradesCount} ${noteWord} attached`,
      explanation:
        "One or more trades include a review note inside the Proof drawer while keeping the original paper-trade math unchanged.",
      pillClasses:
        "border-severity-neutral-border bg-severity-neutral-bg text-severity-neutral-ink",
      boxClasses:
        "border-severity-neutral-border bg-severity-neutral-bg text-severity-neutral-ink",
      icon: FileText,
    });
  }

  if (chips.length === 0) {
    return null;
  }

  const activeChip = chips.find((c) => c.id === expandedId) ?? null;

  return (
    <section
      aria-label="Channel alerts"
      data-testid="alert-banners-stack"
      className="space-y-2"
    >
      <div className="flex flex-wrap items-center gap-2">
        {chips.map((chip) => {
          const IconComp = chip.icon;
          const isOpen = activeChip?.id === chip.id;
          return (
            <button
              key={chip.id}
              type="button"
              aria-expanded={isOpen}
              data-testid={chip.testId}
              onClick={() => setExpandedId((prev) => (prev === chip.id ? null : chip.id))}
              className={`min-h-tap min-w-tap inline-flex items-center gap-1.5 rounded-full border px-3.5 py-2 text-left text-xs font-semibold transition-shadow hover:shadow-sm ${chip.pillClasses}`}
            >
              <IconComp className="h-3.5 w-3.5 shrink-0" aria-hidden={true} />
              <span className="tabular-nums">{chip.label}</span>
              <ChevronDown
                aria-hidden="true"
                className={`h-3.5 w-3.5 shrink-0 transition-transform ${
                  isOpen ? "rotate-180" : ""
                }`}
              />
            </button>
          );
        })}
      </div>

      {activeChip !== null && (
        <div
          role="status"
          aria-live="polite"
          data-testid="alert-chip-explanation"
          className={`rounded-lg border px-4 py-2.5 text-xs leading-relaxed ${activeChip.boxClasses}`}
        >
          {activeChip.explanation}
        </div>
      )}
    </section>
  );
}
