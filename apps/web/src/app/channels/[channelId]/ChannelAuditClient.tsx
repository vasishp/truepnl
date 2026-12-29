"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useParams, usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  ChannelIdSchema,
  DEFAULT_DEMO_JOINED_AT_IST,
  type ChannelAuditApiResponse,
  type ChannelId,
  type ReactionLagSec,
  type TradeId,
  type TradeTamperAndCostProof,
  type UnlinkChannelResponse,
  type WindowKey,
} from "@truepnl/contracts";
import { assertNeverUiState } from "../../../../tokens/ui-states";
import {
  AlertBanners,
  AuditedTradeLedger,
  ForensicScorecardGrid,
  RupeeSimulatorHero,
  TamperProofDrawer,
  ThreeLineRealityChart,
} from "../../../components";
import {
  deriveAuditScreenState,
  deriveProofDrawerState,
  fetchChannelAudit,
  fetchTradeProof,
  submitTradeDispute,
  unlinkTelegramChannel,
} from "../../../lib/api-client";
import { useAppShell } from "../../_shell/AppShellContext";
import {
  parseAuditSearchParams,
  serializeAuditSearchParams,
} from "../../_shell/url-params";
import {
  ChannelAuditEmptyState,
  ChannelAuditErrorState,
  ChannelAuditHeader,
  ChannelAuditLoadingSkeleton,
} from "./ChannelAuditHeaderAndStates";

export interface ChannelAuditClientProps {
  readonly channelIdOverride?: string;
}

export function ChannelAuditClient({
  channelIdOverride,
}: ChannelAuditClientProps = {}): React.JSX.Element {
  const rawParams = useParams();
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const { evalClockIst, channelsRefreshNonce, notifyChannelLinkChanged } = useAppShell();

  const paramId = rawParams?.["channelId"];
  const candidateId =
    channelIdOverride ??
    (typeof paramId === "string"
      ? paramId
      : Array.isArray(paramId)
        ? (paramId[0] ?? "")
        : "");

  const parsedChannel = useMemo(
    () => ChannelIdSchema.safeParse(candidateId),
    [candidateId],
  );
  const validChannelId: ChannelId | null = parsedChannel.success ? parsedChannel.data : null;

  const initialQuery = useMemo(
    () => parseAuditSearchParams(searchParams),
    [searchParams],
  );

  const [windowKey, setWindowKey] = useState<WindowKey>(initialQuery.windowKey);
  const [lagSec, setLagSec] = useState<ReactionLagSec>(initialQuery.lagSec);
  const [excludeNoSl, setExcludeNoSl] = useState<boolean>(initialQuery.excludeNoSl);
  const [joinedAt, setJoinedAt] = useState<string | undefined>(initialQuery.joinedAt);

  useEffect(() => {
    setWindowKey(initialQuery.windowKey);
    setLagSec(initialQuery.lagSec);
    setExcludeNoSl(initialQuery.excludeNoSl);
    setJoinedAt(initialQuery.joinedAt);
  }, [
    initialQuery.excludeNoSl,
    initialQuery.joinedAt,
    initialQuery.lagSec,
    initialQuery.windowKey,
  ]);

  const syncQueryToUrl = useCallback(
    (next: {
      readonly windowKey: WindowKey;
      readonly lagSec: ReactionLagSec;
      readonly excludeNoSl: boolean;
      readonly joinedAt?: string;
    }): void => {
      const qs = serializeAuditSearchParams({
        windowKey: next.windowKey,
        lagSec: next.lagSec,
        excludeNoSl: next.excludeNoSl,
        ...(next.joinedAt !== undefined ? { joinedAt: next.joinedAt } : {}),
        evalClockIst,
      });
      const basePath =
        pathname || (validChannelId ? `/channels/${validChannelId}` : "/");
      if (typeof window !== "undefined") {
        window.history.replaceState(null, "", `${basePath}?${qs}`);
      } else {
        router.replace(`${basePath}?${qs}`, { scroll: false });
      }
    },
    [evalClockIst, pathname, router, validChannelId],
  );

  const [audit, setAudit] = useState<ChannelAuditApiResponse | undefined>(undefined);
  const loadedChannelIdRef = useRef<ChannelId | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [error, setError] = useState<unknown>(undefined);
  const [auditRefreshNonce, setAuditRefreshNonce] = useState<number>(0);

  const [isUnlinking, setIsUnlinking] = useState<boolean>(false);
  const [unlinkResult, setUnlinkResult] = useState<UnlinkChannelResponse | null>(null);

  const [selectedTradeId, setSelectedTradeId] = useState<TradeId | null>(null);
  const [returnFocusEl, setReturnFocusEl] = useState<HTMLButtonElement | null>(null);
  const [proof, setProof] = useState<TradeTamperAndCostProof | undefined>(undefined);
  const [proofLoading, setProofLoading] = useState<boolean>(false);
  const [proofError, setProofError] = useState<unknown>(undefined);
  const [proofRefreshNonce, setProofRefreshNonce] = useState<number>(0);
  const [isSubmittingDispute, setIsSubmittingDispute] = useState<boolean>(false);

  useEffect(() => {
    if (validChannelId === null) {
      loadedChannelIdRef.current = null;
      setAudit(undefined);
      setIsLoading(false);
      return undefined;
    }

    const controller = new AbortController();
    let cancelled = false;
    const isSameLoadedChannel = loadedChannelIdRef.current === validChannelId;
    if (!isSameLoadedChannel) {
      setAudit(undefined);
      setIsLoading(true);
    }
    setError(undefined);

    void fetchChannelAudit(validChannelId, {
      window: windowKey,
      lagSec,
      excludeNoSl,
      ...(windowKey === "since_joined" && joinedAt !== undefined ? { joinedAt } : {}),
      evalClockIst,
      signal: controller.signal,
    })
      .then((res) => {
        if (!cancelled) {
          loadedChannelIdRef.current = validChannelId;
          setAudit(res);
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
  }, [
    auditRefreshNonce,
    channelsRefreshNonce,
    evalClockIst,
    excludeNoSl,
    joinedAt,
    lagSec,
    validChannelId,
    windowKey,
  ]);

  useEffect(() => {
    if (validChannelId === null || selectedTradeId === null) {
      return undefined;
    }

    const controller = new AbortController();
    let cancelled = false;
    setProofLoading(true);
    setProofError(undefined);

    void fetchTradeProof(validChannelId, selectedTradeId, {
      evalClockIst,
      signal: controller.signal,
    })
      .then((res) => {
        if (!cancelled) {
          setProof(res);
          setProofLoading(false);
        }
      })
      .catch((err: unknown) => {
        if (!cancelled && !controller.signal.aborted) {
          setProof(undefined);
          setProofError(err);
          setProofLoading(false);
        }
      });

    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [evalClockIst, proofRefreshNonce, selectedTradeId, validChannelId]);

  const handleWindowChange = useCallback(
    (nextWindow: WindowKey): void => {
      const nextJoined =
        nextWindow === "since_joined"
          ? (joinedAt ?? DEFAULT_DEMO_JOINED_AT_IST)
          : joinedAt;
      setWindowKey(nextWindow);
      if (nextWindow === "since_joined" && joinedAt === undefined) {
        setJoinedAt(DEFAULT_DEMO_JOINED_AT_IST);
      }
      syncQueryToUrl({
        windowKey: nextWindow,
        lagSec,
        excludeNoSl,
        ...(nextJoined !== undefined ? { joinedAt: nextJoined } : {}),
      });
    },
    [excludeNoSl, joinedAt, lagSec, syncQueryToUrl],
  );

  const handleLagChange = useCallback(
    (nextLag: ReactionLagSec): void => {
      setLagSec(nextLag);
      syncQueryToUrl({
        windowKey,
        lagSec: nextLag,
        excludeNoSl,
        ...(joinedAt !== undefined ? { joinedAt } : {}),
      });
    },
    [excludeNoSl, joinedAt, syncQueryToUrl, windowKey],
  );

  const handleExcludeNoSlChange = useCallback(
    (nextExclude: boolean): void => {
      setExcludeNoSl(nextExclude);
      syncQueryToUrl({
        windowKey,
        lagSec,
        excludeNoSl: nextExclude,
        ...(joinedAt !== undefined ? { joinedAt } : {}),
      });
    },
    [joinedAt, lagSec, syncQueryToUrl, windowKey],
  );

  const handleJoinedAtChange = useCallback(
    (nextJoinedAt: string): void => {
      setJoinedAt(nextJoinedAt);
      syncQueryToUrl({
        windowKey,
        lagSec,
        excludeNoSl,
        joinedAt: nextJoinedAt,
      });
    },
    [excludeNoSl, lagSec, syncQueryToUrl, windowKey],
  );

  const handleUnlinkHeader = useCallback(async (): Promise<void> => {
    if (validChannelId === null) return;
    setIsUnlinking(true);
    try {
      const res = await unlinkTelegramChannel(
        { channel_id: validChannelId },
        { evalClockIst },
      );
      setUnlinkResult(res);
      notifyChannelLinkChanged();
      setAuditRefreshNonce((n) => n + 1);
    } catch (err: unknown) {
      setError(err);
    } finally {
      setIsUnlinking(false);
    }
  }, [evalClockIst, notifyChannelLinkChanged, validChannelId]);

  const handleInspectProof = useCallback(
    (tradeId: TradeId, triggerEl: HTMLButtonElement | null): void => {
      setReturnFocusEl(triggerEl);
      setProof(undefined);
      setProofError(undefined);
      setSelectedTradeId(tradeId);
    },
    [],
  );

  const handleCloseProofDrawer = useCallback((): void => {
    setSelectedTradeId(null);
    setProof(undefined);
    setProofError(undefined);
  }, []);

  const handleSubmitDispute = useCallback(
    async (note: string): Promise<void> => {
      if (validChannelId === null || selectedTradeId === null) return;
      setIsSubmittingDispute(true);
      try {
        await submitTradeDispute(
          validChannelId,
          selectedTradeId,
          { admin_or_user_note: note },
          { evalClockIst },
        );
        setProofRefreshNonce((n) => n + 1);
        setAuditRefreshNonce((n) => n + 1);
      } catch (err: unknown) {
        setProofError(err);
      } finally {
        setIsSubmittingDispute(false);
      }
    },
    [evalClockIst, selectedTradeId, validChannelId],
  );

  if (validChannelId === null) {
    return (
      <div data-testid="audit-state-invalid-channel">
        <ChannelAuditErrorState
          errorCode="INVALID_CHANNEL_ID"
          message={`Channel ID "${candidateId}" is not valid. Select a tracked Telegram channel to view its paper-trade record.`}
          evalClockIst={evalClockIst}
        />
      </div>
    );
  }

  const screenState = deriveAuditScreenState({ isLoading, audit, error });
  const proofScreenState = deriveProofDrawerState({
    isLoading: proofLoading,
    proof,
    error: proofError,
  });

  switch (screenState.kind) {
    case "loading":
      return <ChannelAuditLoadingSkeleton />;

    case "error":
      return (
        <ChannelAuditErrorState
          errorCode={screenState.errorCode}
          message={screenState.message}
          evalClockIst={evalClockIst}
          onRetry={() => setAuditRefreshNonce((n) => n + 1)}
        />
      );

    case "empty":
      if (audit?.status === "EMPTY_CHANNEL") {
        return (
          <div className="space-y-6">
            <ChannelAuditHeader
              channelId={audit.channel_id}
              title={audit.title}
              handle={audit.handle}
              sebiStatus={audit.sebi_status}
              screenStateKind="empty"
              latestChainHeadSha256={audit.latest_chain_head_sha256}
              isUserLinked={false}
              isUnlinking={isUnlinking}
              unlinkResult={unlinkResult}
              onUnlinkChannel={() => void handleUnlinkHeader()}
              evalClockIst={evalClockIst}
            />
            <ChannelAuditEmptyState
              emptyAudit={audit}
              evalClockIst={evalClockIst}
            />
          </div>
        );
      }
      return <ChannelAuditLoadingSkeleton />;

    case "stale_or_embargoed":
    case "disputed_or_partial":
    case "populated": {
      const pop = screenState.data;
      if (pop === null) {
        return <ChannelAuditLoadingSkeleton />;
      }

      const firstEmbargoRow = pop.trades.find(
        (t) => t.kind === "EMBARGOED_INTRADAY_TRADE",
      );
      const embargoUntilIst =
        firstEmbargoRow?.kind === "EMBARGOED_INTRADAY_TRADE"
          ? firstEmbargoRow.embargo_until_ist
          : undefined;

      const disputedCount = pop.trades.filter(
        (t) => t.kind === "SETTLED_INSPECTABLE_TRADE" && t.is_disputed_parse,
      ).length;

      return (
        <div
          data-testid={`audit-state-${screenState.kind}`}
          className="space-y-6"
        >
          <ChannelAuditHeader
            channelId={pop.channel_id}
            title={pop.title}
            handle={pop.handle}
            sebiStatus={pop.forensic_5_badges.badge_5_scam_and_sebi.sebi_status}
            claimedSebiId={pop.forensic_5_badges.badge_5_scam_and_sebi.claimed_sebi_id}
            screenStateKind={screenState.kind}
            latestChainHeadSha256={pop.latest_chain_head_sha256}
            wormMerkleRootSha256={pop.worm_merkle_root_sha256}
            isUserLinked={pop.is_user_linked}
            isUnlinking={isUnlinking}
            unlinkResult={unlinkResult}
            onUnlinkChannel={() => void handleUnlinkHeader()}
            evalClockIst={evalClockIst}
          />

          <AlertBanners
            forensicBadges={pop.forensic_5_badges}
            unparsedMedia={pop.unparsed_media}
            embargoedOpenTradesCount={pop.embargoed_open_trades_count}
            {...(embargoUntilIst !== undefined ? { embargoUntilIst } : {})}
            hasStreamGapWarning={pop.has_stream_gap_warning}
            disputedTradesCount={disputedCount}
          />

          <RupeeSimulatorHero
            simulator={pop.rupee_simulator_100k}
            windowKey={windowKey}
            onChangeWindow={handleWindowChange}
            reactionLagSec={lagSec}
            onChangeReactionLag={handleLagChange}
            excludeNoSl={excludeNoSl}
            onChangeExcludeNoSl={handleExcludeNoSlChange}
            effectiveJoinedAtIst={joinedAt ?? pop.effective_joined_at_ist}
            onChangeJoinedAtIst={handleJoinedAtChange}
            maxDrawdownRealisticPct={pop.max_drawdown_realistic_pct}
            maxDrawdownForgotPct={pop.max_drawdown_forgot_pct}
          />

          <ThreeLineRealityChart
            series={pop.series}
            reactionLagSec={lagSec}
          />

          <ForensicScorecardGrid badges={pop.forensic_5_badges} />

          <AuditedTradeLedger
            trades={pop.trades}
            onInspectProof={handleInspectProof}
          />

          <TamperProofDrawer
            isOpen={selectedTradeId !== null}
            onClose={handleCloseProofDrawer}
            screenState={proofScreenState}
            returnFocusEl={returnFocusEl}
            onRetry={() => setProofRefreshNonce((n) => n + 1)}
            onSubmitDisputeNote={handleSubmitDispute}
            isSubmittingDispute={isSubmittingDispute}
          />
        </div>
      );
    }

    default:
      return assertNeverUiState(screenState);
  }
}
