"use client";

import React, { useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  FileWarning,
  Lock,
  RefreshCw,
  Send,
  ShieldAlert,
} from "lucide-react";
import {
  BOT_CHECK_PRESETS,
  DEFAULT_LOCAL_REF_CLOCK_IST,
  type BotCheckPreset,
  type BotForwardCheckRequest,
  type BotQuickCheckResponse,
  type DangerBadgeCode,
} from "@truepnl/contracts";
import { assertNeverUiState, type UiScreenState } from "../../tokens/ui-states";
import {
  formatInr,
  formatIstTime12h,
  formatPnlInr,
  pnlColorClass,
} from "../lib/formatters";
import {
  DANGER_BADGE_EXPLANATIONS,
  DANGER_BADGE_META,
  STATUTORY_DISCLAIMER_TEXT,
  formatExecutionStatusLabel,
  formatSebiStatusBadge,
} from "../lib/bns356-copy";

export interface BotQuickCheckPanelProps {
  readonly screenState: UiScreenState<BotQuickCheckResponse>;
  readonly onSubmitCheck: (request: BotForwardCheckRequest) => Promise<void> | void;
  readonly onReset?: () => void;
  readonly evalClockIst?: string;
  readonly defaultForwardDateIst?: string;
  readonly hideInlineDisclaimer?: boolean;
}

const CORE_PRESETS = BOT_CHECK_PRESETS.filter((p) => p.group === "CORE_BLUEPRINT");
const CORPUS_PRESETS = BOT_CHECK_PRESETS.filter((p) => p.group === "REAL_CORPUS");

const SCAM_FLAG_LABELS: Readonly<Record<string, string>> = {
  MALICIOUS_APK_BINARY: "Android APK file alert",
  NON_VALID_UPI_HANDLE: "Personal UPI handle",
  SEBI_IMPERSONATION_MISMATCH: "Unverified SEBI ID",
  VIP_PAYWALL_FUNNEL: "Paid VIP funnel",
  ACCOUNT_HANDLING_PROFIT_SHARE: "Account-handling pitch",
  COORDINATED_BULK_PUMP: "Bulk buy-now alert",
  GUARANTEED_RETURN_CLAIM: "Guaranteed-profit pitch",
};

function formatScamFlagLabel(flag: string): string {
  const mapped = SCAM_FLAG_LABELS[flag];
  if (mapped !== undefined) {
    return mapped;
  }
  return flag
    .toLowerCase()
    .split("_")
    .map((w) => (w.length > 0 ? `${w[0]?.toUpperCase() ?? ""}${w.slice(1)}` : ""))
    .join(" ");
}

export function BotQuickCheckPanel({
  screenState,
  onSubmitCheck,
  onReset,
  evalClockIst,
  defaultForwardDateIst = DEFAULT_LOCAL_REF_CLOCK_IST,
  hideInlineDisclaimer = false,
}: BotQuickCheckPanelProps): React.JSX.Element {
  const [rawText, setRawText] = useState<string>("");
  const [sourceChannelTitle, setSourceChannelTitle] = useState<string>("");
  const [forwardDateIst, setForwardDateIst] = useState<string>(defaultForwardDateIst);
  const [activePresetId, setActivePresetId] = useState<string | null>(null);

  const handleSelectPreset = (preset: BotCheckPreset): void => {
    setActivePresetId(preset.preset_id);
    setRawText(preset.raw_text);
    setSourceChannelTitle(preset.source_channel_title ?? "");
    setForwardDateIst(preset.forward_date_ist);
    void onSubmitCheck({
      raw_text: preset.raw_text,
      forward_date_ist: preset.forward_date_ist,
      source_channel_title: preset.source_channel_title,
      ...(evalClockIst !== undefined ? { eval_clock_ist: evalClockIst } : {}),
    });
  };

  const handleFormSubmit = (e: React.FormEvent<HTMLFormElement>): void => {
    e.preventDefault();
    const trimmed = rawText.trim();
    if (!trimmed) return;
    void onSubmitCheck({
      raw_text: trimmed,
      forward_date_ist: forwardDateIst,
      source_channel_title: sourceChannelTitle.trim() ? sourceChannelTitle.trim() : null,
      ...(evalClockIst !== undefined ? { eval_clock_ist: evalClockIst } : {}),
    });
  };

  const renderDangerPills = (codes: readonly DangerBadgeCode[]): React.JSX.Element | null => {
    if (codes.length === 0) return null;
    return (
      <div className="space-y-2 border-t border-hairline pt-3">
        <p className="text-xs font-bold text-ink-primary">Risk warnings on this tip</p>
        <div className="flex flex-wrap gap-2">
          {codes.map((code) => {
            const meta = DANGER_BADGE_META[code];
            const pillClass =
              meta.severity === "critical"
                ? "border-severity-critical-border bg-severity-critical-bg text-severity-critical-ink"
                : meta.severity === "warning"
                  ? "border-severity-warning-border bg-severity-warning-bg text-severity-warning-ink"
                  : "border-severity-neutral-border bg-severity-neutral-bg text-severity-neutral-ink";
            return (
              <div
                key={code}
                className={`rounded-lg border px-3 py-2 text-xs ${pillClass}`}
              >
                <span className="font-bold">{meta.shortLabel}:</span>{" "}
                <span>{DANGER_BADGE_EXPLANATIONS[code]}</span>
              </div>
            );
          })}
        </div>
      </div>
    );
  };

  const renderVerdictCard = (res: BotQuickCheckResponse): React.JSX.Element => {
    switch (res.verdict) {
      case "SETTLED_3LINE_VERDICT": {
        const realisticCardTone =
          res.realistic_60s_net_pnl_inr >= 0.5
            ? "border-severity-verified-border bg-severity-verified-bg"
            : res.realistic_60s_net_pnl_inr <= -0.5
              ? "border-severity-critical-border bg-severity-critical-bg"
              : "border-hairline bg-surface";
        const forgotCardTone =
          res.forgot_1515_net_pnl_inr >= 0.5
            ? "border-severity-verified-border bg-severity-verified-bg"
            : res.forgot_1515_net_pnl_inr <= -0.5
              ? "border-severity-critical-border bg-severity-critical-bg"
              : "border-hairline bg-surface";

        return (
          <article
            data-testid="bot-verdict-settled"
            className="space-y-4 rounded-xl border border-hairline bg-surface p-5 shadow-sm"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <CheckCircle2
                  className="h-5 w-5 shrink-0 text-severity-verified-ink"
                  aria-hidden="true"
                />
                <h3 className="text-lg font-bold text-ink-primary">{res.instrument_display}</h3>
              </div>
              <span className="rounded-full border border-hairline bg-subtle px-2.5 py-0.5 text-xs font-semibold text-ink-secondary">
                {formatExecutionStatusLabel(res.execution_status)}
              </span>
            </div>

            <p className="text-sm leading-relaxed text-ink-secondary">
              {res.objective_summary_copy}
            </p>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div className="rounded-lg border border-dashed border-hairline bg-subtle p-3">
                <span className="block text-xs font-semibold text-ink-secondary">
                  Channel Claim
                </span>
                <strong
                  className={`mt-1 block font-mono text-lg font-extrabold tabular-nums ${pnlColorClass(res.claimed_pnl_inr)}`}
                >
                  {formatPnlInr(res.claimed_pnl_inr)}
                </strong>
                <span className="text-[11px] text-ink-muted tabular-nums">
                  Quoted entry: {formatInr(res.claimed_entry_inr, { decimals: 2 })}
                </span>
              </div>

              <div className={`rounded-lg border p-3 ${realisticCardTone}`}>
                <span className="block text-xs font-semibold text-ink-primary">
                  Actual (60s + taxes)
                </span>
                <strong
                  className={`mt-1 block font-mono text-lg font-extrabold tabular-nums ${pnlColorClass(res.realistic_60s_net_pnl_inr)}`}
                >
                  {formatPnlInr(res.realistic_60s_net_pnl_inr)}
                </strong>
                <span className="text-[11px] text-ink-secondary tabular-nums">
                  Fill:{" "}
                  {res.realistic_60s_fill_inr !== null
                    ? formatInr(res.realistic_60s_fill_inr, { decimals: 2 })
                    : "No fill"}{" "}
                  · Fees: {formatInr(res.statutory_and_brokerage_inr, { decimals: 2 })}
                </span>
              </div>

              <div className={`rounded-lg border p-3 ${forgotCardTone}`}>
                <span className="block text-xs font-semibold text-ink-primary">
                  Held till 3:15 PM
                </span>
                <strong
                  className={`mt-1 block font-mono text-lg font-extrabold tabular-nums ${pnlColorClass(res.forgot_1515_net_pnl_inr)}`}
                >
                  {formatPnlInr(res.forgot_1515_net_pnl_inr)}
                </strong>
                <span className="text-[11px] text-ink-secondary">
                  Auto-exit when chat alerts are missed
                </span>
              </div>
            </div>

            {res.scam_flags.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {res.scam_flags.map((flag) => (
                  <span
                    key={flag}
                    className="rounded-full border border-severity-critical-border bg-severity-critical-bg px-2.5 py-0.5 text-xs font-semibold text-severity-critical-ink"
                  >
                    {formatScamFlagLabel(flag)}
                  </span>
                ))}
              </div>
            )}

            {renderDangerPills(res.danger_badges)}
          </article>
        );
      }

      case "INTRADAY_EMBARGO_MASKED": {
        const sebi = formatSebiStatusBadge(res.sebi_status);
        const unlockTime = formatIstTime12h(res.embargo_lifts_at_ist);
        return (
          <article
            data-testid="bot-verdict-embargo"
            className="space-y-3 rounded-xl border border-severity-embargo-border bg-severity-embargo-bg p-5 text-severity-embargo-ink"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-xs font-bold">
                <Lock className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>Live call · Hidden till {unlockTime}</span>
              </div>
              <span className="rounded-full border border-hairline bg-surface px-2.5 py-0.5 text-xs font-semibold text-ink-secondary">
                {sebi.label}
              </span>
            </div>

            <h3 className="text-base font-bold tabular-nums">
              Strike &amp; live price unlock at {unlockTime} after market close
            </h3>
            <p className="text-sm leading-relaxed">{res.objective_summary_copy}</p>

            {res.fake_running_price_detected && (
              <p className="rounded-lg border border-severity-critical-border bg-severity-critical-bg px-3 py-2 text-xs font-semibold text-severity-critical-ink">
                Off-market entry: quoted price was outside the real market candle when posted.
              </p>
            )}

            {renderDangerPills(res.danger_badges)}
          </article>
        );
      }

      case "NON_SIGNAL_SCAM_OR_NOISE": {
        const isCriticalScam = res.classification === "SCAM_BAIT_ALERT";
        const headingLabel = isCriticalScam
          ? "High-Risk Scam or Payment Alert"
          : "Not a Tradeable Signal";
        return (
          <article
            data-testid="bot-verdict-non-signal"
            className={`space-y-3 rounded-xl border p-5 ${
              isCriticalScam
                ? "border-severity-critical-border bg-severity-critical-bg text-severity-critical-ink"
                : "border-severity-warning-border bg-severity-warning-bg text-severity-warning-ink"
            }`}
          >
            <div className="flex items-center gap-2 text-sm font-bold">
              {isCriticalScam ? (
                <ShieldAlert className="h-5 w-5 shrink-0" aria-hidden="true" />
              ) : (
                <FileWarning className="h-5 w-5 shrink-0" aria-hidden="true" />
              )}
              <span>{headingLabel}</span>
            </div>

            <p className="text-sm leading-relaxed">{res.objective_summary_copy}</p>

            {res.scam_flags.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {res.scam_flags.map((flag) => (
                  <span
                    key={flag}
                    className="rounded-full border border-current bg-surface px-2.5 py-0.5 text-xs font-semibold"
                  >
                    {formatScamFlagLabel(flag)}
                  </span>
                ))}
              </div>
            )}

            {renderDangerPills(res.danger_badges)}
          </article>
        );
      }

      default: {
        const _exhaustive: never = res;
        return _exhaustive;
      }
    }
  };

  const renderResultState = (): React.JSX.Element => {
    switch (screenState.kind) {
      case "empty":
        return (
          <div
            role="status"
            data-testid="bot-state-empty"
            className="rounded-xl border border-dashed border-hairline bg-subtle p-5 text-xs text-ink-secondary"
          >
            <p className="font-bold text-ink-primary">Ready to check any Telegram tip</p>
            <p className="mt-1">
              Tap a sample tip above or paste a forwarded Telegram message to see real 1-minute
              market fills, brokerage, and taxes.
            </p>
          </div>
        );

      case "loading":
        return (
          <div
            role="status"
            aria-live="polite"
            data-testid="bot-state-loading"
            className="space-y-3 rounded-xl border border-hairline bg-surface p-5"
          >
            <p className="text-xs font-medium text-ink-muted">
              Checking market candles and safety flags...
            </p>
            <div className="h-24 animate-pulse rounded-lg bg-subtle" />
          </div>
        );

      case "error":
        return (
          <div
            role="alert"
            data-testid="bot-state-error"
            className="space-y-3 rounded-xl border border-severity-critical-border bg-severity-critical-bg p-5 text-xs text-severity-critical-ink"
          >
            <div className="flex items-start gap-2">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <div>
                <p className="font-bold">Could not check this tip</p>
                <p className="mt-1">{screenState.message}</p>
              </div>
            </div>
            {onReset && (
              <button
                type="button"
                onClick={onReset}
                className="min-h-tap min-w-tap inline-flex items-center gap-1.5 rounded-lg border border-severity-critical-ink bg-surface px-4 py-2 font-semibold"
              >
                <RefreshCw className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>Reset</span>
              </button>
            )}
          </div>
        );

      case "stale_or_embargoed":
        return screenState.data ? (
          renderVerdictCard(screenState.data)
        ) : (
          <div
            data-testid="bot-state-embargo-empty"
            className="rounded-xl border border-severity-embargo-border bg-severity-embargo-bg p-5 text-xs text-severity-embargo-ink"
          >
            Live option call hidden until {screenState.embargoLiftsAtIst}.
          </div>
        );

      case "disputed_or_partial":
      case "populated":
        return renderVerdictCard(screenState.data);

      default:
        return assertNeverUiState(screenState);
    }
  };

  return (
    <section
      aria-labelledby="bot-quick-check-heading"
      data-testid="bot-quick-check-panel"
      className="space-y-5 rounded-xl border border-hairline bg-surface p-4 shadow-sm sm:p-6"
    >
      <div>
        <h2 id="bot-quick-check-heading" className="text-xl font-bold text-ink-primary">
          Paste or Pick a Sample Telegram Tip
        </h2>
        <p className="mt-0.5 text-xs text-ink-muted">
          Check any single Telegram call in 5 seconds without connecting an account
        </p>
      </div>

      <div className="space-y-4">
        <div className="space-y-2">
          <h3 className="text-xs font-bold text-ink-secondary">
            Common Trap Examples ({CORE_PRESETS.length})
          </h3>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {CORE_PRESETS.map((preset) => {
              const selected = activePresetId === preset.preset_id;
              return (
                <button
                  key={preset.preset_id}
                  type="button"
                  aria-pressed={selected}
                  data-testid={`preset-${preset.preset_id}`}
                  onClick={() => handleSelectPreset(preset)}
                  className={`min-h-tap min-w-tap rounded-lg border p-3 text-left transition-colors ${
                    selected
                      ? "border-ink-primary bg-subtle"
                      : "border-hairline bg-surface hover:bg-subtle"
                  }`}
                >
                  <span className="block text-xs font-bold text-ink-primary">{preset.label}</span>
                  <span className="mt-0.5 block text-[11px] leading-snug text-ink-muted">
                    {preset.description}
                  </span>
                </button>
              );
            })}
          </div>
        </div>

        <div className="space-y-2">
          <h3 className="text-xs font-bold text-ink-secondary">
            Real Indian Telegram Samples ({CORPUS_PRESETS.length})
          </h3>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {CORPUS_PRESETS.map((preset) => {
              const selected = activePresetId === preset.preset_id;
              return (
                <button
                  key={preset.preset_id}
                  type="button"
                  aria-pressed={selected}
                  data-testid={`preset-${preset.preset_id}`}
                  onClick={() => handleSelectPreset(preset)}
                  className={`min-h-tap min-w-tap rounded-lg border p-3 text-left transition-colors ${
                    selected
                      ? "border-ink-primary bg-subtle"
                      : "border-hairline bg-surface hover:bg-subtle"
                  }`}
                >
                  <span className="block text-xs font-bold text-ink-primary">{preset.label}</span>
                  <span className="mt-0.5 block text-[11px] leading-snug text-ink-muted">
                    {preset.description}
                  </span>
                </button>
              );
            })}
          </div>
        </div>
      </div>

      <form
        onSubmit={handleFormSubmit}
        className="space-y-3 rounded-xl border border-hairline bg-subtle p-4"
      >
        <div>
          <label
            htmlFor="bot-raw-tip-textarea"
            className="block text-xs font-semibold text-ink-primary"
          >
            Telegram Message Text
          </label>
          <textarea
            id="bot-raw-tip-textarea"
            rows={3}
            required
            value={rawText}
            data-testid="bot-raw-text-input"
            onChange={(e) => setRawText(e.target.value)}
            placeholder="Paste a Telegram tip (e.g., BUY NIFTY 31MAR 24500 CE CMP 140 SL 115 TGT 148)"
            className="mt-1.5 w-full rounded-lg border border-hairline bg-surface p-3 font-mono text-xs text-ink-primary"
          />
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label
              htmlFor="bot-source-channel-input"
              className="block text-xs font-semibold text-ink-primary"
            >
              Channel Name (Optional)
            </label>
            <input
              id="bot-source-channel-input"
              type="text"
              value={sourceChannelTitle}
              data-testid="bot-source-channel-input"
              onChange={(e) => setSourceChannelTitle(e.target.value)}
              placeholder="e.g., Nifty Jackpot King VIP"
              className="mt-1 min-h-tap w-full rounded-lg border border-hairline bg-surface px-3 py-2 text-xs text-ink-primary"
            />
          </div>

          <div>
            <label
              htmlFor="bot-forward-date-input"
              className="block text-xs font-semibold text-ink-primary"
            >
              Post Time (IST)
            </label>
            <input
              id="bot-forward-date-input"
              type="text"
              value={forwardDateIst}
              data-testid="bot-forward-date-input"
              onChange={(e) => setForwardDateIst(e.target.value)}
              className="mt-1 min-h-tap w-full rounded-lg border border-hairline bg-surface px-3 py-2 font-mono text-xs text-ink-primary tabular-nums"
            />
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-end gap-2 pt-1">
          <button
            type="button"
            onClick={() => {
              setRawText("");
              setSourceChannelTitle("");
              setActivePresetId(null);
              onReset?.();
            }}
            className="min-h-tap min-w-tap rounded-lg border border-hairline bg-surface px-4 py-2.5 text-xs font-semibold text-ink-secondary hover:text-ink-primary"
          >
            Clear
          </button>
          <button
            type="submit"
            disabled={!rawText.trim() || screenState.kind === "loading"}
            data-testid="bot-submit-btn"
            className="min-h-tap min-w-tap inline-flex items-center gap-2 rounded-lg bg-ink-primary px-5 py-2.5 text-xs font-semibold text-surface disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Send className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>Check Tip</span>
          </button>
        </div>
      </form>

      {renderResultState()}

      {!hideInlineDisclaimer && (
        <footer className="text-[11px] leading-relaxed text-ink-muted">
          {STATUTORY_DISCLAIMER_TEXT}
        </footer>
      )}
    </section>
  );
}
