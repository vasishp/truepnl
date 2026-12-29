import {
  BNS356_FORBIDDEN_PATTERNS,
  STATUTORY_DISCLAIMER_TEXT,
  assertBns356Compliant,
  findBns356Violations,
  type DangerBadgeCode,
  type ExecutionStatus,
  type SebiStatus,
} from "@truepnl/contracts";

export {
  BNS356_FORBIDDEN_PATTERNS,
  STATUTORY_DISCLAIMER_TEXT,
  assertBns356Compliant,
  findBns356Violations,
};

export interface DangerBadgeMeta {
  readonly code: DangerBadgeCode;
  readonly shortLabel: string;
  readonly severity: "critical" | "warning" | "neutral";
  readonly explanation: string;
}

export const DANGER_BADGE_META = {
  OTM_EXPIRY_WIPEOUT: {
    code: "OTM_EXPIRY_WIPEOUT",
    shortLabel: "Expired worthless",
    severity: "critical",
    explanation:
      "Out-of-the-money option fell to zero at afternoon expiry and lost full capital.",
  },
  STOCK_OPTION_PHYSICAL_DELIVERY_TRAP: {
    code: "STOCK_OPTION_PHYSICAL_DELIVERY_TRAP",
    shortLabel: "Expiry margin trap",
    severity: "critical",
    explanation:
      "Expiry-week physical delivery margin forced an early broker exit at 3:15 PM.",
  },
  BTST_GAP_THROUGH_SL: {
    code: "BTST_GAP_THROUGH_SL",
    shortLabel: "Overnight gap loss",
    severity: "critical",
    explanation:
      "Next morning market gap opened below the stop-loss and caused a bigger loss.",
  },
  AVERAGING_DOWN_NO_SL: {
    code: "AVERAGING_DOWN_NO_SL",
    shortLabel: "Averaged down, no SL",
    severity: "critical",
    explanation:
      "Channel added more lots to a losing trade without setting a stop-loss.",
  },
  HERO_ZERO_LOTTERY: {
    code: "HERO_ZERO_LOTTERY",
    shortLabel: "Hero-Zero bet",
    severity: "critical",
    explanation:
      "Same-day expiry option call had no stop-loss as afternoon time decay hit.",
  },
  MISSING_EXPIRY_DATE: {
    code: "MISSING_EXPIRY_DATE",
    shortLabel: "Missing expiry",
    severity: "warning",
    explanation:
      "Option tip left out the contract expiry date, so it was skipped.",
  },
  MISSING_STOP_LOSS: {
    code: "MISSING_STOP_LOSS",
    shortLabel: "No stop-loss",
    severity: "warning",
    explanation:
      "Tip gave no stop-loss price, leaving buyers exposed until 3:15 PM exit.",
  },
  STALE_OR_FAKE_EXPIRY_CLAIM: {
    code: "STALE_OR_FAKE_EXPIRY_CLAIM",
    shortLabel: "Invalid weekly contract",
    severity: "critical",
    explanation:
      "Quoted option expiry date did not exist on the exchange calendar that day.",
  },
  DISQUALIFIED_FORWARDED_CALL: {
    code: "DISQUALIFIED_FORWARDED_CALL",
    shortLabel: "Forwarded call",
    severity: "warning",
    explanation:
      "Message was forwarded after the price moved, so zero profit is counted.",
  },
  ILLIQUID_STRIKE_REJECTED: {
    code: "ILLIQUID_STRIKE_REJECTED",
    shortLabel: "Illiquid option",
    severity: "warning",
    explanation:
      "Trading volume was too thin for a regular buyer to fill cleanly.",
  },
  ILLIQUID_FRONT_RUN_RISK: {
    code: "ILLIQUID_FRONT_RUN_RISK",
    shortLabel: "Thin volume slippage",
    severity: "warning",
    explanation:
      "Low option volume caused a wide price spread when buying 60 seconds later.",
  },
  FAKE_RUNNING_PRICE: {
    code: "FAKE_RUNNING_PRICE",
    shortLabel: "Off-market entry",
    severity: "critical",
    explanation:
      "Claimed entry price was outside the real market price when posted.",
  },
  SAFE_RISKY_FORK_PENALTY: {
    code: "SAFE_RISKY_FORK_PENALTY",
    shortLabel: "Safe / Risky split",
    severity: "neutral",
    explanation:
      "Channel told safe traders to exit early while others held, audited 50/50.",
  },
} as const satisfies Readonly<Record<DangerBadgeCode, DangerBadgeMeta>>;

export const DANGER_BADGE_EXPLANATIONS: Readonly<Record<DangerBadgeCode, string>> = {
  OTM_EXPIRY_WIPEOUT: DANGER_BADGE_META.OTM_EXPIRY_WIPEOUT.explanation,
  STOCK_OPTION_PHYSICAL_DELIVERY_TRAP:
    DANGER_BADGE_META.STOCK_OPTION_PHYSICAL_DELIVERY_TRAP.explanation,
  BTST_GAP_THROUGH_SL: DANGER_BADGE_META.BTST_GAP_THROUGH_SL.explanation,
  AVERAGING_DOWN_NO_SL: DANGER_BADGE_META.AVERAGING_DOWN_NO_SL.explanation,
  HERO_ZERO_LOTTERY: DANGER_BADGE_META.HERO_ZERO_LOTTERY.explanation,
  MISSING_EXPIRY_DATE: DANGER_BADGE_META.MISSING_EXPIRY_DATE.explanation,
  MISSING_STOP_LOSS: DANGER_BADGE_META.MISSING_STOP_LOSS.explanation,
  STALE_OR_FAKE_EXPIRY_CLAIM: DANGER_BADGE_META.STALE_OR_FAKE_EXPIRY_CLAIM.explanation,
  DISQUALIFIED_FORWARDED_CALL: DANGER_BADGE_META.DISQUALIFIED_FORWARDED_CALL.explanation,
  ILLIQUID_STRIKE_REJECTED: DANGER_BADGE_META.ILLIQUID_STRIKE_REJECTED.explanation,
  ILLIQUID_FRONT_RUN_RISK: DANGER_BADGE_META.ILLIQUID_FRONT_RUN_RISK.explanation,
  FAKE_RUNNING_PRICE: DANGER_BADGE_META.FAKE_RUNNING_PRICE.explanation,
  SAFE_RISKY_FORK_PENALTY: DANGER_BADGE_META.SAFE_RISKY_FORK_PENALTY.explanation,
};

for (const meta of Object.values(DANGER_BADGE_META)) {
  assertBns356Compliant(meta.shortLabel);
  assertBns356Compliant(meta.explanation);
}

export function formatEditDeleteTelemetry(
  editedCount: number,
  deletedCount: number,
  totalSignals: number,
): string {
  return assertBns356Compliant(
    `${editedCount} edited posts and ${deletedCount} deleted calls across ${totalSignals} tracked signals.`,
  );
}

export function formatSebiStatusBadge(status: SebiStatus, claimedId?: string | null): {
  readonly label: string;
  readonly bracketTag: "";
  readonly tone: "verified" | "critical" | "warning";
} {
  switch (status) {
    case "REGISTRY_MATCH":
      return {
        label: claimedId ? `SEBI Verified (${claimedId})` : "SEBI Verified",
        bracketTag: "",
        tone: "verified",
      };
    case "SEBI_IMPERSONATION_MISMATCH":
      return {
        label: claimedId ? `Unverified SEBI ID (${claimedId})` : "Unverified SEBI ID",
        bracketTag: "",
        tone: "critical",
      };
    case "UNREGISTERED":
      return {
        label: "Unregistered",
        bracketTag: "",
        tone: "warning",
      };
    default: {
      const _exhaustive: never = status;
      return _exhaustive;
    }
  }
}

export function formatExecutionStatusLabel(status: ExecutionStatus): string {
  switch (status) {
    case "CLOSED":
      return "Traded";
    case "OPEN_MTM":
      return "Live intraday";
    case "UNTRIGGERED_EXPIRED":
      return "Not triggered";
    case "UNEXECUTABLE_CHASING":
      return "Price ran away";
    case "UNEXECUTABLE_MISSING_EXPIRY":
      return "Skipped: No expiry";
    case "UNEXECUTABLE_OFF_MARKET":
      return "Skipped: Off-market";
    case "UNEXECUTABLE_AMBIGUOUS":
      return "Skipped: Unclear";
    case "STALE_OR_FAKE_EXPIRY_CLAIM":
      return "Invalid contract";
    case "DISQUALIFIED_FORWARDED_CALL":
      return "Forwarded · Skipped";
    case "ILLIQUID_STRIKE_REJECTED":
      return "Skipped: Illiquid";
    case "CANCELLED_BEFORE_FILL":
      return "Cancelled";
    case "QUARANTINED_BACKFILL_EDIT":
      return "Edited history · Skipped";
    default: {
      const _exhaustive: never = status;
      return _exhaustive;
    }
  }
}
