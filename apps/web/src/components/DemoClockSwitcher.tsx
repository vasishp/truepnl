"use client";

import React from "react";
import { Clock, Lock, Unlock } from "lucide-react";
import { DEFAULT_LOCAL_REF_CLOCK_IST } from "@truepnl/contracts";

export const DEMO_CLOCK_EMBARGO_ACTIVE_IST = DEFAULT_LOCAL_REF_CLOCK_IST;
export const DEMO_CLOCK_POST_MARKET_IST = "2026-04-06T16:00:00+05:30" as const;

export interface DemoClockSwitcherProps {
  readonly evalClockIst: string;
  readonly onChangeEvalClockIst: (nextClockIst: string) => void;
  readonly isLocalDemoMode?: boolean;
  readonly disabled?: boolean;
}

function isPostMarketUnlocked(clockIst: string): boolean {
  const match = /T(\d{2}):(\d{2})/.exec(clockIst);
  if (match === null) {
    return clockIst === DEMO_CLOCK_POST_MARKET_IST;
  }
  const hours = Number.parseInt(match[1] ?? "0", 10);
  const minutes = Number.parseInt(match[2] ?? "0", 10);
  return hours * 60 + minutes >= 15 * 60 + 45;
}

export function DemoClockSwitcher({
  evalClockIst,
  onChangeEvalClockIst,
  isLocalDemoMode = true,
  disabled = false,
}: DemoClockSwitcherProps): React.JSX.Element | null {
  if (!isLocalDemoMode) {
    return null;
  }

  const postMarketActive = isPostMarketUnlocked(evalClockIst);

  return (
    <div
      role="group"
      aria-label="SEBI 15:45 IST embargo demo clock switcher"
      data-testid="demo-clock-switcher"
      className="flex flex-col gap-1.5 rounded-lg border border-hairline bg-subtle p-1.5 sm:flex-row sm:items-center sm:gap-2"
    >
      <div className="flex items-center gap-1.5 px-2 py-1 text-xs font-semibold uppercase tracking-wider text-ink-secondary">
        <Clock className="h-3.5 w-3.5 shrink-0 text-ink-muted" aria-hidden="true" />
        <span>Demo Clock</span>
      </div>

      <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-2">
        <button
          type="button"
          disabled={disabled}
          aria-pressed={!postMarketActive}
          data-testid="clock-btn-1130-embargo"
          onClick={() => onChangeEvalClockIst(DEMO_CLOCK_EMBARGO_ACTIVE_IST)}
          className={`min-h-tap min-w-tap flex items-center justify-start gap-2 rounded-md border px-3 py-2 text-left text-xs font-medium transition-colors ${
            !postMarketActive
              ? "border-severity-embargo-border bg-severity-embargo-bg text-severity-embargo-ink shadow-sm"
              : "border-transparent bg-surface text-ink-secondary hover:border-hairline hover:text-ink-primary"
          } disabled:cursor-not-allowed disabled:opacity-60`}
        >
          <span
            aria-hidden="true"
            className={`h-2 w-2 shrink-0 rounded-full ${
              !postMarketActive ? "bg-severity-embargo-ink" : "bg-hairline"
            }`}
          />
          <Lock className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span className="tabular-nums">11:30 IST Market Open [Embargo Active]</span>
        </button>

        <button
          type="button"
          disabled={disabled}
          aria-pressed={postMarketActive}
          data-testid="clock-btn-1600-postmarket"
          onClick={() => onChangeEvalClockIst(DEMO_CLOCK_POST_MARKET_IST)}
          className={`min-h-tap min-w-tap flex items-center justify-start gap-2 rounded-md border px-3 py-2 text-left text-xs font-medium transition-colors ${
            postMarketActive
              ? "border-severity-verified-border bg-severity-verified-bg text-severity-verified-ink shadow-sm"
              : "border-transparent bg-surface text-ink-secondary hover:border-hairline hover:text-ink-primary"
          } disabled:cursor-not-allowed disabled:opacity-60`}
        >
          <span
            aria-hidden="true"
            className={`h-2 w-2 shrink-0 rounded-full ${
              postMarketActive ? "bg-severity-verified-ink" : "bg-hairline"
            }`}
          />
          <Unlock className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span className="tabular-nums">16:00 IST Post-Market [Embargo Lifted]</span>
        </button>
      </div>
    </div>
  );
}
