"use client";

import React, {
  Suspense,
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  DEFAULT_LOCAL_REF_CLOCK_IST,
  type ChannelId,
  type QrSessionStatusResponse,
  type UnlinkChannelResponse,
} from "@truepnl/contracts";
import { TelegramQrLinkModal } from "../../components";
import {
  bindQrChannel,
  deriveQrModalState,
  pollQrSessionStatus,
  startQrSession,
  unlinkTelegramChannel,
} from "../../lib/api-client";
import { buildHrefWithClock, isLocalDemoEnvironment } from "./url-params";

export interface AppShellContextValue {
  readonly evalClockIst: string;
  readonly setEvalClockIst: (nextClockIst: string) => void;
  readonly isLocalDemoMode: boolean;
  readonly isQrModalOpen: boolean;
  readonly openQrModal: () => void;
  readonly closeQrModal: () => void;
  readonly channelsRefreshNonce: number;
  readonly notifyChannelLinkChanged: () => void;
}

const FALLBACK_CONTEXT: AppShellContextValue = {
  evalClockIst: DEFAULT_LOCAL_REF_CLOCK_IST,
  setEvalClockIst: () => undefined,
  isLocalDemoMode: true,
  isQrModalOpen: false,
  openQrModal: () => undefined,
  closeQrModal: () => undefined,
  channelsRefreshNonce: 0,
  notifyChannelLinkChanged: () => undefined,
};

const AppShellContext = createContext<AppShellContextValue>(FALLBACK_CONTEXT);

export function useAppShell(): AppShellContextValue {
  return useContext(AppShellContext);
}

function UrlClockSynchronizer({
  onUrlSync,
}: {
  readonly onUrlSync: (searchStr: string, clockFromUrl: string | null) => void;
}): null {
  const searchParams = useSearchParams();
  const searchStr = searchParams.toString();
  const urlClock = searchParams.get("eval_clock_ist");

  useEffect(() => {
    onUrlSync(
      searchStr,
      urlClock && urlClock.trim().length > 0 ? urlClock.trim() : null,
    );
  }, [onUrlSync, searchStr, urlClock]);

  return null;
}

export interface AppShellProviderProps {
  readonly children: React.ReactNode;
  readonly initialEvalClockIst?: string;
}

export function AppShellProvider({
  children,
  initialEvalClockIst = DEFAULT_LOCAL_REF_CLOCK_IST,
}: AppShellProviderProps): React.JSX.Element {
  const router = useRouter();
  const pathname = usePathname();
  const isLocalDemoMode = isLocalDemoEnvironment();

  const [evalClockIst, setEvalClockState] = useState<string>(initialEvalClockIst);
  const latestSearchRef = useRef<string>("");
  const [channelsRefreshNonce, setChannelsRefreshNonce] = useState<number>(0);

  const [isQrModalOpen, setIsQrModalOpen] = useState<boolean>(false);
  const [qrSessionId, setQrSessionId] = useState<string | null>(null);
  const [qrStatus, setQrStatus] = useState<QrSessionStatusResponse | undefined>(undefined);
  const [qrLoading, setQrLoading] = useState<boolean>(false);
  const [qrError, setQrError] = useState<unknown>(undefined);
  const [qrUnlinkResult, setQrUnlinkResult] = useState<UnlinkChannelResponse | null>(null);

  const handleUrlSync = useCallback(
    (searchStr: string, clockFromUrl: string | null): void => {
      latestSearchRef.current = searchStr;
      if (clockFromUrl !== null) {
        setEvalClockState((prev) => (prev === clockFromUrl ? prev : clockFromUrl));
      }
    },
    [],
  );

  const setEvalClockIst = useCallback(
    (nextClockIst: string): void => {
      setEvalClockState(nextClockIst);
      const browserSearch =
        typeof window !== "undefined" ? window.location.search : "";
      const activeSearch = browserSearch || latestSearchRef.current;
      const params = new URLSearchParams(activeSearch);
      params.set("eval_clock_ist", nextClockIst);
      latestSearchRef.current = params.toString();
      const safePath =
        pathname === "/bot-check" ? "/tip-check" : pathname || "/";
      const nextUrl = `${safePath}?${params.toString()}`;
      if (typeof window !== "undefined") {
        window.history.replaceState(null, "", nextUrl);
      } else {
        router.replace(nextUrl, { scroll: false });
      }
    },
    [pathname, router],
  );

  const notifyChannelLinkChanged = useCallback((): void => {
    setChannelsRefreshNonce((n) => n + 1);
  }, []);

  const openQrModal = useCallback((): void => {
    setQrError(undefined);
    setQrUnlinkResult(null);
    setIsQrModalOpen(true);
  }, []);

  const closeQrModal = useCallback((): void => {
    setIsQrModalOpen(false);
    setQrSessionId(null);
    setQrStatus(undefined);
    setQrError(undefined);
    setQrLoading(false);
    setQrUnlinkResult(null);
  }, []);

  const handleStartQrSession = useCallback(async (): Promise<void> => {
    setQrLoading(true);
    setQrError(undefined);
    setQrUnlinkResult(null);
    try {
      const started = await startQrSession(
        { dpdp_consent_accepted: true },
        { evalClockIst },
      );
      setQrSessionId(started.qr_session_id);
      setQrStatus(started.status);
    } catch (err: unknown) {
      setQrError(err);
    } finally {
      setQrLoading(false);
    }
  }, [evalClockIst]);

  const handleSimulateQrStep = useCallback(
    async (step: "scan" | "expire" | "flood_wait"): Promise<void> => {
      if (!qrSessionId) return;
      setQrLoading(true);
      setQrError(undefined);
      try {
        const nextStatus = await pollQrSessionStatus(qrSessionId, {
          simulateStep: step,
          evalClockIst,
        });
        setQrStatus(nextStatus);
      } catch (err: unknown) {
        setQrError(err);
      } finally {
        setQrLoading(false);
      }
    },
    [evalClockIst, qrSessionId],
  );

  const handleBindQrChannel = useCallback(
    async (channelId: ChannelId): Promise<void> => {
      if (!qrSessionId) return;
      setQrLoading(true);
      setQrError(undefined);
      try {
        const bound = await bindQrChannel(
          qrSessionId,
          { channel_id: channelId },
          { evalClockIst },
        );
        setQrStatus(bound);
        setChannelsRefreshNonce((n) => n + 1);
      } catch (err: unknown) {
        setQrError(err);
      } finally {
        setQrLoading(false);
      }
    },
    [evalClockIst, qrSessionId],
  );

  const handleUnlinkQrChannel = useCallback(
    async (channelId: ChannelId): Promise<void> => {
      setQrLoading(true);
      setQrError(undefined);
      try {
        const res = await unlinkTelegramChannel(
          { channel_id: channelId },
          { evalClockIst },
        );
        setQrUnlinkResult(res);
        setChannelsRefreshNonce((n) => n + 1);
      } catch (err: unknown) {
        setQrError(err);
      } finally {
        setQrLoading(false);
      }
    },
    [evalClockIst],
  );

  const handleOpenBoundAudit = useCallback(
    (channelId: ChannelId): void => {
      closeQrModal();
      router.push(buildHrefWithClock(`/channels/${channelId}`, evalClockIst));
    },
    [closeQrModal, evalClockIst, router],
  );

  const qrModalScreenState = useMemo(
    () =>
      deriveQrModalState({
        isLoading: qrLoading,
        status: qrStatus,
        error: qrError,
      }),
    [qrError, qrLoading, qrStatus],
  );

  const contextValue = useMemo<AppShellContextValue>(
    () => ({
      evalClockIst,
      setEvalClockIst,
      isLocalDemoMode,
      isQrModalOpen,
      openQrModal,
      closeQrModal,
      channelsRefreshNonce,
      notifyChannelLinkChanged,
    }),
    [
      channelsRefreshNonce,
      closeQrModal,
      evalClockIst,
      isLocalDemoMode,
      isQrModalOpen,
      notifyChannelLinkChanged,
      openQrModal,
      setEvalClockIst,
    ],
  );

  return (
    <AppShellContext.Provider value={contextValue}>
      <Suspense fallback={null}>
        <UrlClockSynchronizer onUrlSync={handleUrlSync} />
      </Suspense>
      {children}
      <TelegramQrLinkModal
        isOpen={isQrModalOpen}
        onClose={closeQrModal}
        screenState={qrModalScreenState}
        onStartSession={handleStartQrSession}
        onSimulateStep={handleSimulateQrStep}
        onBindChannel={handleBindQrChannel}
        onUnlinkChannel={handleUnlinkQrChannel}
        onOpenBoundAudit={handleOpenBoundAudit}
        unlinkResult={qrUnlinkResult}
        isLocalDemoMode={isLocalDemoMode}
      />
    </AppShellContext.Provider>
  );
}
