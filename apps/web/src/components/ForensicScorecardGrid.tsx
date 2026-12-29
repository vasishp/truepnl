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
  readonly bracketTag: "[CRITICAL]" | "[WARNING]" | "[VERIFIED]";
} {
  switch (tone) {
    case "critical":
      return {
        pill: "border-severity-critical-border bg-severity-critical-bg text-severity-critical-ink",
        cardAccent: "border-t-4 border-t-severity-critical-ink",
        bracketTag: "[CRITICAL]",
      };
    case "warning":
      return {
        pill: "border-severity-warning-border bg-severity-warning-bg text-severity-warning-ink",
        cardAccent: "border-t-4 border-t-severity-warning-ink",
        bracketTag: "[WARNING]",
      };
    case "verified":
      return {
        pill: "border-severity-verified-border bg-severity-verified-bg text-severity-verified-ink",
        cardAccent: "border-t-4 border-t-severity-verified-ink",
        bracketTag: "[VERIFIED]",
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
  const sebiMeta = formatSebiStatusBadge(b5.sebi_status, b5.claimed_sebi_id);
  const b5Tone: BadgeTone =
    b5.sebi_status === "SEBI_IMPERSONATION_MISMATCH" ||
    b5.malicious_apk_count > 0 ||
    b5.non_valid_upi_count > 0
      ? "critical"
      : b5.sebi_status === "UNREGISTERED"
        ? "warning"
        : "verified";

  const cards = [
    {
      id: "badge-edit-delete",
      title: "Edit & Delete Tamper Rate",
      icon: History,
      tone: b1Tone,
      metric: formatUnsignedPct(b1.edit_delete_rate_pct, 1),
      subline: `${b1.retroactive_edit_count} post-entry edits, ${b1.deleted_signal_count} deleted (${b1.deleted_losing_count} losing) of ${b1.total_audited_signals} calls.`,
    },
    {
      id: "badge-fake-price",
      title: "Fake Running Price Inflation",
      icon: TrendingUp,
      tone: b2Tone,
      metric: formatUnsignedPct(b2.fake_price_mismatch_pct, 1),
      subline: `${b2.fake_price_count} call(s) quoted outside live candle bounds; mean entry gap ${formatInr(b2.mean_entry_inflation_inr, { decimals: 2 })}.`,
    },
    {
      id: "badge-no-sl-hero-zero",
      title: "No-SL & Hero-Zero Exposure",
      icon: Flame,
      tone: b3Tone,
      metric: formatUnsignedPct(b3.no_sl_or_hero_zero_ratio_pct, 1),
      subline: `${b3.missing_sl_count} missing SL, ${b3.hero_zero_count} hero-zero, ${b3.averaging_down_no_sl_count} averaging down, ${b3.missing_expiry_quarantine_count} missing expiry.`,
    },
    {
      id: "badge-brokerage-burn",
      title: "Brokerage & Statutory Tax Burn",
      icon: Receipt,
      tone: b4Tone,
      metric: formatInr(b4.tax_and_brokerage_burn_inr),
      subline: `${formatUnsignedPct(b4.tax_and_brokerage_burn_pct_of_100k, 1)} of ₹1,00,000 capital (${b4.calls_per_trading_day.toFixed(1)} calls/day${b4.has_affiliate_demat_link ? ", affiliate Demat link in bio" : ""}).`,
    },
    {
      id: "badge-sebi-scam-shield",
      title: "SEBI Registry & Scam Shield",
      icon: b5Tone === "verified" ? ShieldCheck : ShieldAlert,
      tone: b5Tone,
      metric: sebiMeta.label,
      subline:
        b5.registered_entity_name !== null
          ? `Verified entity: ${b5.registered_entity_name}. APK count: ${b5.malicious_apk_count}, non-@valid UPI: ${b5.non_valid_upi_count}.`
          : `APK count: ${b5.malicious_apk_count}, non-@valid UPI handles: ${b5.non_valid_upi_count}${b5.vip_paywall_domains.length > 0 ? `, paywall: ${b5.vip_paywall_domains.join(", ")}` : ""}.`,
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
          className="text-base font-semibold tracking-tight text-ink-primary"
        >
          5-Badge Telegram Forensic Red-Flag Scorecard
        </h2>
        <p className="text-xs text-ink-muted">
          Channel-wide structural telemetry (never hidden by client SL filters)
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
              <div className="space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <span
                    className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 font-mono text-[11px] font-bold ${styles.pill}`}
                  >
                    <IconComponent className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                    <span>{styles.bracketTag}</span>
                  </span>
                </div>

                <h3 className="text-xs font-semibold uppercase tracking-wide text-ink-secondary">
                  {card.title}
                </h3>

                <p className="break-words text-lg font-bold leading-snug text-ink-primary tabular-nums">
                  {card.metric}
                </p>
              </div>

              <p className="mt-3 border-t border-subtle pt-2.5 text-xs leading-relaxed text-ink-muted tabular-nums">
                {card.subline}
              </p>
            </article>
          );
        })}
      </div>
    </section>
  );
}
