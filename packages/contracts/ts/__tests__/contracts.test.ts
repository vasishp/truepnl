import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import {
  BOT_CHECK_PRESETS,
  BotCheckPresetSchema,
  BotForwardCheckRequestSchema,
  BotQuickCheckResponseSchema,
  ChannelAuditApiResponseSchema,
  ChannelIdSchema,
  ChannelSummaryCardSchema,
  EventIdSchema,
  QrSessionStatusResponseSchema,
  STATUTORY_DISCLAIMER_TEXT,
  SignalIdSchema,
  TradeIdSchema,
  TradeTamperAndCostProofSchema,
  compute_six_hour_slot,
  findBns356Violations,
} from "../index";
import { UI_STATE_DESCRIPTORS, UI_STATE_KINDS } from "../../../../apps/web/tokens/ui-states";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const PARITY_SAMPLES_PATH = path.resolve(__dirname, "../../schemas/parity_samples.json");

describe("@truepnl/contracts TypeScript & Python Pydantic parity", () => {
  it("brands valid identifiers and rejects malformed identifiers", () => {
    expect(ChannelIdSchema.safeParse("tg_1987654321").success).toBe(true);
    expect(ChannelIdSchema.safeParse("tg_123").success).toBe(false);
    expect(ChannelIdSchema.safeParse("-1001987654321").success).toBe(false);

    expect(EventIdSchema.safeParse("1001_MESSAGE_CREATED_0").success).toBe(true);
    expect(EventIdSchema.safeParse("1002_MESSAGE_EDITED_1743500100").success).toBe(true);
    expect(EventIdSchema.safeParse("1002_MESSAGE_DELETED_0").success).toBe(true);
    expect(EventIdSchema.safeParse("0_AUDIT_GAP_DETECTED_1085").success).toBe(true);
    expect(EventIdSchema.safeParse("0_CHANNEL_BIO_UPDATED_80716_a1b2c3d4e5f6").success).toBe(true);
    expect(EventIdSchema.safeParse("1002_MESSAGE_EDITED_0").success).toBe(false);

    expect(SignalIdSchema.safeParse("1001_v1").success).toBe(true);
    expect(SignalIdSchema.safeParse("0_v1").success).toBe(false);

    expect(TradeIdSchema.safeParse("trd_tg_1987654321_1001_v1").success).toBe(true);
    expect(TradeIdSchema.safeParse("trd_1987654321_1001_v1").success).toBe(false);
  });

  it("computes integer six_hour_slot identically to Python", () => {
    expect(compute_six_hour_slot(0)).toBe(0);
    expect(compute_six_hour_slot(21599)).toBe(0);
    expect(compute_six_hour_slot(21600)).toBe(1);
    expect(compute_six_hour_slot(1743919800)).toBe(Math.floor(1743919800 / 21600));
  });

  it("enforces BNS Section 356 forbidden patterns while permitting fraud-detection disclaimer", () => {
    expect(STATUTORY_DISCLAIMER_TEXT).toContain("fraud-detection");
    expect(findBns356Violations(STATUTORY_DISCLAIMER_TEXT)).toEqual([]);
    expect(findBns356Violations("Automated fraud-audit verification")).toEqual([]);

    expect(findBns356Violations("Exposed scammer group").length).toBeGreaterThan(0);
    expect(findBns356Violations("VIP fraudster alert").length).toBeGreaterThan(0);
    expect(findBns356Violations("Admin caught lying").length).toBeGreaterThan(0);
    expect(findBns356Violations("Report securities fraud").length).toBeGreaterThan(0);

    for (const preset of BOT_CHECK_PRESETS) {
      expect(BotCheckPresetSchema.safeParse(preset).success).toBe(true);
      expect(findBns356Violations(preset.label)).toEqual([]);
      expect(findBns356Violations(preset.description)).toEqual([]);
    }

    expect(UI_STATE_KINDS).toEqual([
      "loading",
      "empty",
      "populated",
      "stale_or_embargoed",
      "disputed_or_partial",
      "error",
    ]);
    for (const kind of UI_STATE_KINDS) {
      const desc = UI_STATE_DESCRIPTORS[kind];
      expect(findBns356Violations(desc.defaultHeadline)).toEqual([]);
      expect(findBns356Violations(desc.defaultBody)).toEqual([]);
      expect(desc.minTapTargetPx).toBe(48);
    }
  });

  it("validates Python Pydantic v2 JSON payloads cleanly through TypeScript Zod schemas", () => {
    const rawJson: unknown = JSON.parse(fs.readFileSync(PARITY_SAMPLES_PATH, "utf-8"));
    expect(typeof rawJson).toBe("object");
    expect(rawJson).not.toBeNull();
    if (typeof rawJson !== "object" || rawJson === null) {
      throw new Error("Invalid parity_samples.json");
    }
    const samples = rawJson;
    expect("channel_summary_card" in samples).toBe(true);

    if (
      "channel_summary_card" in samples &&
      "audit_populated" in samples &&
      "audit_empty" in samples &&
      "trade_proof" in samples &&
      "bot_request" in samples &&
      "bot_settled" in samples &&
      "bot_embargoed" in samples &&
      "bot_scam" in samples &&
      "qr_awaiting" in samples &&
      "qr_scanned" in samples &&
      "qr_bound" in samples &&
      "qr_expired" in samples &&
      "qr_flood" in samples &&
      "bot_presets" in samples
    ) {
      expect(ChannelSummaryCardSchema.parse(samples.channel_summary_card).channel_id).toBe(
        "tg_1987654321",
      );
      const pop = ChannelAuditApiResponseSchema.parse(samples.audit_populated);
      expect(pop.status).toBe("POPULATED_AUDIT");
      const empty = ChannelAuditApiResponseSchema.parse(samples.audit_empty);
      expect(empty.status).toBe("EMPTY_CHANNEL");
      expect(TradeTamperAndCostProofSchema.parse(samples.trade_proof).trade_id).toBe(
        "trd_tg_1987654321_1001_v1",
      );
      expect(BotForwardCheckRequestSchema.parse(samples.bot_request).raw_text.length).toBeGreaterThan(
        5,
      );
      expect(BotQuickCheckResponseSchema.parse(samples.bot_settled).verdict).toBe(
        "SETTLED_3LINE_VERDICT",
      );
      expect(BotQuickCheckResponseSchema.parse(samples.bot_embargoed).verdict).toBe(
        "INTRADAY_EMBARGO_MASKED",
      );
      expect(BotQuickCheckResponseSchema.parse(samples.bot_scam).verdict).toBe(
        "NON_SIGNAL_SCAM_OR_NOISE",
      );
      expect(QrSessionStatusResponseSchema.parse(samples.qr_awaiting).state).toBe("AWAITING_SCAN");
      expect(QrSessionStatusResponseSchema.parse(samples.qr_scanned).state).toBe(
        "SCANNED_PICK_CHANNEL",
      );
      expect(QrSessionStatusResponseSchema.parse(samples.qr_bound).state).toBe("BOUND");
      expect(QrSessionStatusResponseSchema.parse(samples.qr_expired).state).toBe("EXPIRED");
      expect(QrSessionStatusResponseSchema.parse(samples.qr_flood).state).toBe("FLOOD_WAIT_ERROR");

      const pyPresets = BotCheckPresetSchema.array().parse(samples.bot_presets);
      expect(pyPresets).toEqual(BOT_CHECK_PRESETS);
    } else {
      throw new Error("Missing keys in parity_samples.json");
    }
  });
});
