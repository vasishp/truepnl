"use client";

import React from "react";
import { Calendar, CheckCircle2, Clock, Filter } from "lucide-react";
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
  { key: "last_100_trades", label: "Last 100" },
  { key: "since_joined", label: "Since Joined" },
];

const LAG_PILLS: readonly { readonly sec: ReactionLagSec; readonly label: string }[] = [
  { sec: 30, label: "30s" },
  { sec: 60, label: "60s" },
  { sec: 180, label: "3m" },
];

const JOINED_AT_PRESETS: readonly { readonly iso: string; readonly label: string }[] = [
  { iso: DEFAULT_DEMO_JOINED_AT_IST, label: "15 Mar 2026" },
  { iso: "2026-03-02T09:15:00+05:30", label: "02 Mar 2026" },
  { iso: "2026-03-25T10:00:00+05:30", label: "25 Mar 2026" },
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

  const realisticPositive = simulator.selected_realistic_ending_inr >= 100000;
  const forgotPositive = simulator.took_and_forgot_1515_ending_inr >= 100000;

  const lagLabel = reactionLagSec === 180 ? "3m" : `${reactionLagSec}s`;
  const activeJoinedAt = effectiveJoinedAtIst ?? DEFAULT_DEMO_JOINED_AT_IST;

  const waterfallItems = [
    {
      id: "waterfall-lag-slippage",
      label: "Late entry & off-market price",
      amountInr: simulator.lag_and_slippage_loss_inr,
      barColor: "bg-severity-warning-ink",
    },
    {
      id: "waterfall-tax-burn",
      label: "Brokerage & taxes",
      amountInr: simulator.brokerage_and_statutory_tax_burn_inr,
      barColor: "bg-ink-secondary",
    },
    {
      id: "waterfall-forgot-theta",
      label: "Holding till 3:15 PM",
      amountInr: simulator.missed_chat_exit_and_theta_loss_inr,
      barColor: "bg-severity-critical-ink",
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
      className="space-y-4 rounded-xl border border-hairline bg-surface p-4 shadow-sm sm:p-6"
    >
      <div className="flex flex-col justify-between gap-3 lg:flex-row lg:items-center">
        <h2
          id="rupee-simulator-heading"
          className="text-xl font-extrabold tracking-tight text-ink-primary sm:text-2xl"
        >
          If You Started With ₹1,00,000
        </h2>

        <div className="flex flex-wrap items-center gap-2.5">
          <div
            role="group"
            aria-label="Entry delay after Telegram post"
            className="flex items-center gap-1 rounded-lg border border-hairline bg-subtle p-1"
          >
            <span className="flex items-center gap-1 px-2 text-xs font-semibold text-ink-secondary">
              <Clock className="h-3.5 w-3.5 text-ink-muted" aria-hidden="true" />
              <span>Entry Delay</span>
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
                  className={`min-h-tap min-w-tap rounded-md px-3 py-2 text-xs font-bold tabular-nums transition-colors ${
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
            className={`min-h-tap min-w-tap inline-flex items-center gap-1.5 rounded-lg border px-3.5 py-2 text-xs font-semibold transition-colors ${
              excludeNoSl
                ? "border-ink-primary bg-ink-primary text-surface"
                : "border-hairline bg-surface text-ink-secondary hover:bg-subtle"
            }`}
          >
            <Filter className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>With Stop-Loss Only</span>
          </button>
        </div>
      </div>

      <div
        role="tablist"
        aria-label="Time window"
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
          className="flex flex-col gap-3 rounded-lg border border-hairline bg-subtle p-3 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between"
        >
          <div className="flex items-center gap-2 text-xs font-medium text-ink-secondary">
            <Calendar className="h-4 w-4 shrink-0 text-ink-muted" aria-hidden="true" />
            <span>
              Joined on:{" "}
              <strong className="font-semibold text-ink-primary tabular-nums">
                {formatIstDateTime(activeJoinedAt)}
              </strong>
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
              <span className="sr-only">Custom join date</span>
              <input
                type="datetime-local"
                aria-label="Custom join date"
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
          <div className="flex items-center justify-between gap-2">
            <p className="text-sm font-bold text-ink-primary">Channel Claimed</p>
            <span className="text-[11px] font-medium text-ink-muted">0s delay · ₹0 fees</span>
          </div>
          <p className="mt-2 text-2xl font-extrabold text-ink-primary tabular-nums sm:text-3xl">
            {formatInr(simulator.claimed_ending_inr)}
          </p>
          <p className="mt-1 font-mono text-xs font-semibold text-ink-secondary tabular-nums">
            {formatSignedInr(claimedDelta)} ({formatSignedPct(claimedPct, 1)})
          </p>
        </article>

        <article
          data-testid="hero-card-realistic"
          className={`rounded-xl border-2 p-4 ${
            realisticPositive
              ? "border-severity-verified-border bg-severity-verified-bg"
              : "border-severity-critical-border bg-severity-critical-bg"
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <p className="text-sm font-bold text-ink-primary">Actual Follower</p>
              <p className="text-[11px] font-medium text-ink-secondary">
                {lagLabel} delay · after taxes
              </p>
            </div>
            {maxDrawdownRealisticPct >= 0.05 && (
              <span className="rounded-full border border-hairline bg-surface px-2 py-0.5 font-mono text-[11px] font-semibold text-ink-secondary tabular-nums">
                Max DD -{formatUnsignedPct(maxDrawdownRealisticPct, 1)}
              </span>
            )}
          </div>
          <p
            className={`mt-2 text-2xl font-extrabold tabular-nums sm:text-3xl ${
              realisticPositive ? "text-severity-verified-ink" : "text-severity-critical-ink"
            }`}
          >
            {formatInr(simulator.selected_realistic_ending_inr)}
          </p>
          <p
            className={`mt-1 font-mono text-xs font-bold tabular-nums ${
              realisticPositive ? "text-severity-verified-ink" : "text-severity-critical-ink"
            }`}
          >
            {formatSignedInr(realisticDelta)} ({formatSignedPct(realisticPct, 1)})
          </p>
        </article>

        <article
          data-testid="hero-card-forgot"
          className={`rounded-xl border p-4 ${
            forgotPositive
              ? "border-severity-verified-border bg-severity-verified-bg"
              : "border-severity-critical-border bg-severity-critical-bg"
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <p className="text-sm font-bold text-ink-primary">Took Tip &amp; Forgot</p>
              <p className="text-[11px] font-medium text-ink-secondary">
                Held till 3:15 PM / expiry
              </p>
            </div>
            {maxDrawdownForgotPct >= 0.05 && (
              <span className="rounded-full border border-hairline bg-surface px-2 py-0.5 font-mono text-[11px] font-semibold text-ink-secondary tabular-nums">
                Max DD -{formatUnsignedPct(maxDrawdownForgotPct, 1)}
              </span>
            )}
          </div>
          <p
            className={`mt-2 text-2xl font-extrabold tabular-nums sm:text-3xl ${
              forgotPositive ? "text-severity-verified-ink" : "text-severity-critical-ink"
            }`}
          >
            {formatInr(simulator.took_and_forgot_1515_ending_inr)}
          </p>
          <p
            className={`mt-1 font-mono text-xs font-bold tabular-nums ${
              forgotPositive ? "text-severity-verified-ink" : "text-severity-critical-ink"
            }`}
          >
            {formatSignedInr(forgotDelta)} ({formatSignedPct(forgotPct, 1)})
          </p>
        </article>
      </div>

      <div
        data-testid="rupee-drag-waterfall"
        className="space-y-3 rounded-xl border border-hairline bg-subtle p-3.5"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-xs font-bold text-ink-primary">Where the gap went</h3>
          <span
            data-testid="reconciliation-proof-badge"
            className="inline-flex items-center gap-1 rounded-full border border-severity-verified-border bg-severity-verified-bg px-2.5 py-0.5 text-[11px] font-semibold text-severity-verified-ink tabular-nums"
          >
            <CheckCircle2 className="h-3 w-3 shrink-0" aria-hidden="true" />
            <span>
              {isReconciled
                ? "Exact match (₹0 gap)"
                : `Gap ${formatSignedInr(simulator.reconciliation_residual_inr, { decimals: 2 })}`}
            </span>
          </span>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          {waterfallItems.map((item) => {
            const widthPct = Math.max(
              4,
              Math.min(100, (Math.abs(item.amountInr) / maxMagnitude) * 100),
            );
            const deductionValue = -item.amountInr;
            return (
              <div
                key={item.id}
                data-testid={item.id}
                className="space-y-1.5 rounded-lg border border-hairline bg-surface p-2.5"
              >
                <div className="flex items-center justify-between gap-2 text-xs">
                  <span className="font-medium text-ink-secondary">{item.label}</span>
                  <span className="font-mono font-bold text-ink-primary tabular-nums">
                    {formatSignedInr(deductionValue)}
                  </span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-subtle">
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
