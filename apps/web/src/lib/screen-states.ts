import type {
  BotQuickCheckResponse,
  ChannelAuditApiResponse,
  ChannelSummaryCard,
  QrSessionStatusResponse,
  TradeTamperAndCostProof,
} from "@truepnl/contracts";
import type { UiScreenState } from "../../tokens/ui-states";

export class ApiClientError extends Error {
  public readonly status: number;
  public readonly errorCode: string;
  public readonly retryAfterSec?: number;

  public constructor(
    status: number,
    errorCode: string,
    message: string,
    retryAfterSec?: number,
  ) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.errorCode = errorCode;
    if (retryAfterSec !== undefined) {
      this.retryAfterSec = retryAfterSec;
    }
  }
}

function toErrorState<T>(error: unknown): UiScreenState<T> {
  if (error instanceof ApiClientError) {
    return {
      kind: "error",
      errorCode: error.errorCode,
      message: error.message,
      ...(error.retryAfterSec !== undefined ? { retryAfterSec: error.retryAfterSec } : {}),
    };
  }
  const msg = error instanceof Error ? error.message : "Unexpected client error";
  return { kind: "error", errorCode: "CLIENT_ERROR", message: msg };
}

export function deriveChannelsScreenState(input: {
  readonly isLoading: boolean;
  readonly channels?: readonly ChannelSummaryCard[];
  readonly error?: unknown;
}): UiScreenState<readonly ChannelSummaryCard[]> {
  if (input.isLoading) return { kind: "loading" };
  if (input.error !== undefined && input.error !== null) return toErrorState(input.error);
  const list = input.channels ?? [];
  if (list.length === 0) {
    return { kind: "empty", message: "Zero audited Telegram channels match the selected filter." };
  }
  if (list.some((c) => c.embargoed_open_trades_count > 0)) {
    return {
      kind: "stale_or_embargoed",
      embargoLiftsAtIst: "15:45 IST",
      data: list,
    };
  }
  if (list.some((c) => c.has_scam_alert || c.unparsed_media_call_rate_pct > 20)) {
    const reasons: string[] = [];
    if (list.some((c) => c.has_scam_alert)) {
      reasons.push("Active APK or unverified UPI warning present on channel list.");
    }
    if (list.some((c) => c.unparsed_media_call_rate_pct > 20)) {
      reasons.push("Elevated unparsed media call rate (> 20%) detected.");
    }
    return { kind: "disputed_or_partial", reasons, data: list };
  }
  return { kind: "populated", data: list };
}

export function deriveAuditScreenState(input: {
  readonly isLoading: boolean;
  readonly audit?: ChannelAuditApiResponse;
  readonly error?: unknown;
}): UiScreenState<Extract<ChannelAuditApiResponse, { status: "POPULATED_AUDIT" }>> {
  if (input.isLoading) return { kind: "loading" };
  if (input.error !== undefined && input.error !== null) return toErrorState(input.error);
  if (!input.audit || input.audit.status === "EMPTY_CHANNEL") {
    return {
      kind: "empty",
      message: "Zero executable trade signals recorded on this Telegram channel yet.",
    };
  }
  const data = input.audit;
  if (data.embargoed_open_trades_count > 0) {
    const firstEmbargoed = data.trades.find((t) => t.kind === "EMBARGOED_INTRADAY_TRADE");
    const liftsAt =
      firstEmbargoed?.kind === "EMBARGOED_INTRADAY_TRADE"
        ? firstEmbargoed.embargo_until_ist
        : "15:45 IST";
    return { kind: "stale_or_embargoed", embargoLiftsAtIst: liftsAt, data };
  }
  const hasDisputedRow = data.trades.some(
    (t) => t.kind === "SETTLED_INSPECTABLE_TRADE" && t.is_disputed_parse,
  );
  if (
    data.unparsed_media.unparsed_media_call_rate_pct > 10 ||
    data.has_stream_gap_warning ||
    hasDisputedRow
  ) {
    const reasons: string[] = [];
    if (data.unparsed_media.unparsed_media_call_rate_pct > 10) {
      reasons.push(
        `Unparsed media call rate is ${data.unparsed_media.unparsed_media_call_rate_pct.toFixed(1)}%.`,
      );
    }
    if (data.has_stream_gap_warning) {
      reasons.push("MTProto stream gap boundary recorded and recovered via backfill.");
    }
    if (hasDisputedRow) {
      reasons.push("Non-destructive parse dispute note attached to one or more trades.");
    }
    return { kind: "disputed_or_partial", reasons, data };
  }
  return { kind: "populated", data };
}

export function deriveProofDrawerState(input: {
  readonly isLoading: boolean;
  readonly proof?: TradeTamperAndCostProof;
  readonly error?: unknown;
}): UiScreenState<TradeTamperAndCostProof> {
  if (input.isLoading) return { kind: "loading" };
  if (input.error !== undefined && input.error !== null) {
    if (input.error instanceof ApiClientError && input.error.errorCode === "EMBARGO_ACTIVE") {
      return {
        kind: "stale_or_embargoed",
        embargoLiftsAtIst: "15:45 IST",
        data: null,
      };
    }
    return toErrorState(input.error);
  }
  if (!input.proof) {
    return { kind: "empty", message: "Select a settled trade row to inspect its event chain." };
  }
  if (input.proof.execution_status !== "CLOSED") {
    return {
      kind: "empty",
      message: `Signal status is ${input.proof.execution_status} with zero market fills credited.`,
    };
  }
  if (input.proof.noforwards_active || input.proof.is_disputed_parse) {
    const reasons: string[] = [];
    if (input.proof.noforwards_active) {
      reasons.push("Protected channel noforwards flag is active; raw message body is masked.");
    }
    if (input.proof.is_disputed_parse) {
      reasons.push("Non-destructive parse dispute note recorded alongside original v0 P&L.");
    }
    return { kind: "disputed_or_partial", reasons, data: input.proof };
  }
  return { kind: "populated", data: input.proof };
}

export function deriveBotCheckState(input: {
  readonly isLoading: boolean;
  readonly result?: BotQuickCheckResponse;
  readonly error?: unknown;
}): UiScreenState<BotQuickCheckResponse> {
  if (input.isLoading) return { kind: "loading" };
  if (input.error !== undefined && input.error !== null) return toErrorState(input.error);
  if (!input.result) {
    return {
      kind: "empty",
      message: "Paste a forwarded Telegram tip or choose a preset forensic test sample.",
    };
  }
  switch (input.result.verdict) {
    case "INTRADAY_EMBARGO_MASKED":
      return {
        kind: "stale_or_embargoed",
        embargoLiftsAtIst: input.result.embargo_lifts_at_ist,
        data: input.result,
      };
    case "NON_SIGNAL_SCAM_OR_NOISE":
      return {
        kind: "disputed_or_partial",
        reasons: [input.result.objective_summary_copy],
        data: input.result,
      };
    case "SETTLED_3LINE_VERDICT":
      if (input.result.execution_status !== "CLOSED") {
        return {
          kind: "disputed_or_partial",
          reasons: [input.result.objective_summary_copy],
          data: input.result,
        };
      }
      return { kind: "populated", data: input.result };
    default: {
      const _exhaustive: never = input.result;
      return _exhaustive;
    }
  }
}

export function deriveQrModalState(input: {
  readonly isLoading: boolean;
  readonly status?: QrSessionStatusResponse;
  readonly error?: unknown;
}): UiScreenState<QrSessionStatusResponse> {
  if (input.isLoading) return { kind: "loading" };
  if (input.error !== undefined && input.error !== null) return toErrorState(input.error);
  if (!input.status) {
    return {
      kind: "empty",
      message:
        "Review DPDP consent and Socket Zero-DM Firewall disclosure to generate a QR login token.",
    };
  }
  switch (input.status.state) {
    case "EXPIRED":
      return {
        kind: "stale_or_embargoed",
        embargoLiftsAtIst: "30s QR Token Expired",
        data: input.status,
      };
    case "FLOOD_WAIT_ERROR":
      return {
        kind: "error",
        errorCode: "FLOOD_WAIT_ERROR",
        message: `Telegram rate-limit cooldown active. Retry in ${input.status.retry_after_sec} seconds.`,
        retryAfterSec: input.status.retry_after_sec,
      };
    case "BOUND":
      if (input.status.quarantined_backfill_edits_count > 0) {
        return {
          kind: "disputed_or_partial",
          reasons: [
            `${input.status.quarantined_backfill_edits_count} pre-link edited messages quarantined as historical unwitnessed backfill.`,
          ],
          data: input.status,
        };
      }
      return { kind: "populated", data: input.status };
    case "AWAITING_SCAN":
    case "SCANNED_PICK_CHANNEL":
      return { kind: "populated", data: input.status };
    default: {
      const _exhaustive: never = input.status;
      return _exhaustive;
    }
  }
}
