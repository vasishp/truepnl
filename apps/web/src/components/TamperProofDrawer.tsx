"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  FileWarning,
  Lock,
  RefreshCw,
  ShieldCheck,
  X,
} from "lucide-react";
import type { TradeTamperAndCostProof } from "@truepnl/contracts";
import { assertNeverUiState, type UiScreenState } from "../../tokens/ui-states";
import {
  formatInr,
  formatIstTime12h,
  formatPnlInr,
  pnlColorClass,
  shortenSha256,
} from "../lib/formatters";
import { formatExecutionStatusLabel } from "../lib/bns356-copy";

export interface TamperProofDrawerProps {
  readonly isOpen: boolean;
  readonly onClose: () => void;
  readonly screenState: UiScreenState<TradeTamperAndCostProof>;
  readonly returnFocusEl?: HTMLElement | null;
  readonly onRetry?: () => void;
  readonly onSubmitDisputeNote?: (note: string) => Promise<void> | void;
  readonly isSubmittingDispute?: boolean;
}

type ProofEventItem = TradeTamperAndCostProof["events"][number];

function formatEventHeading(ev: ProofEventItem): string {
  const time12h = formatIstTime12h(ev.observed_at_ist);
  switch (ev.event_type) {
    case "MESSAGE_CREATED":
      return `Original post · ${time12h}`;
    case "MESSAGE_EDITED":
      return `Edited post · ${time12h}`;
    case "MESSAGE_DELETED":
      return `Deleted by admin · ${time12h}`;
    default:
      return `${ev.event_type} · ${time12h}`;
  }
}

export function TamperProofDrawer({
  isOpen,
  onClose,
  screenState,
  returnFocusEl,
  onRetry,
  onSubmitDisputeNote,
  isSubmittingDispute = false,
}: TamperProofDrawerProps): React.JSX.Element | null {
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const closeBtnRef = useRef<HTMLButtonElement | null>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);

  const [disputeDraft, setDisputeDraft] = useState<string>("");
  const [disputeValidationErr, setDisputeValidationErr] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) return undefined;

    const active = document.activeElement;
    if (active instanceof HTMLElement) {
      previousFocusRef.current = active;
    }

    closeBtnRef.current?.focus();

    const handleKeyDown = (e: KeyboardEvent): void => {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
        return;
      }
      if (e.key === "Tab" && dialogRef.current !== null) {
        const focusable = dialogRef.current.querySelectorAll<HTMLElement>(
          'button:not([disabled]), summary, textarea:not([disabled]), input:not([disabled]), [tabindex]:not([tabindex="-1"])',
        );
        if (focusable.length === 0) return;
        const first = focusable[0];
        const last = focusable[focusable.length - 1];
        if (e.shiftKey && document.activeElement === first && last !== undefined) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last && first !== undefined) {
          e.preventDefault();
          first.focus();
        }
      }
    };

    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      const candidate = returnFocusEl ?? previousFocusRef.current;
      if (candidate) {
        if (candidate.isConnected) {
          candidate.focus();
        } else {
          const testId = candidate.getAttribute("data-testid");
          if (testId) {
            document.querySelector<HTMLElement>(`[data-testid="${testId}"]`)?.focus();
          }
        }
      }
    };
  }, [isOpen, onClose, returnFocusEl]);

  if (!isOpen) {
    return null;
  }

  const handleDisputeSubmit = async (e: React.FormEvent<HTMLFormElement>): Promise<void> => {
    e.preventDefault();
    const trimmed = disputeDraft.trim();
    if (trimmed.length < 10 || trimmed.length > 500) {
      setDisputeValidationErr("Note must be between 10 and 500 characters.");
      return;
    }
    setDisputeValidationErr(null);
    await onSubmitDisputeNote?.(trimmed);
    setDisputeDraft("");
  };

  const renderProofBody = (proof: TradeTamperAndCostProof): React.JSX.Element => {
    const createdEvent = proof.events.find((ev) => ev.event_type === "MESSAGE_CREATED");
    const mutatedEvents = proof.events.filter(
      (ev) => ev.event_type === "MESSAGE_EDITED" || ev.event_type === "MESSAGE_DELETED",
    );
    const latestMutated = mutatedEvents[mutatedEvents.length - 1];
    const costs = proof.cost_breakdown;

    const allStatutoryItems = [
      { label: "Brokerage", val: costs.brokerage_inr },
      { label: "Securities Transaction Tax (STT)", val: costs.stt_inr },
      { label: "Exchange Turnover Fees", val: costs.exchange_txn_inr },
      { label: "SEBI Charges", val: costs.sebi_turnover_inr },
      { label: "GST (18%)", val: costs.gst_inr },
      { label: "Stamp Duty", val: costs.stamp_duty_inr },
      { label: "Auto-Square-Off / DP Charges", val: costs.ancillary_dp_rms_inr },
    ] as const;

    const nonZeroStatutoryItems = allStatutoryItems.filter((item) => Math.abs(item.val) >= 0.005);
    const visibleStatutoryItems =
      nonZeroStatutoryItems.length > 0 ? nonZeroStatutoryItems : allStatutoryItems.slice(0, 3);
    const totalDragInr = costs.total_cost_inr + costs.slippage_inr;

    return (
      <div className="space-y-5">
        <div className="rounded-xl border border-hairline bg-subtle p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-base font-bold text-ink-primary">{proof.instrument_display}</h3>
            <span className="rounded-full border border-hairline bg-surface px-2.5 py-0.5 text-xs font-semibold text-ink-secondary">
              {formatExecutionStatusLabel(proof.execution_status)}
            </span>
          </div>

          <div className="mt-3 grid grid-cols-3 gap-2 border-t border-hairline pt-3 text-xs">
            <div>
              <span className="block text-ink-muted">Channel Claim</span>
              <strong className={`font-mono tabular-nums ${pnlColorClass(proof.claimed_pnl_inr)}`}>
                {formatPnlInr(proof.claimed_pnl_inr)}
              </strong>
            </div>
            <div>
              <span className="block text-ink-muted">Actual (60s)</span>
              <strong
                className={`font-mono tabular-nums ${pnlColorClass(proof.realistic_60s_net_pnl_inr)}`}
              >
                {formatPnlInr(proof.realistic_60s_net_pnl_inr)}
              </strong>
            </div>
            <div>
              <span className="block text-ink-muted">3:15 PM Hold</span>
              <strong
                className={`font-mono tabular-nums ${pnlColorClass(proof.forgot_1515_net_pnl_inr)}`}
              >
                {formatPnlInr(proof.forgot_1515_net_pnl_inr)}
              </strong>
            </div>
          </div>
        </div>

        {proof.noforwards_active && (
          <div
            data-testid="noforwards-mask-notice"
            className="flex items-start gap-2.5 rounded-lg border border-severity-warning-border bg-severity-warning-bg p-3.5 text-xs leading-relaxed text-severity-warning-ink"
          >
            <FileWarning className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <p>
              Telegram copy-protection is active on this private channel, so message text is hidden
              while timestamps, edits, and deletions are verified.
            </p>
          </div>
        )}

        {createdEvent !== undefined && latestMutated !== undefined && (
          <div data-testid="side-by-side-tamper-diff" className="space-y-2">
            <h4 className="text-xs font-bold text-ink-primary">Before &amp; After Post Change</h4>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="rounded-lg border border-severity-verified-border bg-severity-verified-bg p-3 text-xs text-severity-verified-ink">
                <p className="font-bold tabular-nums">{formatEventHeading(createdEvent)}</p>
                {!proof.noforwards_active && createdEvent.raw_text_or_masked && (
                  <p className="mt-1.5 break-words font-mono">{createdEvent.raw_text_or_masked}</p>
                )}
              </div>
              <div className="rounded-lg border border-severity-critical-border bg-severity-critical-bg p-3 text-xs text-severity-critical-ink">
                <p className="font-bold tabular-nums">{formatEventHeading(latestMutated)}</p>
                {!proof.noforwards_active && (
                  <p className="mt-1.5 break-words font-mono">
                    {latestMutated.event_type === "MESSAGE_DELETED"
                      ? "Message deleted by channel admin after posting"
                      : (latestMutated.raw_text_or_masked ?? "")}
                  </p>
                )}
              </div>
            </div>
          </div>
        )}

        <div className="space-y-2">
          <h4 className="text-xs font-bold text-ink-primary">
            Fees &amp; Slippage Breakdown
          </h4>
          <div className="overflow-hidden rounded-lg border border-hairline">
            <table className="w-full border-collapse text-xs">
              <tbody className="divide-y divide-hairline">
                {visibleStatutoryItems.map((item) => (
                  <tr key={item.label}>
                    <td className="px-3 py-2 text-ink-secondary">{item.label}</td>
                    <td className="px-3 py-2 text-right font-mono text-ink-primary tabular-nums">
                      {formatInr(item.val, { decimals: 2 })}
                    </td>
                  </tr>
                ))}
                <tr className="bg-subtle font-semibold">
                  <td className="px-3 py-2 text-ink-primary">Brokerage &amp; Statutory Taxes</td>
                  <td className="px-3 py-2 text-right font-mono text-ink-primary tabular-nums">
                    {formatInr(costs.total_cost_inr, { decimals: 2 })}
                  </td>
                </tr>
                <tr>
                  <td className="px-3 py-2 text-ink-secondary">
                    Entry &amp; Exit Spread Slippage
                  </td>
                  <td className="px-3 py-2 text-right font-mono text-ink-primary tabular-nums">
                    {formatInr(costs.slippage_inr, { decimals: 2 })}
                  </td>
                </tr>
                <tr className="bg-subtle font-bold">
                  <td className="px-3 py-2.5 text-ink-primary">Total Execution &amp; Tax Drag</td>
                  <td className="px-3 py-2.5 text-right font-mono text-ink-primary tabular-nums">
                    {formatInr(totalDragInr, { decimals: 2 })}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div className="space-y-2">
          <h4 className="text-xs font-bold text-ink-primary">
            Message History ({proof.events.length})
          </h4>
          {proof.events.length === 0 ? (
            <p className="text-xs text-ink-muted">No message events recorded for this trade.</p>
          ) : (
            <ol className="space-y-2">
              {proof.events.map((ev) => (
                <li
                  key={ev.event_id}
                  className="rounded-lg border border-hairline bg-surface p-3 text-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-bold text-ink-primary tabular-nums">
                      {formatEventHeading(ev)}
                    </span>
                    <span className="text-[11px] font-medium text-ink-muted">
                      Step #{ev.seq_no}
                    </span>
                  </div>
                  {!proof.noforwards_active && (
                    <p className="mt-1.5 break-words font-mono text-ink-secondary">
                      {ev.event_type === "MESSAGE_DELETED"
                        ? "Deleted by channel admin"
                        : (ev.raw_text_or_masked ?? "No text")}
                    </p>
                  )}
                </li>
              ))}
            </ol>
          )}
        </div>

        <details
          data-testid="crypto-hashes-details"
          className="rounded-lg border border-hairline bg-subtle text-xs"
        >
          <summary className="min-h-tap flex cursor-pointer items-center gap-2 px-3.5 py-2.5 font-semibold text-ink-primary">
            <ShieldCheck
              className="h-4 w-4 shrink-0 text-severity-verified-ink"
              aria-hidden="true"
            />
            <span>Technical SHA-256 &amp; Merkle Hashes (Verified)</span>
          </summary>
          <div className="space-y-2.5 border-t border-hairline px-3.5 py-3 font-mono text-[11px] text-ink-secondary">
            <p className="break-all">Trade ID: {proof.trade_id}</p>
            <p className="break-all">Merkle Root: {proof.merkle_root_sha256}</p>
            {proof.merkle_siblings.length > 0 && (
              <ul className="space-y-1 text-ink-muted">
                {proof.merkle_siblings.map((sib, idx) => (
                  <li key={`${sib.position}-${idx}`}>
                    Sibling #{idx + 1} ({sib.position}): {shortenSha256(sib.hash_hex)}
                  </li>
                ))}
              </ul>
            )}
            {proof.events.length > 0 && (
              <ul className="space-y-1 border-t border-hairline pt-2 text-ink-muted">
                {proof.events.map((ev) => (
                  <li key={`hash-${ev.event_id}`}>
                    Step #{ev.seq_no}: prev {shortenSha256(ev.prev_event_hash)} · sha256{" "}
                    {shortenSha256(ev.event_sha256)}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </details>

        <div className="space-y-3 rounded-lg border border-hairline bg-surface p-4">
          <h4 className="text-xs font-bold text-ink-primary">Trade Review Notes</h4>
          <p className="text-xs text-ink-muted">
            Add a note if the message wording was ambiguous. Original paper-trade numbers stay
            unchanged.
          </p>

          {proof.dispute_notes.length > 0 && (
            <ul className="space-y-1.5 rounded border border-hairline bg-subtle p-2.5 text-xs text-ink-secondary">
              {proof.dispute_notes.map((note, idx) => (
                <li key={idx} className="flex items-start gap-1.5">
                  <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span>{note}</span>
                </li>
              ))}
            </ul>
          )}

          {onSubmitDisputeNote && (
            <form onSubmit={(e) => void handleDisputeSubmit(e)} className="space-y-2">
              <label
                htmlFor="dispute-note-textarea"
                className="block text-xs font-medium text-ink-secondary"
              >
                Explain the parse discrepancy (10 to 500 characters)
              </label>
              <textarea
                id="dispute-note-textarea"
                rows={3}
                minLength={10}
                maxLength={500}
                value={disputeDraft}
                onChange={(e) => setDisputeDraft(e.target.value)}
                placeholder="Example: Message text referred to next-week expiry contract rather than current weekly."
                className="w-full rounded-lg border border-hairline bg-surface p-2.5 text-xs text-ink-primary"
              />
              {disputeValidationErr && (
                <p role="alert" className="text-xs font-medium text-severity-critical-ink">
                  {disputeValidationErr}
                </p>
              )}
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-[11px] text-ink-muted tabular-nums">
                  {disputeDraft.trim().length}/500
                </span>
                <button
                  type="submit"
                  disabled={isSubmittingDispute}
                  data-testid="submit-dispute-btn"
                  className="min-h-tap min-w-tap rounded-lg bg-ink-primary px-4 py-2 text-xs font-semibold text-surface disabled:opacity-60"
                >
                  {isSubmittingDispute ? "Saving..." : "Save Note"}
                </button>
              </div>
            </form>
          )}
        </div>
      </div>
    );
  };

  const renderStateBody = (): React.JSX.Element => {
    switch (screenState.kind) {
      case "loading":
        return (
          <div
            role="status"
            aria-live="polite"
            data-testid="proof-state-loading"
            className="space-y-4"
          >
            <p className="text-xs font-medium text-ink-muted">Loading trade receipt...</p>
            <div className="h-24 animate-pulse rounded-lg bg-subtle" />
            <div className="h-40 animate-pulse rounded-lg bg-subtle" />
          </div>
        );

      case "stale_or_embargoed":
        return (
          <div
            role="status"
            aria-live="polite"
            data-testid="proof-state-embargoed"
            className="rounded-lg border border-severity-embargo-border bg-severity-embargo-bg p-4 text-severity-embargo-ink"
          >
            <div className="flex items-start gap-2.5">
              <Lock className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
              <div className="space-y-1 text-xs">
                <p className="font-bold">Hidden until market close</p>
                <p>
                  Live option details unlock at {screenState.embargoLiftsAtIst} after market close.
                </p>
              </div>
            </div>
          </div>
        );

      case "error":
        return (
          <div
            role="alert"
            data-testid="proof-state-error"
            className="space-y-3 rounded-lg border border-severity-critical-border bg-severity-critical-bg p-4 text-severity-critical-ink"
          >
            <div className="flex items-start gap-2.5 text-xs">
              <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
              <div>
                <p className="font-bold">Could not load trade receipt</p>
                <p className="mt-1">{screenState.message}</p>
              </div>
            </div>
            {onRetry && (
              <button
                type="button"
                onClick={onRetry}
                className="min-h-tap min-w-tap inline-flex items-center gap-1.5 rounded-lg border border-severity-critical-ink bg-surface px-3.5 py-2 text-xs font-semibold"
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Try Again</span>
              </button>
            )}
          </div>
        );

      case "empty":
        return (
          <div
            role="status"
            data-testid="proof-state-empty"
            className="rounded-lg border border-hairline bg-subtle p-4 text-xs text-ink-secondary"
          >
            <p className="font-bold text-ink-primary">No trade executed</p>
            <p className="mt-1">
              {screenState.message ?? "This signal was skipped before any market order filled."}
            </p>
          </div>
        );

      case "disputed_or_partial":
        return (
          <div data-testid="proof-state-disputed" className="space-y-4">
            {screenState.reasons.length > 0 && (
              <div className="rounded-lg border border-severity-warning-border bg-severity-warning-bg p-3 text-xs text-severity-warning-ink">
                <p className="font-semibold">{screenState.reasons.join(" ")}</p>
              </div>
            )}
            {renderProofBody(screenState.data)}
          </div>
        );

      case "populated":
        return <div data-testid="proof-state-populated">{renderProofBody(screenState.data)}</div>;

      default:
        return assertNeverUiState(screenState);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/50 backdrop-blur-[1px]">
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="tamper-proof-drawer-title"
        data-testid="tamper-proof-drawer"
        className="flex h-full w-full max-w-xl flex-col border-l border-hairline bg-surface shadow-2xl"
      >
        <div className="flex items-center justify-between border-b border-hairline px-5 py-4">
          <h2 id="tamper-proof-drawer-title" className="text-base font-bold text-ink-primary">
            Trade Receipt &amp; Message Proof
          </h2>
          <button
            ref={closeBtnRef}
            type="button"
            aria-label="Close proof drawer"
            data-testid="close-proof-drawer-btn"
            onClick={onClose}
            className="min-h-tap min-w-tap inline-flex items-center justify-center rounded-lg border border-hairline bg-subtle text-ink-primary hover:bg-surface"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5">{renderStateBody()}</div>
      </div>
    </div>
  );
}
