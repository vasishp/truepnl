"use client";

import React from "react";
import {
  Flame,
  History,
  Receipt,
  ShieldAlert,
  ShieldCheck,
  TrendingUp,
} from "lucide-react";
import type { ForensicScorecard5Badges } from "@truepnl/contracts";
import { formatInr, formatUnsignedPct } from "../lib/formatters";
import { formatSebiStatusBadge } from "../lib/bns356-copy";

export interface ForensicScorecardGridProps {
  readonly badges: ForensicScorecard5Badges;
}

type BadgeTone = "critical" | "warning" | "verified";

function getToneClasses(tone: BadgeTone): {
  readonly pill: string;
  readonly cardAccent: string;
  readonly statusWord: "Alert" | "Caution" | "Clean";
} {
  switch (tone) {
    case "critical":
      return {
        pill: "border-severity-critical-border bg-severity-critical-bg text-severity-critical-ink",
        cardAccent: "border-t-4 border-t-severity-critical-ink",
        statusWord: "Alert",
      };
    case "warning":
      return {
        pill: "border-severity-warning-border bg-severity-warning-bg text-severity-warning-ink",
        cardAccent: "border-t-4 border-t-severity-warning-ink",
        statusWord: "Caution",
      };
    case "verified":
      return {
        pill: "border-severity-verified-border bg-severity-verified-bg text-severity-verified-ink",
        cardAccent: "border-t-4 border-t-severity-verified-ink",
        statusWord: "Clean",
      };
    default: {
      const _exhaustive: never = tone;
      return _exhaustive;
    }
  }
}

export function ForensicScorecardGrid({
  badges,
}: ForensicScorecardGridProps): React.JSX.Element {
  const b1 = badges.badge_1_edit_delete;
  const b1Tone: BadgeTone =
    b1.deleted_losing_count > 0 || b1.edit_delete_rate_pct >= 15
      ? "critical"
      : b1.retroactive_edit_count > 0 || b1.deleted_signal_count > 0
        ? "warning"
        : "verified";

  const b2 = badges.badge_2_fake_price;
  const b2Tone: BadgeTone =
    b2.fake_price_mismatch_pct >= 20
      ? "critical"
      : b2.fake_price_count > 0
        ? "warning"
        : "verified";

  const b3 = badges.badge_3_no_sl_hero_zero;
  const b3Tone: BadgeTone =
    b3.no_sl_or_hero_zero_ratio_pct >= 25 || b3.averaging_down_no_sl_count > 0
      ? "critical"
      : b3.no_sl_or_hero_zero_ratio_pct > 0 || b3.missing_expiry_quarantine_count > 0
        ? "warning"
        : "verified";

  const b4 = badges.badge_4_brokerage_burn;
  const b4Tone: BadgeTone =
    b4.tax_and_brokerage_burn_pct_of_100k >= 15 ||
    (b4.has_affiliate_demat_link && b4.calls_per_trading_day >= 3)
      ? "critical"
      : b4.tax_and_brokerage_burn_pct_of_100k >= 7 || b4.has_affiliate_demat_link
        ? "warning"
        : "verified";

  const b5 = badges.badge_5_scam_and_sebi;
  const sebiMeta = formatSebiStatusBadge(b5.sebi_status);
  const b5Tone: BadgeTone =
    b5.sebi_status === "SEBI_IMPERSONATION_MISMATCH" ||
    b5.malicious_apk_count > 0 ||
    b5.non_valid_upi_count > 0
      ? "critical"
      : b5.sebi_status === "UNREGISTERED"
        ? "warning"
        : "verified";

  const sebiSubline =
    b5.registered_entity_name !== null
      ? `Verified: ${b5.registered_entity_name}`
      : `${b5.malicious_apk_count} APK · ${b5.non_valid_upi_count} personal UPI`;

  const cards = [
    {
      id: "badge-edit-delete",
      title: "Edited / Deleted",
      icon: History,
      tone: b1Tone,
      metric: formatUnsignedPct(b1.edit_delete_rate_pct, 1),
      subline: `${b1.retroactive_edit_count} edited · ${b1.deleted_losing_count} deleted losers`,
    },
    {
      id: "badge-fake-price",
      title: "Fake Entry Price",
      icon: TrendingUp,
      tone: b2Tone,
      metric: formatUnsignedPct(b2.fake_price_mismatch_pct, 1),
      subline: `${b2.fake_price_count} calls · avg ${formatInr(b2.mean_entry_inflation_inr, { decimals: 1 })} off`,
    },
    {
      id: "badge-no-sl-hero-zero",
      title: "No Stop-Loss",
      icon: Flame,
      tone: b3Tone,
      metric: formatUnsignedPct(b3.no_sl_or_hero_zero_ratio_pct, 1),
      subline: `${b3.missing_sl_count} no SL · ${b3.hero_zero_count} hero-zero`,
    },
    {
      id: "badge-brokerage-burn",
      title: "Taxes & Brokerage",
      icon: Receipt,
      tone: b4Tone,
      metric: formatInr(b4.tax_and_brokerage_burn_inr),
      subline: `${formatUnsignedPct(b4.tax_and_brokerage_burn_pct_of_100k, 1)} of ₹1L · ${b4.calls_per_trading_day.toFixed(1)}/day`,
    },
    {
      id: "badge-sebi-scam-shield",
      title: "SEBI & Scam Check",
      icon: b5Tone === "verified" ? ShieldCheck : ShieldAlert,
      tone: b5Tone,
      metric: sebiMeta.label,
      subline: sebiSubline,
    },
  ] as const;

  return (
    <section
      aria-labelledby="forensic-scorecard-heading"
      data-testid="forensic-scorecard-grid"
      className="space-y-3"
    >
      <div className="flex flex-col justify-between gap-1 sm:flex-row sm:items-baseline">
        <h2
          id="forensic-scorecard-heading"
          className="text-base font-bold tracking-tight text-ink-primary"
        >
          5 Channel Risk Checks
        </h2>
        <p className="text-xs text-ink-muted">
          Always shown across all channel posts
        </p>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
        {cards.map((card) => {
          const styles = getToneClasses(card.tone);
          const IconComponent = card.icon;
          return (
            <article
              key={card.id}
              data-testid={card.id}
              className={`flex flex-col justify-between rounded-lg border border-hairline bg-surface p-4 shadow-sm ${styles.cardAccent}`}
            >
              <div className="space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-bold text-ink-secondary">{card.title}</span>
                  <span
                    className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-semibold ${styles.pill}`}
                  >
                    <IconComponent className="h-3 w-3 shrink-0" aria-hidden="true" />
                    <span>{styles.statusWord}</span>
                  </span>
                </div>

                <p className="break-words text-xl font-extrabold leading-snug text-ink-primary tabular-nums">
                  {card.metric}
                </p>
              </div>

              <p className="mt-3 border-t border-subtle pt-2 text-xs text-ink-muted tabular-nums">
                {card.subline}
              </p>
            </article>
          );
        })}
      </div>
    </section>
  );
}
