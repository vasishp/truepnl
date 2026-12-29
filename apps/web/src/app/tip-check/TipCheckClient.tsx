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

export function TipCheckLoadingSkeleton(): React.JSX.Element {
  return (
    <div role="status" aria-live="polite" className="space-y-5">
      <div className="min-h-[96px] animate-pulse rounded-xl border border-hairline bg-surface p-5" />
      <div className="min-h-[420px] animate-pulse rounded-xl border border-hairline bg-surface p-6" />
    </div>
  );
}

export function TipCheckClient(): React.JSX.Element {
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
    <div className="space-y-5">
      <header
        data-testid="tip-check-route-header"
        className="flex flex-col gap-3 rounded-xl border border-hairline bg-surface p-4 shadow-sm sm:flex-row sm:items-center sm:justify-between sm:p-5"
      >
        <div className="space-y-1">
          <h1 className="text-2xl font-extrabold tracking-tight text-ink-primary sm:text-3xl">
            Check Any Telegram Tip in 5 Seconds
          </h1>
          <p className="text-sm text-ink-secondary">
            Paste a forwarded option call or tap a real Indian sample below. No login needed.
          </p>
        </div>

        <Link
          href={buildHrefWithClock("/", evalClockIst)}
          data-testid="bot-back-to-channels-link"
          className="min-h-tap min-w-tap inline-flex shrink-0 items-center justify-center gap-1.5 self-start rounded-lg border border-hairline bg-subtle px-3.5 py-2 text-xs font-semibold text-ink-primary hover:bg-surface sm:self-center"
        >
          <ArrowLeft className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>Channels</span>
        </Link>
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
