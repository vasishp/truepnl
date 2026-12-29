export const UI_STATE_KINDS = [
  "loading",
  "empty",
  "populated",
  "stale_or_embargoed",
  "disputed_or_partial",
  "error",
] as const;

export type UiStateKind = (typeof UI_STATE_KINDS)[number];

export type UiSeverityTone = "neutral" | "verified" | "warning" | "critical" | "embargo";

export interface UiStateDescriptor {
  readonly kind: UiStateKind;
  readonly badgeLabel: string;
  readonly defaultHeadline: string;
  readonly defaultBody: string;
  readonly primaryActionLabel: string | null;
  readonly ariaLive: "off" | "polite" | "assertive";
  readonly tone: UiSeverityTone;
  readonly reserveSkeletonSpace: boolean;
  readonly minTapTargetPx: 48;
}

export const UI_STATE_DESCRIPTORS = {
  loading: {
    kind: "loading",
    badgeLabel: "[LOADING]",
    defaultHeadline: "Computing paper-trade audit ledger",
    defaultBody:
      "Reconciling archived Telegram events, NSE and BSE candle fills, and statutory transaction costs.",
    primaryActionLabel: null,
    ariaLive: "polite",
    tone: "neutral",
    reserveSkeletonSpace: true,
    minTapTargetPx: 48,
  },
  empty: {
    kind: "empty",
    badgeLabel: "[NO PARSED CALLS]",
    defaultHeadline: "Zero executable trade signals recorded yet",
    defaultBody:
      "This channel archive is verified, and no actionable equity or F&O calls have been posted yet. Check a single forwarded tip or open a pre-seeded demo channel.",
    primaryActionLabel: "Check a Single Tip",
    ariaLive: "polite",
    tone: "neutral",
    reserveSkeletonSpace: false,
    minTapTargetPx: 48,
  },
  populated: {
    kind: "populated",
    badgeLabel: "[AUDITED]",
    defaultHeadline: "Audited paper-trade ledger ready",
    defaultBody:
      "All settled calls in the selected window are reconciled across Tipster Claimed, Realistic Follower, and Took Tip & Forgot execution rules.",
    primaryActionLabel: null,
    ariaLive: "off",
    tone: "verified",
    reserveSkeletonSpace: false,
    minTapTargetPx: 48,
  },
  stale_or_embargoed: {
    kind: "stale_or_embargoed",
    badgeLabel: "[15:45 IST EMBARGO]",
    defaultHeadline: "Open intraday strikes masked until 15:45 IST",
    defaultBody:
      "Active same-day option strikes, targets, stop-losses, and live LTP ticks remain redacted until 15:45 IST post-market close under SEBI research rules. Historical closed performance remains visible.",
    primaryActionLabel: "View Historical Closed Calls",
    ariaLive: "polite",
    tone: "embargo",
    reserveSkeletonSpace: false,
    minTapTargetPx: 48,
  },
  disputed_or_partial: {
    kind: "disputed_or_partial",
    badgeLabel: "[PARTIAL OR QUARANTINED]",
    defaultHeadline: "Partial text coverage or quarantined edits detected",
    defaultBody:
      "This view includes elevated unparsed image or voice posts, stream gap boundaries, noforwards text masking, or non-destructive parse dispute annotations.",
    primaryActionLabel: "Inspect Forensic Telemetry",
    ariaLive: "polite",
    tone: "warning",
    reserveSkeletonSpace: false,
    minTapTargetPx: 48,
  },
  error: {
    kind: "error",
    badgeLabel: "[ACTION REQUIRED]",
    defaultHeadline: "Unable to complete audit request",
    defaultBody:
      "The audit service encountered a network timeout, schema validation mismatch, or Telegram rate-limit cooldown. Retry the request to reload verified state.",
    primaryActionLabel: "Retry Request",
    ariaLive: "assertive",
    tone: "critical",
    reserveSkeletonSpace: false,
    minTapTargetPx: 48,
  },
} as const satisfies Record<UiStateKind, UiStateDescriptor>;

export type UiScreenState<TPayload> =
  | { readonly kind: "loading" }
  | { readonly kind: "empty"; readonly message?: string }
  | { readonly kind: "populated"; readonly data: TPayload }
  | {
      readonly kind: "stale_or_embargoed";
      readonly embargoLiftsAtIst: string;
      readonly data: TPayload | null;
    }
  | {
      readonly kind: "disputed_or_partial";
      readonly reasons: readonly string[];
      readonly data: TPayload;
    }
  | {
      readonly kind: "error";
      readonly errorCode: string;
      readonly message: string;
      readonly retryAfterSec?: number;
    };

export function assertNeverUiState(state: never): never {
  throw new Error(`Unhandled UI state variant: ${JSON.stringify(state)}`);
}

export const DESIGN_TOKENS = {
  colors: {
    bgCanvas: "#F8FAFC",
    bgSurface: "#FFFFFF",
    bgSubtle: "#F1F5F9",
    borderHairline: "#CBD5E1",
    inkPrimary: "#0F172A",
    inkSecondary: "#334155",
    inkMuted: "#475569",
    lineClaimed: "#64748B",
    lineRealisticPos: "#0F766E",
    lineRealisticNeg: "#B45309",
    lineForgot: "#B91C1C",
    focusRing: "#1D4ED8",
  },
  threeLineStyles: {
    claimed: {
      stroke: "#64748B",
      strokeWidth: 2,
      strokeDasharray: "6,4",
      markerShape: "hollow-circle",
      label: "Line 1: Tipster Claimed (t+0s)",
    },
    realisticPos: {
      stroke: "#0F766E",
      strokeWidth: 2.5,
      strokeDasharray: "none",
      markerShape: "filled-diamond",
      label: "Line 2: Realistic Follower",
    },
    realisticNeg: {
      stroke: "#B45309",
      strokeWidth: 2.5,
      strokeDasharray: "none",
      markerShape: "filled-diamond",
      label: "Line 2: Realistic Follower",
    },
    forgot1515: {
      stroke: "#B91C1C",
      strokeWidth: 2,
      strokeDasharray: "none",
      markerShape: "filled-square",
      fillArea: "rgba(185, 28, 28, 0.10)",
      label: 'Line 3: "Took Tip & Forgot" (15:15 IST / Expiry)',
    },
  },
  ergonomics: {
    minTapTargetPx: 48,
    minContrastRatioBody: 4.5,
    mobileMinViewportPx: 360,
  },
} as const;
