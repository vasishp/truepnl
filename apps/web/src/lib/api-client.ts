import { z } from "zod";
import {
  BotForwardCheckRequestSchema,
  BotQuickCheckResponseSchema,
  ChannelAuditApiResponseSchema,
  ChannelIdSchema,
  ChannelsListApiResponseSchema,
  DisputeNoteRequestSchema,
  DisputeNoteResponseSchema,
  HealthApiResponseSchema,
  QrBindChannelRequestSchema,
  QrSessionStartRequestSchema,
  QrSessionStartResponseSchema,
  QrSessionStatusResponseSchema,
  TradeTamperAndCostProofSchema,
  UnlinkChannelRequestSchema,
  UnlinkChannelResponseSchema,
  type BotForwardCheckRequest,
  type BotQuickCheckResponse,
  type ChannelAuditApiResponse,
  type ChannelId,
  type ChannelsListApiResponse,
  type DisputeNoteRequest,
  type DisputeNoteResponse,
  type HealthApiResponse,
  type QrBindChannelRequest,
  type QrSessionStartRequest,
  type QrSessionStartResponse,
  type QrSessionStatusResponse,
  type ReactionLagSec,
  type TradeId,
  type TradeTamperAndCostProof,
  type UnlinkChannelRequest,
  type UnlinkChannelResponse,
  type WindowKey,
} from "@truepnl/contracts";
import { ApiClientError } from "./screen-states";

export {
  ApiClientError,
  deriveAuditScreenState,
  deriveBotCheckState,
  deriveChannelsScreenState,
  deriveProofDrawerState,
  deriveQrModalState,
} from "./screen-states";

export const DEFAULT_API_BASE_URL = "http://127.0.0.1:8080" as const;

const ApiErrorBodySchema = z
  .object({
    detail: z.union([
      z.string(),
      z.object({
        code: z.string().optional(),
        message: z.string().optional(),
        retry_after_sec: z.number().optional(),
      }),
    ]),
  })
  .passthrough();

export interface RequestCommonOptions {
  readonly evalClockIst?: string;
  readonly baseUrl?: string;
  readonly signal?: AbortSignal;
}

export function resolveApiBaseUrl(explicitBaseUrl?: string): string {
  const raw =
    explicitBaseUrl ??
    (typeof process !== "undefined" ? process.env["NEXT_PUBLIC_API_BASE_URL"] : undefined) ??
    DEFAULT_API_BASE_URL;
  return raw.replace(/\/+$/, "");
}

async function requestValidatedJson<TSchema extends z.ZodTypeAny>(
  url: string,
  init: RequestInit,
  schema: TSchema,
): Promise<z.output<TSchema>> {
  let response: Response;
  try {
    response = await fetch(url, init);
  } catch (err: unknown) {
    const msg = err instanceof Error ? err.message : "Network request failed";
    throw new ApiClientError(0, "NETWORK_ERROR", msg);
  }

  let rawPayload: unknown = null;
  try {
    rawPayload = await response.json();
  } catch {
    if (!response.ok) {
      throw new ApiClientError(
        response.status,
        `HTTP_${response.status}`,
        `Request failed with HTTP ${response.status}`,
      );
    }
    throw new ApiClientError(response.status, "INVALID_JSON", "Response body is not valid JSON");
  }

  if (!response.ok) {
    const parsedErr = ApiErrorBodySchema.safeParse(rawPayload);
    if (parsedErr.success) {
      const detail = parsedErr.data.detail;
      if (typeof detail === "string") {
        const code =
          response.status === 403 && detail.toUpperCase().includes("EMBARGO")
            ? "EMBARGO_ACTIVE"
            : `HTTP_${response.status}`;
        throw new ApiClientError(response.status, code, detail);
      }
      throw new ApiClientError(
        response.status,
        detail.code ?? `HTTP_${response.status}`,
        detail.message ?? `Request failed with HTTP ${response.status}`,
        detail.retry_after_sec,
      );
    }
    throw new ApiClientError(
      response.status,
      `HTTP_${response.status}`,
      `Request failed with HTTP ${response.status}`,
    );
  }

  const validated = schema.safeParse(rawPayload);
  if (!validated.success) {
    throw new ApiClientError(
      response.status,
      "ZOD_VALIDATION_ERROR",
      `Boundary validation failed: ${validated.error.issues.map((i) => i.message).join("; ")}`,
    );
  }
  return validated.data;
}

export async function fetchHealth(options?: RequestCommonOptions): Promise<HealthApiResponse> {
  const base = resolveApiBaseUrl(options?.baseUrl);
  return requestValidatedJson(
    `${base}/api/v1/health`,
    { method: "GET", signal: options?.signal },
    HealthApiResponseSchema,
  );
}

export async function fetchChannelsList(
  options?: RequestCommonOptions,
): Promise<ChannelsListApiResponse> {
  const base = resolveApiBaseUrl(options?.baseUrl);
  const query = new URLSearchParams();
  if (options?.evalClockIst) {
    query.set("eval_clock_ist", options.evalClockIst);
  }
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return requestValidatedJson(
    `${base}/api/v1/channels${suffix}`,
    { method: "GET", signal: options?.signal },
    ChannelsListApiResponseSchema,
  );
}

export interface FetchChannelAuditParams extends RequestCommonOptions {
  readonly window?: WindowKey;
  readonly lagSec?: ReactionLagSec;
  readonly joinedAt?: string;
  readonly excludeNoSl?: boolean;
}

export async function fetchChannelAudit(
  channelId: ChannelId,
  params?: FetchChannelAuditParams,
): Promise<ChannelAuditApiResponse> {
  const base = resolveApiBaseUrl(params?.baseUrl);
  const query = new URLSearchParams();
  if (params?.window) query.set("window", params.window);
  if (params?.lagSec !== undefined) query.set("lag_sec", String(params.lagSec));
  if (params?.joinedAt) query.set("joined_at", params.joinedAt);
  if (params?.excludeNoSl !== undefined) query.set("exclude_no_sl", String(params.excludeNoSl));
  if (params?.evalClockIst) query.set("eval_clock_ist", params.evalClockIst);
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return requestValidatedJson(
    `${base}/api/v1/channels/${encodeURIComponent(channelId)}/audit${suffix}`,
    { method: "GET", signal: params?.signal },
    ChannelAuditApiResponseSchema,
  );
}

export async function fetchTradeProof(
  channelId: ChannelId,
  tradeId: TradeId,
  options?: RequestCommonOptions,
): Promise<TradeTamperAndCostProof> {
  const base = resolveApiBaseUrl(options?.baseUrl);
  const query = new URLSearchParams();
  if (options?.evalClockIst) {
    query.set("eval_clock_ist", options.evalClockIst);
  }
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return requestValidatedJson(
    `${base}/api/v1/channels/${encodeURIComponent(channelId)}/trades/${encodeURIComponent(tradeId)}/proof${suffix}`,
    { method: "GET", signal: options?.signal },
    TradeTamperAndCostProofSchema,
  );
}

export async function submitTradeDispute(
  channelId: ChannelId,
  tradeId: TradeId,
  body: DisputeNoteRequest,
  options?: RequestCommonOptions,
): Promise<DisputeNoteResponse> {
  const parsedBody = DisputeNoteRequestSchema.parse(body);
  const base = resolveApiBaseUrl(options?.baseUrl);
  return requestValidatedJson(
    `${base}/api/v1/channels/${encodeURIComponent(channelId)}/trades/${encodeURIComponent(tradeId)}/dispute`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(parsedBody),
      signal: options?.signal,
    },
    DisputeNoteResponseSchema,
  );
}

export async function runBotForwardCheck(
  body: BotForwardCheckRequest,
  options?: RequestCommonOptions,
): Promise<BotQuickCheckResponse> {
  const payload: BotForwardCheckRequest =
    options?.evalClockIst !== undefined && body.eval_clock_ist === undefined
      ? { ...body, eval_clock_ist: options.evalClockIst }
      : body;
  const parsedBody = BotForwardCheckRequestSchema.parse(payload);
  const base = resolveApiBaseUrl(options?.baseUrl);
  return requestValidatedJson(
    `${base}/api/v1/bot/forward-check`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(parsedBody),
      signal: options?.signal,
    },
    BotQuickCheckResponseSchema,
  );
}

export async function startQrSession(
  body: QrSessionStartRequest,
  options?: RequestCommonOptions,
): Promise<QrSessionStartResponse> {
  const parsedBody = QrSessionStartRequestSchema.parse(body);
  const base = resolveApiBaseUrl(options?.baseUrl);
  return requestValidatedJson(
    `${base}/api/v1/telegram/qr-session`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(parsedBody),
      signal: options?.signal,
    },
    QrSessionStartResponseSchema,
  );
}

export interface PollQrOptions extends RequestCommonOptions {
  readonly simulateStep?: "scan" | "expire" | "flood_wait";
}

export async function pollQrSessionStatus(
  qrSessionId: string,
  options?: PollQrOptions,
): Promise<QrSessionStatusResponse> {
  const base = resolveApiBaseUrl(options?.baseUrl);
  const query = new URLSearchParams();
  if (options?.simulateStep) {
    query.set("simulate_step", options.simulateStep);
  }
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return requestValidatedJson(
    `${base}/api/v1/telegram/qr-session/${encodeURIComponent(qrSessionId)}${suffix}`,
    { method: "GET", signal: options?.signal },
    QrSessionStatusResponseSchema,
  );
}

const QrBoundResponseSchema = z
  .object({
    state: z.literal("BOUND"),
    channel_id: ChannelIdSchema,
    joined_at_ist: z.string(),
    quarantined_backfill_edits_count: z.number().int(),
  })
  .strict();

export async function bindQrChannel(
  qrSessionId: string,
  body: QrBindChannelRequest,
  options?: RequestCommonOptions,
): Promise<Extract<QrSessionStatusResponse, { state: "BOUND" }>> {
  const parsedBody = QrBindChannelRequestSchema.parse(body);
  const base = resolveApiBaseUrl(options?.baseUrl);
  return requestValidatedJson(
    `${base}/api/v1/telegram/qr-session/${encodeURIComponent(qrSessionId)}/bind`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(parsedBody),
      signal: options?.signal,
    },
    QrBoundResponseSchema,
  );
}

export async function unlinkTelegramChannel(
  body: UnlinkChannelRequest,
  options?: RequestCommonOptions,
): Promise<UnlinkChannelResponse> {
  const parsedBody = UnlinkChannelRequestSchema.parse(body);
  const base = resolveApiBaseUrl(options?.baseUrl);
  return requestValidatedJson(
    `${base}/api/v1/telegram/unlink`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(parsedBody),
      signal: options?.signal,
    },
    UnlinkChannelResponseSchema,
  );
}
