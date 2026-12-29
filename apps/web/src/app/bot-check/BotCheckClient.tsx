"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import type {
  BotForwardCheckRequest,
  BotQuickCheckResponse,
} from "@truepnl/contracts";
import { BotQuickCheckPanel } from "../../components";
import { deriveBotCheckState, runBotForwardCheck } from "../../lib/api-client";
import { useAppShell } from "../_shell/AppShellContext";
import { buildHrefWithClock } from "../_shell/url-params";

interface StoredBotRequest {
  readonly raw_text: string;
  readonly forward_date_ist: string;
  readonly source_channel_title: string | null;
}

export function BotCheckLoadingSkeleton(): React.JSX.Element {
  return (
    <div role="status" aria-live="polite" className="space-y-6">
      <div className="min-h-[120px] animate-pulse rounded-xl border border-hairline bg-surface p-6" />
      <div className="min-h-[420px] animate-pulse rounded-xl border border-hairline bg-surface p-6" />
    </div>
  );
}

export function BotCheckClient(): React.JSX.Element {
  const { evalClockIst } = useAppShell();

  const [lastRequest, setLastRequest] = useState<StoredBotRequest | null>(null);
  const [submissionNonce, setSubmissionNonce] = useState<number>(0);
  const [result, setResult] = useState<BotQuickCheckResponse | undefined>(undefined);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [error, setError] = useState<unknown>(undefined);

  useEffect(() => {
    if (lastRequest === null) {
      return undefined;
    }

    const controller = new AbortController();
    let cancelled = false;
    setIsLoading(true);
    setError(undefined);

    void runBotForwardCheck(
      {
        raw_text: lastRequest.raw_text,
        forward_date_ist: lastRequest.forward_date_ist,
        source_channel_title: lastRequest.source_channel_title,
        eval_clock_ist: evalClockIst,
      },
      {
        evalClockIst,
        signal: controller.signal,
      },
    )
      .then((res) => {
        if (!cancelled) {
          setResult(res);
          setIsLoading(false);
        }
      })
      .catch((err: unknown) => {
        if (!cancelled && !controller.signal.aborted) {
          setError(err);
          setIsLoading(false);
        }
      });

    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [evalClockIst, lastRequest, submissionNonce]);

  const handleSubmitCheck = useCallback(
    (req: BotForwardCheckRequest): void => {
      setLastRequest({
        raw_text: req.raw_text,
        forward_date_ist: req.forward_date_ist,
        source_channel_title: req.source_channel_title,
      });
      setSubmissionNonce((n) => n + 1);
    },
    [],
  );

  const handleReset = useCallback((): void => {
    setLastRequest(null);
    setResult(undefined);
    setError(undefined);
    setIsLoading(false);
  }, []);

  const screenState = useMemo(
    () =>
      deriveBotCheckState({
        isLoading,
        result,
        error,
      }),
    [error, isLoading, result],
  );

  return (
    <div className="space-y-6">
      <header
        data-testid="bot-check-route-header"
        className="space-y-3 rounded-xl border border-hairline bg-surface p-5 shadow-sm sm:p-6"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Link
            href={buildHrefWithClock("/", evalClockIst)}
            data-testid="bot-back-to-channels-link"
            className="min-h-tap min-w-tap inline-flex items-center gap-1.5 rounded-lg border border-hairline bg-subtle px-3.5 py-2 text-xs font-semibold text-ink-primary hover:bg-surface"
          >
            <ArrowLeft className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>Back to Audited Channels</span>
          </Link>

          <span className="rounded border border-hairline bg-subtle px-2.5 py-1 font-mono text-xs text-ink-secondary tabular-nums">
            Eval Clock: {evalClockIst}
          </span>
        </div>

        <div className="space-y-1">
          <h1 className="text-2xl font-extrabold tracking-tight text-ink-primary sm:text-3xl">
            @TruePnLBot Forward-a-Tip 5-Second Forensic Verifier
          </h1>
          <p className="text-sm leading-relaxed text-ink-secondary">
            Verify any single Telegram call before linking a channel. Stage 0 checks sideloaded APK
            links, unverified UPI handles, and SEBI registry mismatches, while settled contracts run
            through NSE and BSE 1-minute candles across Claimed, Realistic t+60s, and 15:15 IST
            execution rules.
          </p>
        </div>
      </header>

      <BotQuickCheckPanel
        screenState={screenState}
        onSubmitCheck={handleSubmitCheck}
        onReset={handleReset}
        evalClockIst={evalClockIst}
        hideInlineDisclaimer={true}
      />
    </div>
  );
}
