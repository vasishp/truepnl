import {
  DEFAULT_LOCAL_REF_CLOCK_IST,
  ReactionLagSecSchema,
  WindowKeySchema,
  type ReactionLagSec,
  type WindowKey,
} from "@truepnl/contracts";

export interface ParsedAuditQueryParams {
  readonly windowKey: WindowKey;
  readonly lagSec: ReactionLagSec;
  readonly excludeNoSl: boolean;
  readonly joinedAt: string | undefined;
  readonly evalClockIst: string | undefined;
}

export function isLocalDemoEnvironment(): boolean {
  const pubEnv =
    typeof process !== "undefined" ? process.env["NEXT_PUBLIC_TRUEPNL_ENV"] : undefined;
  return pubEnv !== "cloud";
}

export function buildHrefWithClock(pathname: string, evalClockIst: string): string {
  const params = new URLSearchParams();
  params.set("eval_clock_ist", evalClockIst || DEFAULT_LOCAL_REF_CLOCK_IST);
  return `${pathname}?${params.toString()}`;
}

export function parseReactionLagParam(raw: string | null): ReactionLagSec {
  if (raw === null) {
    return 60;
  }
  const numeric = Number.parseInt(raw, 10);
  const parsed = ReactionLagSecSchema.safeParse(numeric);
  return parsed.success ? parsed.data : 60;
}

export function parseWindowKeyParam(raw: string | null): WindowKey {
  if (raw === null) {
    return "90d";
  }
  const parsed = WindowKeySchema.safeParse(raw);
  return parsed.success ? parsed.data : "90d";
}

export function parseAuditSearchParams(
  getter: { get(name: string): string | null },
): ParsedAuditQueryParams {
  const windowKey = parseWindowKeyParam(getter.get("window"));
  const lagRaw = getter.get("lag") ?? getter.get("lag_sec");
  const lagSec = parseReactionLagParam(lagRaw);
  const excludeRaw = getter.get("excludeNoSl") ?? getter.get("exclude_no_sl");
  const excludeNoSl = excludeRaw === "true";
  const joinedRaw = getter.get("joinedAt") ?? getter.get("joined_at");
  const joinedAt = joinedRaw && joinedRaw.trim().length > 0 ? joinedRaw.trim() : undefined;
  const clockRaw = getter.get("eval_clock_ist");
  const evalClockIst = clockRaw && clockRaw.trim().length > 0 ? clockRaw.trim() : undefined;

  return {
    windowKey,
    lagSec,
    excludeNoSl,
    joinedAt,
    evalClockIst,
  };
}

export function serializeAuditSearchParams(input: {
  readonly windowKey: WindowKey;
  readonly lagSec: ReactionLagSec;
  readonly excludeNoSl: boolean;
  readonly joinedAt?: string;
  readonly evalClockIst?: string;
}): string {
  const params = new URLSearchParams();
  params.set("window", input.windowKey);
  params.set("lag", String(input.lagSec));
  params.set("excludeNoSl", String(input.excludeNoSl));
  if (input.windowKey === "since_joined" && input.joinedAt) {
    params.set("joinedAt", input.joinedAt);
  }
  if (input.evalClockIst) {
    params.set("eval_clock_ist", input.evalClockIst);
  }
  return params.toString();
}
