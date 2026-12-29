"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Lock,
  QrCode,
  RefreshCw,
  ShieldCheck,
  Unlink,
  X,
} from "lucide-react";
import type {
  ChannelId,
  QrSessionStatusResponse,
  UnlinkChannelResponse,
} from "@truepnl/contracts";
import { assertNeverUiState, type UiScreenState } from "../../tokens/ui-states";
import { formatIstDateTime } from "../lib/formatters";

export interface TelegramQrLinkModalProps {
  readonly isOpen: boolean;
  readonly onClose: () => void;
  readonly screenState: UiScreenState<QrSessionStatusResponse>;
  readonly onStartSession: () => Promise<void> | void;
  readonly onSimulateStep?: (step: "scan" | "expire" | "flood_wait") => Promise<void> | void;
  readonly onBindChannel: (channelId: ChannelId) => Promise<void> | void;
  readonly onUnlinkChannel?: (channelId: ChannelId) => Promise<void> | void;
  readonly onOpenBoundAudit?: (channelId: ChannelId) => void;
  readonly unlinkResult?: UnlinkChannelResponse | null;
  readonly isLocalDemoMode?: boolean;
}

function renderDeterministicQrSvg(uri: string): React.JSX.Element {
  const cells: React.JSX.Element[] = [];
  const grid = 15;
  for (let r = 0; r < grid; r += 1) {
    for (let c = 0; c < grid; c += 1) {
      const isCornerFinder =
        (r < 4 && c < 4) || (r < 4 && c >= grid - 4) || (r >= grid - 4 && c < 4);
      const charCode = uri.charCodeAt((r * grid + c) % Math.max(1, uri.length));
      const filled = isCornerFinder || (charCode + r * 7 + c * 13) % 3 === 0;
      if (filled) {
        cells.push(
          <rect
            key={`${r}-${c}`}
            x={c * 10 + 10}
            y={r * 10 + 10}
            width={8}
            height={8}
            rx={1.5}
            fill="#0F172A"
          />,
        );
      }
    }
  }
  return (
    <svg
      viewBox="0 0 170 170"
      role="img"
      aria-label="Telegram scoped login QR code"
      className="mx-auto h-40 w-40 rounded-lg border border-hairline bg-surface p-2"
    >
      <rect width="170" height="170" fill="#FFFFFF" />
      {cells}
    </svg>
  );
}

export function TelegramQrLinkModal({
  isOpen,
  onClose,
  screenState,
  onStartSession,
  onSimulateStep,
  onBindChannel,
  onUnlinkChannel,
  onOpenBoundAudit,
  unlinkResult = null,
  isLocalDemoMode = true,
}: TelegramQrLinkModalProps): React.JSX.Element | null {
  const modalRef = useRef<HTMLDivElement | null>(null);
  const closeBtnRef = useRef<HTMLButtonElement | null>(null);
  const [consentChecked, setConsentChecked] = useState<boolean>(false);
  const [pickedChannelId, setPickedChannelId] = useState<ChannelId | null>(null);

  useEffect(() => {
    if (!isOpen) return undefined;
    const prevFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    closeBtnRef.current?.focus();

    const onKeyDown = (e: KeyboardEvent): void => {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      prevFocus?.focus();
    };
  }, [isOpen, onClose]);

  if (!isOpen) {
    return null;
  }

  const renderConsentForm = (): React.JSX.Element => (
    <div data-testid="qr-modal-consent-step" className="space-y-4">
      <div className="rounded-lg border border-hairline bg-subtle p-4 text-xs leading-relaxed text-ink-secondary space-y-2">
        <p className="font-semibold text-ink-primary">
          DPDP Act 2023 Informed Consent &amp; Socket Zero-DM Firewall
        </p>
        <p>
          1. Scanning registers a read-only audit bridge inside your Telegram{" "}
          <strong>Settings &gt; Devices</strong> list.
        </p>
        <p>
          2. <strong>Zero-DM Firewall:</strong> All private chats (`PeerUser`) and family groups
          (`PeerChat`) are dropped at the socket boundary before serialization. Only the single
          broadcast channel you select is archived.
        </p>
        <p className="text-ink-muted">
          Hindi Summary: Aapke niji chats aur DMs kabhi read ya store nahi hote. Sirf chuna hua
          Telegram channel audit hota hai, aur aap 1-click mein session unlink kar sakte hain.
        </p>
      </div>

      <label className="min-h-tap flex cursor-pointer items-start gap-3 rounded-lg border border-hairline bg-surface p-3.5 text-xs text-ink-primary">
        <input
          type="checkbox"
          checked={consentChecked}
          data-testid="dpdp-consent-checkbox"
          onChange={(e) => setConsentChecked(e.target.checked)}
          className="mt-0.5 h-5 w-5 shrink-0 accent-ink-primary"
        />
        <span>
          I consent to linking a single selected Telegram broadcast channel for paper-trade
          forensic auditing and understand I can revoke the device session and destroy its encryption
          key at any time.
        </span>
      </label>

      <button
        type="button"
        disabled={!consentChecked}
        data-testid="generate-qr-token-btn"
        onClick={() => void onStartSession()}
        className="min-h-tap flex w-full items-center justify-center gap-2 rounded-lg bg-ink-primary px-4 py-3 text-sm font-semibold text-surface disabled:cursor-not-allowed disabled:opacity-50"
      >
        <QrCode className="h-4 w-4" aria-hidden="true" />
        <span>Generate Scoped QR Login Token</span>
      </button>
    </div>
  );

  const renderStatusView = (status: QrSessionStatusResponse): React.JSX.Element => {
    switch (status.state) {
      case "AWAITING_SCAN":
        return (
          <div data-testid="qr-state-awaiting-scan" className="space-y-4 text-center">
            {renderDeterministicQrSvg(status.qr_login_uri)}
            <div className="space-y-1">
              <p className="text-sm font-semibold text-ink-primary">
                Open Telegram &gt; Settings &gt; Devices &gt; Link Desktop Device
              </p>
              <p className="inline-flex items-center gap-1 font-mono text-xs text-ink-muted tabular-nums">
                <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Token expires in {status.expires_in_sec}s</span>
              </p>
            </div>

            {isLocalDemoMode && onSimulateStep && (
              <div className="space-y-2 rounded-lg border border-dashed border-hairline bg-subtle p-3 text-left">
                <p className="font-mono text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                  Local Demo Simulation Controls
                </p>
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                  <button
                    type="button"
                    data-testid="sim-qr-scan-btn"
                    onClick={() => void onSimulateStep("scan")}
                    className="min-h-tap min-w-tap rounded-md border border-hairline bg-surface px-2.5 py-2 text-xs font-semibold text-ink-primary hover:bg-subtle"
                  >
                    Simulate Phone QR Scan
                  </button>
                  <button
                    type="button"
                    data-testid="sim-qr-expire-btn"
                    onClick={() => void onSimulateStep("expire")}
                    className="min-h-tap min-w-tap rounded-md border border-hairline bg-surface px-2.5 py-2 text-xs font-semibold text-ink-secondary hover:bg-subtle"
                  >
                    Simulate 30s Expiry
                  </button>
                  <button
                    type="button"
                    data-testid="sim-qr-flood-btn"
                    onClick={() => void onSimulateStep("flood_wait")}
                    className="min-h-tap min-w-tap rounded-md border border-severity-critical-border bg-severity-critical-bg px-2.5 py-2 text-xs font-semibold text-severity-critical-ink"
                  >
                    Simulate FLOOD_WAIT
                  </button>
                </div>
              </div>
            )}
          </div>
        );

      case "SCANNED_PICK_CHANNEL": {
        const effectiveSelected = pickedChannelId ?? status.channels[0]?.channel_id ?? null;
        return (
          <div data-testid="qr-state-pick-channel" className="space-y-4">
            <div className="rounded-lg border border-severity-verified-border bg-severity-verified-bg p-3 text-xs text-severity-verified-ink">
              <p className="font-semibold">
                [VERIFIED] Zero-DM Firewall stripped all personal chats. Choose 1 broadcast channel:
              </p>
            </div>

            <div role="radiogroup" aria-label="Broadcast channels available to bind" className="space-y-2">
              {status.channels.map((ch) => {
                const selected = effectiveSelected === ch.channel_id;
                return (
                  <button
                    key={ch.channel_id}
                    type="button"
                    role="radio"
                    aria-checked={selected}
                    data-testid={`pick-channel-${ch.channel_id}`}
                    onClick={() => setPickedChannelId(ch.channel_id)}
                    className={`min-h-tap flex w-full items-center justify-between rounded-lg border px-3.5 py-2.5 text-left text-xs ${
                      selected
                        ? "border-ink-primary bg-subtle font-semibold text-ink-primary"
                        : "border-hairline bg-surface text-ink-secondary"
                    }`}
                  >
                    <div>
                      <span className="block text-sm font-bold text-ink-primary">{ch.title}</span>
                      <span className="font-mono text-[11px] text-ink-muted">
                        {ch.handle ?? "Private VIP Invite"} ({ch.channel_id})
                      </span>
                    </div>
                    {ch.noforwards && (
                      <span className="rounded border border-hairline bg-surface px-2 py-0.5 font-mono text-[10px] text-ink-muted">
                        noforwards
                      </span>
                    )}
                  </button>
                );
              })}
            </div>

            <button
              type="button"
              disabled={effectiveSelected === null}
              data-testid="bind-selected-channel-btn"
              onClick={() => {
                if (effectiveSelected !== null) {
                  void onBindChannel(effectiveSelected);
                }
              }}
              className="min-h-tap w-full rounded-lg bg-ink-primary px-4 py-2.5 text-sm font-semibold text-surface disabled:opacity-50"
            >
              Bind Selected Channel &amp; Snapshot Join Cohort
            </button>
          </div>
        );
      }

      case "BOUND":
        return (
          <div data-testid="qr-state-bound" className="space-y-4">
            <div className="rounded-lg border border-severity-verified-border bg-severity-verified-bg p-4 text-xs text-severity-verified-ink space-y-1">
              <div className="flex items-center gap-1.5 font-bold">
                <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                <span>[BOUND] Channel Scoped &amp; Cohort Baseline Locked</span>
              </div>
              <p className="font-mono tabular-nums">
                Channel: {status.channel_id} | Joined: {formatIstDateTime(status.joined_at_ist)}
              </p>
            </div>

            {status.quarantined_backfill_edits_count > 0 && (
              <div
                data-testid="quarantined-backfill-notice"
                className="rounded-lg border border-severity-warning-border bg-severity-warning-bg p-3.5 text-xs text-severity-warning-ink"
              >
                <p className="font-mono font-bold">[PARTIAL OR QUARANTINED]</p>
                <p className="mt-1 tabular-nums">
                  {status.quarantined_backfill_edits_count} pre-join message(s) carried post-post
                  edit timestamps without live witness proof and were quarantined from profitable
                  backfill claims.
                </p>
              </div>
            )}

            <div className="flex flex-wrap gap-2">
              {onOpenBoundAudit && (
                <button
                  type="button"
                  onClick={() => onOpenBoundAudit(status.channel_id)}
                  className="min-h-tap min-w-tap flex-1 rounded-lg bg-ink-primary px-4 py-2.5 text-xs font-semibold text-surface"
                >
                  Open Channel Forensic Audit
                </button>
              )}
              {onUnlinkChannel && (
                <button
                  type="button"
                  data-testid="unlink-channel-btn"
                  onClick={() => void onUnlinkChannel(status.channel_id)}
                  className="min-h-tap min-w-tap inline-flex items-center justify-center gap-1.5 rounded-lg border border-severity-critical-border bg-severity-critical-bg px-4 py-2.5 text-xs font-semibold text-severity-critical-ink"
                >
                  <Unlink className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>1-Click Cryptographic Unlink</span>
                </button>
              )}
            </div>
          </div>
        );

      case "EXPIRED":
        return (
          <div data-testid="qr-state-expired" className="space-y-3 rounded-lg border border-severity-embargo-border bg-severity-embargo-bg p-4 text-xs text-severity-embargo-ink">
            <p className="font-mono font-bold">[QR TOKEN EXPIRED]</p>
            <p>The 30-second Telegram QR token expired before scanning. Generate a fresh token.</p>
            <button
              type="button"
              onClick={() => void onStartSession()}
              className="min-h-tap min-w-tap inline-flex items-center gap-1.5 rounded-lg bg-ink-primary px-4 py-2 text-xs font-semibold text-surface"
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Refresh QR Token</span>
            </button>
          </div>
        );

      case "FLOOD_WAIT_ERROR":
        return (
          <div data-testid="qr-state-flood-wait" className="rounded-lg border border-severity-critical-border bg-severity-critical-bg p-4 text-xs text-severity-critical-ink">
            <p className="font-mono font-bold">[FLOOD_WAIT COOLDOWN]</p>
            <p className="mt-1 tabular-nums">
              Telegram rate-limit active. Retry after {status.retry_after_sec} seconds.
            </p>
          </div>
        );

      default: {
        const _exhaustive: never = status;
        return _exhaustive;
      }
    }
  };

  const renderModalBody = (): React.JSX.Element => {
    if (unlinkResult !== null) {
      return (
        <div
          data-testid="unlink-confirmation-card"
          className="space-y-3 rounded-lg border border-severity-verified-border bg-severity-verified-bg p-4 text-xs text-severity-verified-ink"
        >
          <div className="flex items-center gap-2 font-bold">
            <ShieldCheck className="h-4 w-4" aria-hidden="true" />
            <span>4-Step Cryptographic Unlink Completed</span>
          </div>
          <ul className="space-y-1 font-mono text-[11px]">
            <li>MTProto auth.logOut: {String(unlinkResult.mtproto_logged_out)}</li>
            <li>AES-256-GCM DEK Destroyed: {String(unlinkResult.dek_destroyed)}</li>
            <li>Public Audit Chain Preserved: {String(unlinkResult.channel_chain_preserved)}</li>
          </ul>
        </div>
      );
    }

    switch (screenState.kind) {
      case "empty":
        return renderConsentForm();
      case "loading":
        return (
          <div role="status" aria-live="polite" data-testid="qr-modal-loading" className="space-y-3 py-6 text-center">
            <div className="mx-auto h-36 w-36 animate-pulse rounded-lg bg-subtle" />
            <p className="font-mono text-xs text-ink-muted">Negotiating scoped MTProto QR token...</p>
          </div>
        );
      case "stale_or_embargoed":
        return screenState.data ? (
          renderStatusView(screenState.data)
        ) : (
          <div className="rounded-lg border border-severity-embargo-border bg-severity-embargo-bg p-4 text-xs text-severity-embargo-ink">
            <Lock className="mb-1 h-4 w-4" aria-hidden="true" />
            <p>Session expired ({screenState.embargoLiftsAtIst}).</p>
            <button
              type="button"
              onClick={() => void onStartSession()}
              className="mt-3 min-h-tap min-w-tap rounded-lg bg-ink-primary px-4 py-2 text-xs font-semibold text-surface"
            >
              Refresh QR Token
            </button>
          </div>
        );
      case "disputed_or_partial":
      case "populated":
        return renderStatusView(screenState.data);
      case "error":
        return (
          <div
            role="alert"
            data-testid="qr-modal-error"
            className="space-y-3 rounded-lg border border-severity-critical-border bg-severity-critical-bg p-4 text-xs text-severity-critical-ink"
          >
            <div className="flex items-start gap-2">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <div>
                <p className="font-mono font-bold">[{screenState.errorCode}]</p>
                <p className="mt-1">{screenState.message}</p>
              </div>
            </div>
            <button
              type="button"
              data-testid="qr-retry-btn"
              onClick={() => void onStartSession()}
              className="min-h-tap min-w-tap inline-flex items-center gap-1.5 rounded-lg border border-severity-critical-ink bg-surface px-4 py-2 font-semibold text-severity-critical-ink"
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>
                {screenState.retryAfterSec !== undefined
                  ? `Retry After ${screenState.retryAfterSec}s Cooldown`
                  : "Retry Session"}
              </span>
            </button>
          </div>
        );
      default:
        return assertNeverUiState(screenState);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-[1px]">
      <div
        ref={modalRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="telegram-qr-modal-title"
        data-testid="telegram-qr-link-modal"
        className="w-full max-w-lg rounded-xl border border-hairline bg-surface p-5 shadow-2xl"
      >
        <div className="flex items-center justify-between border-b border-hairline pb-3.5">
          <div>
            <p className="font-mono text-[11px] uppercase tracking-wider text-ink-muted">
              Selected-Channel Scoped MTProto Bridge
            </p>
            <h2 id="telegram-qr-modal-title" className="text-base font-bold text-ink-primary">
              Link Telegram VIP or Public Channel via QR
            </h2>
          </div>
          <button
            ref={closeBtnRef}
            type="button"
            aria-label="Close QR link modal"
            data-testid="close-qr-modal-btn"
            onClick={onClose}
            className="min-h-tap min-w-tap inline-flex items-center justify-center rounded-lg border border-hairline bg-subtle text-ink-primary"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        <div className="mt-4">{renderModalBody()}</div>
      </div>
    </div>
  );
}
