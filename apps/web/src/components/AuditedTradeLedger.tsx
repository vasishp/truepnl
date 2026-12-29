"use client";

import React, { useState } from "react";
import { Info, Lock, Receipt } from "lucide-react";
import type { AuditedTradeRow, DangerBadgeCode, TradeId } from "@truepnl/contracts";
import {
  formatInr,
  formatIstDateTime,
  formatIstTime12h,
  formatPnlInr,
  pnlColorClass,
} from "../lib/formatters";
import {
  DANGER_BADGE_EXPLANATIONS,
  DANGER_BADGE_META,
  formatExecutionStatusLabel,
} from "../lib/bns356-copy";

export { pnlColorClass };

export type LedgerRowFilter =
  | "ALL"
  | "SETTLED"
  | "TAMPERED"
  | "EMBARGOED"
  | "QUARANTINED";

export interface AuditedTradeLedgerProps {
  readonly trades: readonly AuditedTradeRow[];
  readonly onInspectProof: (
    tradeId: TradeId,
    triggerElement: HTMLButtonElement | null,
  ) => void;
}

function matchesLedgerFilter(row: AuditedTradeRow, filter: LedgerRowFilter): boolean {
  switch (filter) {
    case "ALL":
      return true;
    case "EMBARGOED":
      return row.kind === "EMBARGOED_INTRADAY_TRADE";
    case "SETTLED":
      return (
        row.kind === "SETTLED_INSPECTABLE_TRADE" && row.execution_status === "CLOSED"
      );
    case "TAMPERED":
      return (
        row.kind === "SETTLED_INSPECTABLE_TRADE" &&
        (row.is_edited_after_post || row.is_deleted_by_admin)
      );
    case "QUARANTINED":
      return (
        row.kind === "SETTLED_INSPECTABLE_TRADE" && row.execution_status !== "CLOSED"
      );
    default: {
      const _exhaustive: never = filter;
      return _exhaustive;
    }
  }
}

export function AuditedTradeLedger({
  trades,
  onInspectProof,
}: AuditedTradeLedgerProps): React.JSX.Element {
  const [filter, setFilter] = useState<LedgerRowFilter>("ALL");
  const [selectedBadge, setSelectedBadge] = useState<DangerBadgeCode | null>(null);

  const filtered = trades.filter((row) => matchesLedgerFilter(row, filter));

  const renderBadgeButton = (code: DangerBadgeCode, keyPrefix: string): React.JSX.Element => {
    const meta = DANGER_BADGE_META[code];
    const isExpanded = selectedBadge === code;
    const toneClass =
      meta.severity === "critical"
        ? "border-severity-critical-border bg-severity-critical-bg text-severity-critical-ink"
        : meta.severity === "warning"
          ? "border-severity-warning-border bg-severity-warning-bg text-severity-warning-ink"
          : "border-severity-neutral-border bg-severity-neutral-bg text-severity-neutral-ink";

    return (
      <button
        key={`${keyPrefix}-${code}`}
        type="button"
        aria-pressed={isExpanded}
        onClick={() => setSelectedBadge((prev) => (prev === code ? null : code))}
        className={`min-h-tap min-w-tap inline-flex items-center gap-1 rounded-full border px-3 py-2 text-left text-[11px] font-semibold ${toneClass}`}
      >
        <Info className="h-3 w-3 shrink-0" aria-hidden="true" />
        <span>{meta.shortLabel}</span>
      </button>
    );
  };

  return (
    <section
      aria-labelledby="audited-trade-ledger-heading"
      data-testid="audited-trade-ledger"
      className="space-y-4 rounded-xl border border-hairline bg-surface p-4 shadow-sm sm:p-6"
    >
      <div className="flex flex-col justify-between gap-3 lg:flex-row lg:items-center">
        <div>
          <h2 id="audited-trade-ledger-heading" className="text-base font-bold text-ink-primary">
            Paper-Traded Signals
          </h2>
          <p className="text-xs text-ink-muted">
            Tap any warning tag for a quick explanation, or open Proof for the full trade receipt
          </p>
        </div>

        <div
          role="group"
          aria-label="Filter paper-traded signals"
          className="flex flex-wrap gap-1.5"
        >
          {(
            [
              { id: "ALL", label: `All (${trades.length})` },
              { id: "SETTLED", label: "Traded" },
              { id: "TAMPERED", label: "Edited / Deleted" },
              { id: "EMBARGOED", label: "Hidden (Live)" },
              { id: "QUARANTINED", label: "Skipped" },
            ] as const
          ).map((pill) => {
            const active = filter === pill.id;
            return (
              <button
                key={pill.id}
                type="button"
                aria-pressed={active}
                data-testid={`ledger-filter-${pill.id}`}
                onClick={() => setFilter(pill.id)}
                className={`min-h-tap min-w-tap rounded-lg border px-3 py-2 text-xs font-semibold transition-colors ${
                  active
                    ? "border-ink-primary bg-ink-primary text-surface"
                    : "border-hairline bg-subtle text-ink-secondary hover:bg-surface"
                }`}
              >
                {pill.label}
              </button>
            );
          })}
        </div>
      </div>

      {selectedBadge !== null && (
        <div
          role="status"
          aria-live="polite"
          data-testid="danger-badge-explanation-box"
          className="flex items-start justify-between gap-3 rounded-lg border border-hairline bg-subtle p-3.5 text-xs text-ink-primary"
        >
          <div className="space-y-0.5">
            <p className="font-bold">{DANGER_BADGE_META[selectedBadge].shortLabel}</p>
            <p className="text-ink-secondary">{DANGER_BADGE_EXPLANATIONS[selectedBadge]}</p>
          </div>
          <button
            type="button"
            onClick={() => setSelectedBadge(null)}
            className="min-h-tap min-w-tap shrink-0 rounded-md border border-hairline bg-surface px-3 py-1.5 font-semibold text-ink-secondary"
          >
            Got it
          </button>
        </div>
      )}

      {filtered.length === 0 ? (
        <div className="rounded-lg border border-hairline bg-subtle p-5 text-sm text-ink-secondary">
          No signals match this filter.
        </div>
      ) : (
        <>
          {/* Desktop semantic table (>= 768px) */}
          <div className="hidden overflow-x-auto md:block">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-hairline bg-subtle text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                  <th scope="col" className="px-3 py-2.5">
                    Signal &amp; Time
                  </th>
                  <th scope="col" className="px-3 py-2.5">
                    Status &amp; Warnings
                  </th>
                  <th scope="col" className="px-3 py-2.5 text-right">
                    Channel Claim
                  </th>
                  <th scope="col" className="px-3 py-2.5 text-right">
                    Actual (60s)
                  </th>
                  <th scope="col" className="px-3 py-2.5 text-right">
                    3:15 PM Hold
                  </th>
                  <th scope="col" className="px-3 py-2.5 text-right">
                    Receipt
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline">
                {filtered.map((row) => {
                  if (row.kind === "EMBARGOED_INTRADAY_TRADE") {
                    const unlockLabel = formatIstTime12h(row.embargo_until_ist);
                    const callType =
                      row.segment === "NSE_EQ" ? "Live stock call" : "Live option call";
                    return (
                      <tr
                        key={row.trade_id}
                        data-testid={`ledger-row-${row.trade_id}`}
                        className="bg-severity-embargo-bg"
                      >
                        <td className="px-3 py-3">
                          <div className="font-mono text-[11px] text-ink-muted tabular-nums">
                            {formatIstDateTime(row.signal_ts_ist)}
                          </div>
                          <div className="mt-0.5 flex items-center gap-1.5 font-semibold text-severity-embargo-ink tabular-nums">
                            <Lock className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                            <span>
                              {callType} · Hidden till {unlockLabel}
                            </span>
                          </div>
                        </td>
                        <td className="px-3 py-3" colSpan={4}>
                          <div className="space-y-1.5">
                            <span className="inline-flex items-center gap-1 rounded-full border border-severity-embargo-border bg-surface px-2.5 py-0.5 text-[11px] font-semibold text-severity-embargo-ink tabular-nums">
                              Details unlock at {unlockLabel} after market close
                            </span>
                            {row.danger_badges.length > 0 && (
                              <div className="flex flex-wrap gap-1">
                                {row.danger_badges.map((code) =>
                                  renderBadgeButton(code, row.trade_id),
                                )}
                              </div>
                            )}
                          </div>
                        </td>
                        <td className="px-3 py-3 text-right">
                          <span className="text-[11px] font-semibold text-severity-embargo-ink tabular-nums">
                            After {unlockLabel}
                          </span>
                        </td>
                      </tr>
                    );
                  }

                  return (
                    <tr
                      key={row.trade_id}
                      data-testid={`ledger-row-${row.trade_id}`}
                      className="hover:bg-subtle"
                    >
                      <td className="px-3 py-3 align-top">
                        <div className="font-mono text-[11px] text-ink-muted tabular-nums">
                          {formatIstDateTime(row.signal_ts_ist)}
                        </div>
                        <div className="mt-0.5 font-bold text-ink-primary">
                          {row.instrument_display}
                        </div>
                        <div className="mt-0.5 text-[11px] text-ink-muted tabular-nums">
                          Claimed {formatInr(row.claimed_entry_inr, { decimals: 2 })} · Actual{" "}
                          {row.realistic_fill_inr !== null
                            ? formatInr(row.realistic_fill_inr, { decimals: 2 })
                            : "No fill"}{" "}
                          · Qty {row.quantity}
                        </div>
                      </td>

                      <td className="px-3 py-3 align-top">
                        <div className="flex flex-wrap gap-1">
                          <span className="rounded-full border border-hairline bg-subtle px-2.5 py-0.5 text-[11px] font-semibold text-ink-secondary">
                            {formatExecutionStatusLabel(row.execution_status)}
                          </span>
                          {row.is_edited_after_post && (
                            <span className="rounded-full border border-severity-critical-border bg-severity-critical-bg px-2.5 py-0.5 text-[11px] font-semibold text-severity-critical-ink">
                              Edited after entry
                            </span>
                          )}
                          {row.is_deleted_by_admin && (
                            <span className="rounded-full border border-severity-critical-border bg-severity-critical-bg px-2.5 py-0.5 text-[11px] font-semibold text-severity-critical-ink">
                              Deleted by admin
                            </span>
                          )}
                          {row.is_disputed_parse && (
                            <span className="rounded-full border border-severity-warning-border bg-severity-warning-bg px-2.5 py-0.5 text-[11px] font-semibold text-severity-warning-ink">
                              Note attached
                            </span>
                          )}
                        </div>
                        {row.danger_badges.length > 0 && (
                          <div className="mt-1.5 flex flex-wrap gap-1">
                            {row.danger_badges.map((code) =>
                              renderBadgeButton(code, row.trade_id),
                            )}
                          </div>
                        )}
                      </td>

                      <td
                        className={`px-3 py-3 text-right align-top font-mono font-semibold tabular-nums ${pnlColorClass(row.claimed_pnl_inr)}`}
                      >
                        {formatPnlInr(row.claimed_pnl_inr)}
                      </td>
                      <td
                        className={`px-3 py-3 text-right align-top font-mono font-bold tabular-nums ${pnlColorClass(row.realistic_net_pnl_inr)}`}
                      >
                        {formatPnlInr(row.realistic_net_pnl_inr)}
                      </td>
                      <td
                        className={`px-3 py-3 text-right align-top font-mono font-semibold tabular-nums ${pnlColorClass(row.forgot_1515_net_pnl_inr)}`}
                      >
                        {formatPnlInr(row.forgot_1515_net_pnl_inr)}
                      </td>
                      <td className="px-3 py-3 text-right align-top">
                        <button
                          type="button"
                          data-testid={`inspect-proof-${row.trade_id}`}
                          onClick={(e) => onInspectProof(row.trade_id, e.currentTarget)}
                          className="min-h-tap min-w-tap inline-flex items-center justify-center gap-1.5 rounded-lg border border-hairline bg-surface px-3 py-2 text-xs font-semibold text-ink-primary hover:bg-subtle"
                        >
                          <Receipt className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                          <span>Proof</span>
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Mobile stacked cards (< 768px, zero horizontal overflow at 360px-390px) */}
          <div className="flex flex-col gap-3 md:hidden">
            {filtered.map((row) => {
              if (row.kind === "EMBARGOED_INTRADAY_TRADE") {
                const unlockLabel = formatIstTime12h(row.embargo_until_ist);
                const callType =
                  row.segment === "NSE_EQ" ? "Live stock call" : "Live option call";
                return (
                  <article
                    key={row.trade_id}
                    data-testid={`mobile-ledger-card-${row.trade_id}`}
                    className="space-y-2 rounded-lg border border-severity-embargo-border bg-severity-embargo-bg p-3.5 text-severity-embargo-ink"
                  >
                    <div className="flex items-center justify-between gap-2 font-mono text-[11px] tabular-nums">
                      <span>{formatIstDateTime(row.signal_ts_ist)}</span>
                      <span className="font-semibold">Hidden (Live)</span>
                    </div>
                    <p className="flex items-center gap-1.5 text-sm font-bold tabular-nums">
                      <Lock className="h-4 w-4 shrink-0" aria-hidden="true" />
                      <span>
                        {callType} · Hidden till {unlockLabel}
                      </span>
                    </p>
                  </article>
                );
              }

              return (
                <article
                  key={row.trade_id}
                  data-testid={`mobile-ledger-card-${row.trade_id}`}
                  className="space-y-3 rounded-lg border border-hairline bg-subtle p-3.5"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <p className="font-mono text-[11px] text-ink-muted tabular-nums">
                        {formatIstDateTime(row.signal_ts_ist)}
                      </p>
                      <h3 className="text-sm font-bold text-ink-primary">
                        {row.instrument_display}
                      </h3>
                    </div>
                    <span className="rounded-full border border-hairline bg-surface px-2.5 py-0.5 text-[11px] font-semibold text-ink-secondary">
                      {formatExecutionStatusLabel(row.execution_status)}
                    </span>
                  </div>

                  <div className="flex flex-wrap gap-1">
                    {row.is_edited_after_post && (
                      <span className="rounded-full border border-severity-critical-border bg-severity-critical-bg px-2.5 py-0.5 text-[11px] font-semibold text-severity-critical-ink">
                        Edited after entry
                      </span>
                    )}
                    {row.is_deleted_by_admin && (
                      <span className="rounded-full border border-severity-critical-border bg-severity-critical-bg px-2.5 py-0.5 text-[11px] font-semibold text-severity-critical-ink">
                        Deleted by admin
                      </span>
                    )}
                    {row.danger_badges.map((code) =>
                      renderBadgeButton(code, `mob-${row.trade_id}`),
                    )}
                  </div>

                  <div className="grid grid-cols-3 gap-2 rounded-lg border border-hairline bg-surface p-2.5 text-xs">
                    <div>
                      <span className="block text-[10px] text-ink-muted">Claimed</span>
                      <strong
                        className={`font-mono tabular-nums ${pnlColorClass(row.claimed_pnl_inr)}`}
                      >
                        {formatPnlInr(row.claimed_pnl_inr)}
                      </strong>
                    </div>
                    <div>
                      <span className="block text-[10px] text-ink-muted">Actual</span>
                      <strong
                        className={`font-mono tabular-nums ${pnlColorClass(row.realistic_net_pnl_inr)}`}
                      >
                        {formatPnlInr(row.realistic_net_pnl_inr)}
                      </strong>
                    </div>
                    <div>
                      <span className="block text-[10px] text-ink-muted">3:15 PM</span>
                      <strong
                        className={`font-mono tabular-nums ${pnlColorClass(row.forgot_1515_net_pnl_inr)}`}
                      >
                        {formatPnlInr(row.forgot_1515_net_pnl_inr)}
                      </strong>
                    </div>
                  </div>

                  <button
                    type="button"
                    onClick={(e) => onInspectProof(row.trade_id, e.currentTarget)}
                    className="min-h-tap min-w-tap flex w-full items-center justify-center gap-2 rounded-lg border border-hairline bg-surface px-4 py-2.5 text-xs font-semibold text-ink-primary"
                  >
                    <Receipt className="h-4 w-4 shrink-0" aria-hidden="true" />
                    <span>Proof</span>
                  </button>
                </article>
              );
            })}
          </div>
        </>
      )}
    </section>
  );
}
