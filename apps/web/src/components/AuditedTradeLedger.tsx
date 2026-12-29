"use client";

import React, { useState } from "react";
import { Eye, Info, Lock } from "lucide-react";
import type { AuditedTradeRow, DangerBadgeCode, TradeId } from "@truepnl/contracts";
import {
  formatInr,
  formatIstDateTime,
  formatSignedInr,
} from "../lib/formatters";
import {
  DANGER_BADGE_EXPLANATIONS,
  DANGER_BADGE_META,
  formatExecutionStatusLabel,
} from "../lib/bns356-copy";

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
        className={`min-h-tap min-w-tap inline-flex items-center gap-1 rounded border px-2.5 py-2 text-left font-mono text-[11px] font-semibold ${toneClass}`}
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
            Audited Signal & Execution Ledger
          </h2>
          <p className="text-xs text-ink-muted">
            Click any options danger badge for a plain-English explanation or inspect raw SHA-256
            proof
          </p>
        </div>

        <div
          role="group"
          aria-label="Filter trade ledger rows"
          className="flex flex-wrap gap-1.5"
        >
          {(
            [
              { id: "ALL", label: `All (${trades.length})` },
              { id: "SETTLED", label: "Settled Fills" },
              { id: "TAMPERED", label: "Edited / Deleted" },
              { id: "EMBARGOED", label: "15:45 IST Embargo" },
              { id: "QUARANTINED", label: "Quarantined" },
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
            <p className="font-mono font-bold">
              [{selectedBadge}] {DANGER_BADGE_META[selectedBadge].shortLabel}
            </p>
            <p className="text-ink-secondary">{DANGER_BADGE_EXPLANATIONS[selectedBadge]}</p>
          </div>
          <button
            type="button"
            onClick={() => setSelectedBadge(null)}
            className="min-h-tap min-w-tap shrink-0 rounded-md border border-hairline bg-surface px-3 py-1.5 font-semibold text-ink-secondary"
          >
            Dismiss
          </button>
        </div>
      )}

      {filtered.length === 0 ? (
        <div className="rounded-lg border border-hairline bg-subtle p-5 text-sm text-ink-secondary">
          Zero trade rows match the selected ledger filter.
        </div>
      ) : (
        <>
          {/* Desktop semantic table (>= 768px) */}
          <div className="hidden overflow-x-auto md:block">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-hairline bg-subtle font-mono uppercase tracking-wider text-ink-muted">
                  <th scope="col" className="px-3 py-2.5">
                    Signal Time / Instrument
                  </th>
                  <th scope="col" className="px-3 py-2.5">
                    Status & Tamper Flags
                  </th>
                  <th scope="col" className="px-3 py-2.5 text-right">
                    Claimed P&amp;L
                  </th>
                  <th scope="col" className="px-3 py-2.5 text-right">
                    Realistic Net
                  </th>
                  <th scope="col" className="px-3 py-2.5 text-right">
                    Forgot 15:15
                  </th>
                  <th scope="col" className="px-3 py-2.5 text-right">
                    Proof
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline">
                {filtered.map((row) => {
                  if (row.kind === "EMBARGOED_INTRADAY_TRADE") {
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
                          <div className="mt-0.5 flex items-center gap-1.5 font-semibold text-severity-embargo-ink">
                            <Lock className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                            <span>[REDACTED STRIKE] ({row.segment})</span>
                          </div>
                        </td>
                        <td className="px-3 py-3" colSpan={4}>
                          <div className="space-y-1.5">
                            <span className="inline-flex items-center gap-1 rounded border border-severity-embargo-border bg-severity-embargo-bg px-2 py-0.5 font-mono text-[11px] font-bold text-severity-embargo-ink tabular-nums">
                              [15:45 IST EMBARGO] Unlocks {formatIstDateTime(row.embargo_until_ist)}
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
                          <span className="font-mono text-[11px] font-semibold text-severity-embargo-ink">
                            Locked &lt; 15:45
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
                        <div className="mt-0.5 font-mono text-[11px] text-ink-muted tabular-nums">
                          Entry {formatInr(row.claimed_entry_inr, { decimals: 2 })} | Fill{" "}
                          {row.realistic_fill_inr !== null
                            ? formatInr(row.realistic_fill_inr, { decimals: 2 })
                            : "None"}{" "}
                          | Qty {row.quantity}
                        </div>
                      </td>

                      <td className="px-3 py-3 align-top">
                        <div className="flex flex-wrap gap-1">
                          <span className="rounded border border-hairline bg-subtle px-2 py-0.5 font-mono text-[11px] font-semibold text-ink-secondary">
                            {formatExecutionStatusLabel(row.execution_status)}
                          </span>
                          {row.is_edited_after_post && (
                            <span className="rounded border border-severity-critical-border bg-severity-critical-bg px-2 py-0.5 font-mono text-[11px] font-bold text-severity-critical-ink">
                              [EDITED POST-ENTRY]
                            </span>
                          )}
                          {row.is_deleted_by_admin && (
                            <span className="rounded border border-severity-critical-border bg-severity-critical-bg px-2 py-0.5 font-mono text-[11px] font-bold text-severity-critical-ink">
                              [DELETED BY ADMIN]
                            </span>
                          )}
                          {row.is_disputed_parse && (
                            <span className="rounded border border-severity-warning-border bg-severity-warning-bg px-2 py-0.5 font-mono text-[11px] font-semibold text-severity-warning-ink">
                              [DISPUTED PARSE]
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

                      <td className="px-3 py-3 text-right align-top font-mono font-semibold text-ink-secondary tabular-nums">
                        {formatSignedInr(row.claimed_pnl_inr)}
                      </td>
                      <td
                        className={`px-3 py-3 text-right align-top font-mono font-bold tabular-nums ${
                          row.realistic_net_pnl_inr >= 0
                            ? "text-chart-realistic-pos"
                            : "text-chart-realistic-neg"
                        }`}
                      >
                        {formatSignedInr(row.realistic_net_pnl_inr)}
                      </td>
                      <td className="px-3 py-3 text-right align-top font-mono font-semibold text-chart-forgot tabular-nums">
                        {formatSignedInr(row.forgot_1515_net_pnl_inr)}
                      </td>
                      <td className="px-3 py-3 text-right align-top">
                        <button
                          type="button"
                          data-testid={`inspect-proof-${row.trade_id}`}
                          onClick={(e) => onInspectProof(row.trade_id, e.currentTarget)}
                          className="min-h-tap min-w-tap inline-flex items-center gap-1.5 rounded-lg border border-hairline bg-surface px-3 py-2 text-xs font-semibold text-ink-primary hover:bg-subtle"
                        >
                          <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>Inspect Proof</span>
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
                return (
                  <article
                    key={row.trade_id}
                    data-testid={`mobile-ledger-card-${row.trade_id}`}
                    className="space-y-2 rounded-lg border border-severity-embargo-border bg-severity-embargo-bg p-3.5 text-severity-embargo-ink"
                  >
                    <div className="flex items-center justify-between gap-2 font-mono text-[11px] tabular-nums">
                      <span>{formatIstDateTime(row.signal_ts_ist)}</span>
                      <span className="font-bold">[15:45 IST EMBARGO]</span>
                    </div>
                    <p className="flex items-center gap-1.5 text-sm font-bold">
                      <Lock className="h-4 w-4 shrink-0" aria-hidden="true" />
                      <span>Active {row.segment} Strike Redacted</span>
                    </p>
                    <p className="text-xs tabular-nums">
                      Unlocks at {formatIstDateTime(row.embargo_until_ist)}.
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
                    <span className="rounded border border-hairline bg-surface px-2 py-0.5 font-mono text-[11px] font-semibold text-ink-secondary">
                      {formatExecutionStatusLabel(row.execution_status)}
                    </span>
                  </div>

                  <div className="flex flex-wrap gap-1">
                    {row.is_edited_after_post && (
                      <span className="rounded border border-severity-critical-border bg-severity-critical-bg px-2 py-0.5 font-mono text-[11px] font-bold text-severity-critical-ink">
                        [EDITED POST-ENTRY]
                      </span>
                    )}
                    {row.is_deleted_by_admin && (
                      <span className="rounded border border-severity-critical-border bg-severity-critical-bg px-2 py-0.5 font-mono text-[11px] font-bold text-severity-critical-ink">
                        [DELETED BY ADMIN]
                      </span>
                    )}
                    {row.danger_badges.map((code) =>
                      renderBadgeButton(code, `mob-${row.trade_id}`),
                    )}
                  </div>

                  <div className="grid grid-cols-3 gap-2 rounded border border-hairline bg-surface p-2.5 text-xs">
                    <div>
                      <span className="block text-[10px] text-ink-muted">Claimed</span>
                      <strong className="font-mono text-ink-secondary tabular-nums">
                        {formatSignedInr(row.claimed_pnl_inr)}
                      </strong>
                    </div>
                    <div>
                      <span className="block text-[10px] text-ink-muted">Realistic</span>
                      <strong
                        className={`font-mono tabular-nums ${
                          row.realistic_net_pnl_inr >= 0
                            ? "text-chart-realistic-pos"
                            : "text-chart-realistic-neg"
                        }`}
                      >
                        {formatSignedInr(row.realistic_net_pnl_inr)}
                      </strong>
                    </div>
                    <div>
                      <span className="block text-[10px] text-ink-muted">Forgot</span>
                      <strong className="font-mono text-chart-forgot tabular-nums">
                        {formatSignedInr(row.forgot_1515_net_pnl_inr)}
                      </strong>
                    </div>
                  </div>

                  <button
                    type="button"
                    onClick={(e) => onInspectProof(row.trade_id, e.currentTarget)}
                    className="min-h-tap flex w-full items-center justify-center gap-2 rounded-lg border border-hairline bg-surface px-4 py-2.5 text-xs font-semibold text-ink-primary"
                  >
                    <Eye className="h-4 w-4" aria-hidden="true" />
                    <span>Inspect Proof</span>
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
