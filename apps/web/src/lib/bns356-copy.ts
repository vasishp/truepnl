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
    shortLabel: "OTM Expiry Wipeout",
    severity: "critical",
    explanation:
      "Out-of-the-money option premium decayed to zero at afternoon expiry settlement and wiped out 100% of deployed lot capital.",
  },
  STOCK_OPTION_PHYSICAL_DELIVERY_TRAP: {
    code: "STOCK_OPTION_PHYSICAL_DELIVERY_TRAP",
    shortLabel: "Physical Delivery Margin Trap",
    severity: "critical",
    explanation:
      "In-the-money stock options hit NCL physical delivery margin escalation during expiry week and forced broker RMS square-off at 15:15 IST.",
  },
  BTST_GAP_THROUGH_SL: {
    code: "BTST_GAP_THROUGH_SL",
    shortLabel: "Overnight Gap Past SL",
    severity: "critical",
    explanation:
      "Overnight index or stock gap opened far below the stated stop-loss at 09:15 IST and produced a larger realized loss than the quoted stop level.",
  },
  AVERAGING_DOWN_NO_SL: {
    code: "AVERAGING_DOWN_NO_SL",
    shortLabel: "Averaging Down Without SL",
    severity: "critical",
    explanation:
      "Channel added extra lots to a losing option position without a defined stop-loss and multiplied downside exposure as premium fell.",
  },
  HERO_ZERO_LOTTERY: {
    code: "HERO_ZERO_LOTTERY",
    shortLabel: "Hero-Zero Expiry Bet",
    severity: "critical",
    explanation:
      "Same-day expiry call was pitched without downside protection while rapid theta decay eroded option value within minutes.",
  },
  MISSING_EXPIRY_DATE: {
    code: "MISSING_EXPIRY_DATE",
    shortLabel: "Missing Contract Expiry",
    severity: "warning",
    explanation:
      "Option call omitted both a calendar expiry date and a weekly or monthly cycle, so the ambiguous contract was quarantined from fills.",
  },
  MISSING_STOP_LOSS: {
    code: "MISSING_STOP_LOSS",
    shortLabel: "No Stop-Loss Defined",
    severity: "warning",
    explanation:
      "Signal omitted any protective stop-loss price and left retail followers exposed until 15:15 IST square-off or contract expiry.",
  },
  STALE_OR_FAKE_EXPIRY_CLAIM: {
    code: "STALE_OR_FAKE_EXPIRY_CLAIM",
    shortLabel: "Invalid or Expired Contract",
    severity: "critical",
    explanation:
      "Quoted option expiry date did not match an active NSE or BSE contract calendar on the date the message was posted.",
  },
  DISQUALIFIED_FORWARDED_CALL: {
    code: "DISQUALIFIED_FORWARDED_CALL",
    shortLabel: "Disqualified External Forward",
    severity: "warning",
    explanation:
      "Message was forwarded after the move from an external chat rather than posted live on this channel, so zero profit is credited.",
  },
  ILLIQUID_STRIKE_REJECTED: {
    code: "ILLIQUID_STRIKE_REJECTED",
    shortLabel: "Illiquid Strike Rejected",
    severity: "warning",
    explanation:
      "Contract candle volume or open interest fell below minimum liquidity thresholds and prevented realistic retail order execution.",
  },
  ILLIQUID_FRONT_RUN_RISK: {
    code: "ILLIQUID_FRONT_RUN_RISK",
    shortLabel: "Thin Book Slippage Risk",
    severity: "warning",
    explanation:
      "Thin order-book depth caused wide bid-ask spreads and severe entry slippage when followers placed market orders 60 seconds later.",
  },
  FAKE_RUNNING_PRICE: {
    code: "FAKE_RUNNING_PRICE",
    shortLabel: "Entry Below Market Range",
    severity: "critical",
    explanation:
      "Claimed entry price sat outside the actual NSE or BSE candle range at post timestamp and inflated headline profit vs fillable market prices.",
  },
  SAFE_RISKY_FORK_PENALTY: {
    code: "SAFE_RISKY_FORK_PENALTY",
    shortLabel: "Safe vs Risky Split Exit",
    severity: "neutral",
    explanation:
      "Channel issued split instructions for safe traders to book small gains while others held remaining lots, so the engine audited a 50/50 lot split.",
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
    `${editedCount} retroactive edits and ${deletedCount} deleted signals recorded across ${totalSignals} audited calls.`,
  );
}

export function formatSebiStatusBadge(status: SebiStatus, claimedId?: string | null): {
  readonly label: string;
  readonly bracketTag: "[VERIFIED]" | "[CRITICAL]" | "[WARNING]";
  readonly tone: "verified" | "critical" | "warning";
} {
  switch (status) {
    case "REGISTRY_MATCH":
      return {
        label: claimedId ? `SEBI Registered RA (${claimedId})` : "SEBI Registered RA",
        bracketTag: "[VERIFIED]",
        tone: "verified",
      };
    case "SEBI_IMPERSONATION_MISMATCH":
      return {
        label: claimedId
          ? `Unverified INH Claim Mismatch (${claimedId})`
          : "SEBI Registration Mismatch Alert",
        bracketTag: "[CRITICAL]",
        tone: "critical",
      };
    case "UNREGISTERED":
      return {
        label: "Unregistered Telegram Channel",
        bracketTag: "[WARNING]",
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
      return "Settled Fill";
    case "OPEN_MTM":
      return "Open Intraday";
    case "UNTRIGGERED_EXPIRED":
      return "Untriggered Expired";
    case "UNEXECUTABLE_CHASING":
      return "Unfillable Price Chase";
    case "UNEXECUTABLE_MISSING_EXPIRY":
      return "Quarantined: No Expiry";
    case "UNEXECUTABLE_OFF_MARKET":
      return "Off-Market Timestamp";
    case "UNEXECUTABLE_AMBIGUOUS":
      return "Ambiguous Contract";
    case "STALE_OR_FAKE_EXPIRY_CLAIM":
      return "Invalid Contract Date";
    case "DISQUALIFIED_FORWARDED_CALL":
      return "Disqualified Forward";
    case "ILLIQUID_STRIKE_REJECTED":
      return "Rejected: Illiquid";
    case "CANCELLED_BEFORE_FILL":
      return "Cancelled Pre-Fill";
    case "QUARANTINED_BACKFILL_EDIT":
      return "Quarantined Pre-Link Edit";
    default: {
      const _exhaustive: never = status;
      return _exhaustive;
    }
  }
}
