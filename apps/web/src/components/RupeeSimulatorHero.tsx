"use client";

import React from "react";
import { CheckCircle2, Calendar, Clock, Filter } from "lucide-react";
import {
  DEFAULT_DEMO_JOINED_AT_IST,
  type ReactionLagSec,
  type RupeeSimulator100k,
  type WindowKey,
} from "@truepnl/contracts";
import {
  formatInr,
  formatIstDateTime,
  formatSignedInr,
  formatSignedPct,
  formatUnsignedPct,
} from "../lib/formatters";

export interface RupeeSimulatorHeroProps {
  readonly simulator: RupeeSimulator100k;
  readonly windowKey: WindowKey;
  readonly onChangeWindow: (window: WindowKey) => void;
  readonly reactionLagSec: ReactionLagSec;
  readonly onChangeReactionLag: (lagSec: ReactionLagSec) => void;
  readonly excludeNoSl: boolean;
  readonly onChangeExcludeNoSl: (excludeNoSl: boolean) => void;
  readonly effectiveJoinedAtIst: string | null;
  readonly onChangeJoinedAtIst?: (joinedAtIst: string) => void;
  readonly maxDrawdownRealisticPct: number;
  readonly maxDrawdownForgotPct: number;
  readonly disabled?: boolean;
}

const WINDOW_TABS: readonly { readonly key: WindowKey; readonly label: string }[] = [
  { key: "7d", label: "7d" },
  { key: "30d", label: "30d" },
  { key: "90d", label: "90d" },
  { key: "Q1", label: "Q1" },
  { key: "Q2", label: "Q2" },
  { key: "last_100_trades", label: "Per 100 Trades" },
  { key: "since_joined", label: "Since You Joined" },
];

const LAG_PILLS: readonly { readonly sec: ReactionLagSec; readonly label: string }[] = [
  { sec: 30, label: "30s" },
  { sec: 60, label: "60s" },
  { sec: 180, label: "3m" },
];

const JOINED_AT_PRESETS: readonly { readonly iso: string; readonly label: string }[] = [
  { iso: DEFAULT_DEMO_JOINED_AT_IST, label: "15 Mar 2026 (Demo Default)" },
  { iso: "2026-03-02T09:15:00+05:30", label: "02 Mar 2026 (Month Start)" },
  { iso: "2026-03-25T10:00:00+05:30", label: "25 Mar 2026 (Expiry Week)" },
];

function toDateTimeLocalValue(isoIst: string): string {
  const match = /^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2})/.exec(isoIst);
  return match !== null ? (match[1] ?? "2026-03-15T11:42") : "2026-03-15T11:42";
}

export function RupeeSimulatorHero({
  simulator,
  windowKey,
  onChangeWindow,
  reactionLagSec,
  onChangeReactionLag,
  excludeNoSl,
  onChangeExcludeNoSl,
  effectiveJoinedAtIst,
  onChangeJoinedAtIst,
  maxDrawdownRealisticPct,
  maxDrawdownForgotPct,
  disabled = false,
}: RupeeSimulatorHeroProps): React.JSX.Element {
  const startInr = simulator.starting_inr;
  const claimedDelta = simulator.claimed_ending_inr - startInr;
  const realisticDelta = simulator.selected_realistic_ending_inr - startInr;
  const forgotDelta = simulator.took_and_forgot_1515_ending_inr - startInr;

  const claimedPct = (claimedDelta / startInr) * 100;
  const realisticPct = (realisticDelta / startInr) * 100;
  const forgotPct = (forgotDelta / startInr) * 100;

  const lagLabel = reactionLagSec === 180 ? "t+3m" : `t+${reactionLagSec}s`;
  const activeJoinedAt = effectiveJoinedAtIst ?? DEFAULT_DEMO_JOINED_AT_IST;

  const waterfallItems = [
    {
      id: "waterfall-lag-slippage",
      label: "Entry Lag & Slippage",
      amountInr: simulator.lag_and_slippage_loss_inr,
      barColor: "bg-severity-warning-ink",
    },
    {
      id: "waterfall-tax-burn",
      label: "Brokerage, STT & GST Burn",
      amountInr: simulator.brokerage_and_statutory_tax_burn_inr,
      barColor: "bg-ink-secondary",
    },
    {
      id: "waterfall-forgot-theta",
      label: "Missed Chat Exit & Theta Decay",
      amountInr: simulator.missed_chat_exit_and_theta_loss_inr,
      barColor: "bg-chart-forgot",
    },
  ] as const;

  const maxMagnitude = Math.max(
    1,
    ...waterfallItems.map((item) => Math.abs(item.amountInr)),
  );
  const isReconciled = Math.abs(simulator.reconciliation_residual_inr) <= 0.02;

  return (
    <section
      aria-labelledby="rupee-simulator-heading"
      data-testid="rupee-simulator-hero"
      className="space-y-5 rounded-xl border border-hairline bg-surface p-4 shadow-sm sm:p-6"
    >
      <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-start">
        <div className="space-y-1">
          <p className="font-mono text-xs font-semibold uppercase tracking-wider text-ink-muted">
            Standardized Lot Capital Simulation
          </p>
          <h2
            id="rupee-simulator-heading"
            className="text-xl font-bold tracking-tight text-ink-primary sm:text-2xl"
          >
            What Your ₹1,00,000 Actually Became
          </h2>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div
            role="group"
            aria-label="Human reaction lag after Telegram post"
            className="flex items-center gap-1 rounded-lg border border-hairline bg-subtle p-1"
          >
            <span className="flex items-center gap-1 px-2 text-xs font-semibold text-ink-secondary">
              <Clock className="h-3.5 w-3.5 text-ink-muted" aria-hidden="true" />
              <span>Reaction Lag</span>
            </span>
            {LAG_PILLS.map((pill) => {
              const active = reactionLagSec === pill.sec;
              return (
                <button
                  key={pill.sec}
                  type="button"
                  disabled={disabled}
                  aria-pressed={active}
                  data-testid={`lag-pill-${pill.sec}`}
                  onClick={() => onChangeReactionLag(pill.sec)}
                  className={`min-h-tap min-w-tap rounded-md px-3 py-2 font-mono text-xs font-bold transition-colors ${
                    active
                      ? "bg-ink-primary text-surface shadow-sm"
                      : "text-ink-secondary hover:bg-surface hover:text-ink-primary"
                  }`}
                >
                  {pill.label}
                </button>
              );
            })}
          </div>

          <button
            type="button"
            role="switch"
            disabled={disabled}
            aria-checked={excludeNoSl}
            data-testid="exclude-no-sl-switch"
            onClick={() => onChangeExcludeNoSl(!excludeNoSl)}
            className={`min-h-tap min-w-tap inline-flex items-center gap-2 rounded-lg border px-3.5 py-2 text-xs font-semibold transition-colors ${
              excludeNoSl
                ? "border-ink-primary bg-ink-primary text-surface"
                : "border-hairline bg-surface text-ink-secondary hover:bg-subtle"
            }`}
          >
            <Filter className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{excludeNoSl ? "Strict SL-Defined Only" : "Exclude No-SL Calls"}</span>
          </button>
        </div>
      </div>

      <div
        role="tablist"
        aria-label="Audit evaluation window"
        className="flex flex-wrap gap-1.5 border-b border-hairline pb-3"
      >
        {WINDOW_TABS.map((tab) => {
          const active = windowKey === tab.key;
          return (
            <button
              key={tab.key}
              type="button"
              role="tab"
              disabled={disabled}
              aria-selected={active}
              data-testid={`window-tab-${tab.key}`}
              onClick={() => onChangeWindow(tab.key)}
              className={`min-h-tap min-w-tap rounded-lg border px-3 py-2 text-xs font-semibold transition-colors ${
                active
                  ? "border-ink-primary bg-ink-primary text-surface"
                  : "border-hairline bg-subtle text-ink-secondary hover:bg-surface hover:text-ink-primary"
              }`}
            >
              {tab.label}
            </button>
          );
        })}
      </div>

      {windowKey === "since_joined" && (
        <div
          data-testid="since-joined-controls"
          className="flex flex-col gap-3 rounded-lg border border-hairline bg-subtle p-3.5 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between"
        >
          <div className="flex items-center gap-2 text-xs font-medium text-ink-secondary">
            <Calendar className="h-4 w-4 shrink-0 text-ink-muted" aria-hidden="true" />
            <span>
              Cohort Join Timestamp:{" "}
              <strong className="font-mono text-ink-primary tabular-nums">
                {formatIstDateTime(activeJoinedAt)}
              </strong>{" "}
              (excludes pre-join open carry)
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {JOINED_AT_PRESETS.map((preset) => (
              <button
                key={preset.iso}
                type="button"
                disabled={disabled}
                onClick={() => onChangeJoinedAtIst?.(preset.iso)}
                className={`min-h-tap min-w-tap rounded-md border px-3 py-1.5 text-xs font-medium ${
                  activeJoinedAt === preset.iso
                    ? "border-ink-primary bg-surface font-semibold text-ink-primary"
                    : "border-hairline bg-surface text-ink-secondary hover:text-ink-primary"
                }`}
              >
                {preset.label}
              </button>
            ))}

            <label className="flex items-center gap-2 text-xs font-medium text-ink-secondary">
              <span className="sr-only">Custom join timestamp (IST)</span>
              <input
                type="datetime-local"
                aria-label="Custom join timestamp in IST"
                disabled={disabled}
                value={toDateTimeLocalValue(activeJoinedAt)}
                onChange={(e) => {
                  if (e.target.value) {
                    onChangeJoinedAtIst?.(`${e.target.value}:00+05:30`);
                  }
                }}
                className="min-h-tap rounded-md border border-hairline bg-surface px-2.5 py-1.5 font-mono text-xs text-ink-primary"
              />
            </label>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <article
          data-testid="hero-card-claimed"
          className="rounded-xl border border-dashed border-hairline bg-subtle p-4"
        >
          <p className="text-xs font-semibold uppercase tracking-wide text-ink-secondary">
            Line 1: Tipster Claimed [t+0s]
          </p>
          <p className="mt-2 text-2xl font-bold text-ink-primary tabular-nums sm:text-3xl">
            {formatInr(simulator.claimed_ending_inr)}
          </p>
          <p className="mt-1 font-mono text-xs font-semibold text-ink-secondary tabular-nums">
            {formatSignedInr(claimedDelta)} ({formatSignedPct(claimedPct, 1)}) vs ₹1,00,000
          </p>
          <p className="mt-2 text-[11px] text-ink-muted">
            Zero-latency paper claim before human lag or statutory taxes
          </p>
        </article>

        <article
          data-testid="hero-card-realistic"
          className={`rounded-xl border-2 p-4 ${
            realisticDelta >= 0
              ? "border-severity-verified-border bg-severity-verified-bg"
              : "border-severity-warning-border bg-severity-warning-bg"
          }`}
        >
          <div className="flex items-center justify-between gap-2">
            <p className="text-xs font-bold uppercase tracking-wide text-ink-primary">
              Line 2: Realistic Follower [{lagLabel}]
            </p>
            <span className="rounded border border-hairline bg-surface px-2 py-0.5 font-mono text-[11px] font-semibold text-ink-secondary tabular-nums">
              Max DD -{formatUnsignedPct(maxDrawdownRealisticPct, 1)}
            </span>
          </div>
          <p
            className={`mt-2 text-2xl font-extrabold tabular-nums sm:text-3xl ${
              realisticDelta >= 0 ? "text-chart-realistic-pos" : "text-chart-realistic-neg"
            }`}
          >
            {formatInr(simulator.selected_realistic_ending_inr)}
          </p>
          <p
            className={`mt-1 font-mono text-xs font-bold tabular-nums ${
              realisticDelta >= 0 ? "text-chart-realistic-pos" : "text-chart-realistic-neg"
            }`}
          >
            {formatSignedInr(realisticDelta)} ({formatSignedPct(realisticPct, 1)}) vs ₹1,00,000
          </p>
          <p className="mt-2 text-[11px] text-ink-secondary">
            Net of {lagLabel} candle slippage, brokerage, STT, stamp duty, and GST
          </p>
        </article>

        <article
          data-testid="hero-card-forgot"
          className="rounded-xl border border-severity-critical-border bg-severity-critical-bg p-4"
        >
          <div className="flex items-center justify-between gap-2">
            <p className="text-xs font-semibold uppercase tracking-wide text-severity-critical-ink">
              Line 3: &quot;Took Tip &amp; Forgot&quot; [15:15 IST / Expiry]
            </p>
            <span className="rounded border border-severity-critical-border bg-surface px-2 py-0.5 font-mono text-[11px] font-semibold text-severity-critical-ink tabular-nums">
              Max DD -{formatUnsignedPct(maxDrawdownForgotPct, 1)}
            </span>
          </div>
          <p className="mt-2 text-2xl font-bold text-chart-forgot tabular-nums sm:text-3xl">
            {formatInr(simulator.took_and_forgot_1515_ending_inr)}
          </p>
          <p className="mt-1 font-mono text-xs font-semibold text-chart-forgot tabular-nums">
            {formatSignedInr(forgotDelta)} ({formatSignedPct(forgotPct, 1)}) vs ₹1,00,000
          </p>
          <p className="mt-2 text-[11px] text-ink-secondary">
            Enters at t+60s and holds passively to 15:15 IST square-off or expiry
          </p>
        </article>
      </div>

      <div
        data-testid="rupee-drag-waterfall"
        className="space-y-3 rounded-xl border border-hairline bg-subtle p-4"
      >
        <div className="flex flex-col justify-between gap-2 sm:flex-row sm:items-center">
          <h3 className="text-xs font-bold uppercase tracking-wider text-ink-primary">
            Rupee Drag Waterfall (Claimed to Realistic to Passive Hold)
          </h3>
          <span
            data-testid="reconciliation-proof-badge"
            className="inline-flex items-center gap-1.5 rounded border border-severity-verified-border bg-severity-verified-bg px-2.5 py-1 font-mono text-[11px] font-semibold text-severity-verified-ink tabular-nums"
          >
            <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>
              {isReconciled
                ? "Reconciled to ₹0.00 residual"
                : `Residual ${formatSignedInr(simulator.reconciliation_residual_inr, { decimals: 2 })}`}
            </span>
          </span>
        </div>

        <div className="space-y-2.5">
          {waterfallItems.map((item) => {
            const widthPct = Math.max(
              4,
              Math.min(100, (Math.abs(item.amountInr) / maxMagnitude) * 100),
            );
            const deductionValue = -item.amountInr;
            return (
              <div key={item.id} data-testid={item.id} className="space-y-1">
                <div className="flex items-center justify-between gap-2 text-xs">
                  <span className="font-medium text-ink-secondary">{item.label}</span>
                  <span className="font-mono font-semibold text-ink-primary tabular-nums">
                    {formatSignedInr(deductionValue)}
                  </span>
                </div>
                <div className="h-2.5 w-full overflow-hidden rounded-full bg-surface">
                  <div
                    className={`h-full rounded-full ${item.barColor}`}
                    style={{ width: `${widthPct.toFixed(1)}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}
