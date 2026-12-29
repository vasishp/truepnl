import fs from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";
import { STATUTORY_DISCLAIMER_TEXT } from "@truepnl/contracts";
import {
  E2E_ARTIFACTS_DIR,
  assertZeroBns356ViolationsInDom,
  auditMobileViewportAndTapTargets,
  collectCwvSnapshot,
  ensureArtifactsDir,
  installCwvObservers,
  readHeroCardBalanceInr,
  saveArtifactScreenshot,
} from "./helpers";

test.describe("TrueP&L End-to-End Forensic Verification Suite", () => {
  test("Flow 1 (/): 4 seeded channel cards, neutral ordering, SEBI filters, methodology, BNS 356", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");

    await expect(page.getByTestId("home-hero-section")).toBeVisible();
    await expect(page.getByTestId("channel-card-tg_1987654321")).toBeVisible();
    await expect(page.getByTestId("channel-card-tg_1845120987")).toBeVisible();
    await expect(page.getByTestId("channel-card-tg_1770043210")).toBeVisible();
    await expect(page.getByTestId("channel-card-tg_1600000001")).toBeVisible();

    const cardIds = await page
      .locator('article[data-testid^="channel-card-"]')
      .evaluateAll((els) => els.map((el) => el.getAttribute("data-testid") ?? ""));
    expect(cardIds).toEqual([
      "channel-card-tg_1600000001",
      "channel-card-tg_1770043210",
      "channel-card-tg_1845120987",
      "channel-card-tg_1987654321",
    ]);

    const fullText = await page.locator("body").innerText();
    expect(fullText).toContain("Never ranked by return.");
    expect(fullText.toLowerCase()).not.toContain("top tipsters");
    expect(fullText).toContain(STATUTORY_DISCLAIMER_TEXT);
    await assertZeroBns356ViolationsInDom(page);

    // SEBI filter pills
    await page.getByTestId("sebi-filter-SEBI_REGISTERED_RA").click();
    await expect(page.getByTestId("channel-card-tg_1845120987")).toBeVisible();
    await expect(page.getByTestId("channel-card-tg_1987654321")).toHaveCount(0);

    await page.getByTestId("sebi-filter-UNREGISTERED_OR_ALERT").click();
    await expect(page.getByTestId("channel-card-tg_1987654321")).toBeVisible();
    await expect(page.getByTestId("channel-card-tg_1770043210")).toBeVisible();
    await expect(page.getByTestId("channel-card-tg_1600000001")).toBeVisible();
    await expect(page.getByTestId("channel-card-tg_1845120987")).toHaveCount(0);

    await page.getByTestId("sebi-filter-ALL").click();
    await expect(page.locator('article[data-testid^="channel-card-"]')).toHaveCount(4);

    // Methodology accordion
    const accordionBtn = page.getByTestId("methodology-accordion-toggle");
    await expect(accordionBtn).toHaveAttribute("aria-expanded", "false");
    await accordionBtn.click();
    await expect(accordionBtn).toHaveAttribute("aria-expanded", "true");
    await expect(page.getByText("Line 2 (Realistic Follower t+60s):")).toBeVisible();

    await saveArtifactScreenshot(page, "01_landing_channels.png", { fullPage: true });
  });

  test("Flow 2 (/channels/*): relational invariants, lag/window/SL toggles, Empty & 15:45 IST Embargo unlock", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });

    // 2a. tg_1987654321 ("Nifty Jackpot King VIP"): claimed > 120k > 100k > realistic > forgot
    await page.goto("/channels/tg_1987654321");
    await expect(page.getByTestId("rupee-simulator-hero")).toBeVisible();

    const jClaimed = await readHeroCardBalanceInr(page, "hero-card-claimed");
    const jRealistic = await readHeroCardBalanceInr(page, "hero-card-realistic");
    const jForgot = await readHeroCardBalanceInr(page, "hero-card-forgot");
    expect(jClaimed).toBeGreaterThan(120_000);
    expect(100_000).toBeGreaterThan(jRealistic);
    expect(jRealistic).toBeGreaterThan(jForgot);
    await expect(page.getByTestId("reconciliation-proof-badge")).toContainText(
      "Reconciled to ₹0.00 residual",
    );
    await assertZeroBns356ViolationsInDom(page);

    await saveArtifactScreenshot(page, "02_jackpot_audit_3line.png", { fullPage: true });

    // Lag switching: 60s -> 30s -> 3m
    await page.getByTestId("lag-pill-30").click();
    await expect(page.getByTestId("hero-card-realistic")).toContainText("[t+30s]");
    await page.getByTestId("lag-pill-180").click();
    await expect(page.getByTestId("hero-card-realistic")).toContainText("[t+3m]");
    await page.getByTestId("lag-pill-60").click();
    await expect(page.getByTestId("hero-card-realistic")).toContainText("[t+60s]");

    // Window switching: 90d -> Since You Joined + preset controls
    await page.getByTestId("window-tab-since_joined").click();
    await expect(page.getByTestId("since-joined-controls")).toBeVisible();
    await expect(page.getByTestId("since-joined-controls")).toContainText("15 Mar 2026");
    await page.getByRole("button", { name: "02 Mar 2026 (Month Start)" }).click();
    await expect(page.getByTestId("since-joined-controls")).toContainText("02 Mar 2026");
    await Promise.all([
      page.waitForResponse(
        (res) => res.url().includes("/audit") && res.url().includes("window=90d") && res.ok(),
      ),
      page.getByTestId("window-tab-90d").click(),
    ]);
    await expect(page.getByTestId("since-joined-controls")).toHaveCount(0);
    await expect(page.getByTestId("forensic-scorecard-grid")).toContainText("53.9%");

    // Exclude No-SL switch leaves ForensicScorecardGrid visible & unfiltered
    const scorecardBefore = await page.getByTestId("forensic-scorecard-grid").innerText();
    const noSlSwitch = page.getByTestId("exclude-no-sl-switch");
    await expect(noSlSwitch).toHaveAttribute("aria-checked", "false");
    await Promise.all([
      page.waitForResponse(
        (res) =>
          res.url().includes("/audit") && res.url().includes("exclude_no_sl=true") && res.ok(),
      ),
      noSlSwitch.click(),
    ]);
    await expect(noSlSwitch).toHaveAttribute("aria-checked", "true");
    await expect(noSlSwitch).toContainText("Strict SL-Defined Only");
    await expect(page.getByTestId("forensic-scorecard-grid")).toBeVisible();
    const scorecardAfter = await page.getByTestId("forensic-scorecard-grid").innerText();
    expect(scorecardAfter).toBe(scorecardBefore);
    await Promise.all([
      page.waitForResponse(
        (res) =>
          res.url().includes("/audit") && res.url().includes("exclude_no_sl=false") && res.ok(),
      ),
      noSlSwitch.click(),
    ]);
    await expect(noSlSwitch).toHaveAttribute("aria-checked", "false");

    // 2b. tg_1845120987 ("Alpha Quant Index Desk"): claimed > realistic > forgot > 100k
    await page.goto("/channels/tg_1845120987");
    await expect(page.getByTestId("rupee-simulator-hero")).toBeVisible();
    await expect(page.getByTestId("header-sebi-badge")).toContainText("INH000008421");

    const aClaimed = await readHeroCardBalanceInr(page, "hero-card-claimed");
    const aRealistic = await readHeroCardBalanceInr(page, "hero-card-realistic");
    const aForgot = await readHeroCardBalanceInr(page, "hero-card-forgot");
    expect(aClaimed).toBeGreaterThan(aRealistic);
    expect(aRealistic).toBeGreaterThan(aForgot);
    expect(aForgot).toBeGreaterThan(100_000);
    await assertZeroBns356ViolationsInDom(page);

    await saveArtifactScreenshot(page, "03_alpha_ra_benchmark.png", { fullPage: true });

    // 2c. tg_1600000001 ("Newly Linked VIP Room"): Empty state
    await page.goto("/channels/tg_1600000001");
    await expect(page.getByTestId("audit-state-empty")).toBeVisible();
    await expect(page.getByTestId("empty-cta-bot-check")).toBeVisible();
    await expect(page.getByTestId("empty-demo-link-tg_1987654321")).toBeVisible();

    // 2d. tg_1770043210 ("Institutional QIB Block Pool"): Embargoed at 11:30 IST -> Unlocks at 16:00 IST in 1 click
    await page.goto("/channels/tg_1770043210");
    await expect(page.getByTestId("audit-state-stale_or_embargoed")).toBeVisible();
    const embargoRow = page.getByTestId("ledger-row-trd_tg_1770043210_3005_v1");
    await expect(embargoRow).toContainText("[REDACTED STRIKE]");
    expect(await page.locator("body").innerText()).not.toContain("24600");

    await saveArtifactScreenshot(page, "05a_qib_embargo_1130.png", { fullPage: true });

    await page.getByTestId("clock-btn-1600-postmarket").click();
    await expect(
      page.getByTestId("inspect-proof-trd_tg_1770043210_3005_v1"),
    ).toBeVisible();
    await expect(embargoRow).not.toContainText("[REDACTED STRIKE]");
    await expect(embargoRow).toContainText("24600");
    await assertZeroBns356ViolationsInDom(page);

    await saveArtifactScreenshot(page, "05b_qib_unlocked_1600.png", { fullPage: true });
  });

  test("Flow 3 (TamperProofDrawer): side-by-side diff, SHA-256 + Merkle, statutory fees, dispute & Escape focus", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/channels/tg_1987654321");
    await expect(page.getByTestId("audited-trade-ledger")).toBeVisible();

    const inspectBtn = page.getByTestId("inspect-proof-trd_tg_1987654321_1007_v1");
    await inspectBtn.scrollIntoViewIfNeeded();
    await inspectBtn.click();

    const drawer = page.getByTestId("tamper-proof-drawer");
    await expect(drawer).toBeVisible();
    await expect(drawer.getByTestId("side-by-side-tamper-diff")).toContainText(
      "[v0 ORIGINAL]",
    );
    await expect(drawer.getByTestId("side-by-side-tamper-diff")).toContainText("[MUTATED]");
    await expect(drawer).toContainText("RFC 6962 WORM Merkle Anchor");
    await expect(drawer).toContainText("Root:");
    await expect(drawer).toContainText("Statutory Transaction Cost Breakdown");
    await expect(drawer).toContainText("Total Statutory & Slippage Drag");

    await drawer.getByTestId("side-by-side-tamper-diff").evaluate((el) => {
      el.scrollIntoView({ block: "start" });
    });
    await saveArtifactScreenshot(page, "04_tamper_proof_drawer.png", { fullPage: false });

    const disputeText =
      "Disputed parse verification: original post omitted explicit limit buffer.";
    await drawer.locator("#dispute-note-textarea").fill(disputeText);
    await drawer.getByTestId("submit-dispute-btn").click();
    await expect(drawer).toContainText(disputeText);

    await page.keyboard.press("Escape");
    await expect(drawer).toHaveCount(0);
    await expect(inspectBtn).toBeFocused();
  });

  test("Flow 4 (TelegramQrLinkModal): DPDP consent -> AWAITING_SCAN -> SCANNED_PICK_CHANNEL -> BOUND -> Unlink", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");

    await page.getByTestId("nav-open-qr-modal-btn").click();
    const modal = page.getByTestId("telegram-qr-link-modal");
    await expect(modal).toBeVisible();
    await expect(modal.getByTestId("generate-qr-token-btn")).toBeDisabled();

    await modal.getByTestId("dpdp-consent-checkbox").check();
    await expect(modal.getByTestId("generate-qr-token-btn")).toBeEnabled();
    await modal.getByTestId("generate-qr-token-btn").click();

    await expect(modal.getByTestId("qr-state-awaiting-scan")).toBeVisible();
    await saveArtifactScreenshot(page, "06_qr_link_modal.png", { fullPage: false });

    await modal.getByTestId("sim-qr-scan-btn").click();
    await expect(modal.getByTestId("qr-state-pick-channel")).toBeVisible();

    await modal.getByTestId("bind-selected-channel-btn").click();
    await expect(modal.getByTestId("qr-state-bound")).toBeVisible();

    await modal.getByTestId("unlink-channel-btn").click();
    const unlinkCard = modal.getByTestId("unlink-confirmation-card");
    await expect(unlinkCard).toBeVisible();
    await expect(unlinkCard).toContainText("MTProto auth.logOut: true");
    await expect(unlinkCard).toContainText("AES-256-GCM DEK Destroyed: true");
    await expect(unlinkCard).toContainText("Public Audit Chain Preserved: true");

    await modal.getByTestId("close-qr-modal-btn").click();
    await expect(modal).toHaveCount(0);
  });

  test("Flow 5 (/bot-check): Core Blueprint presets, 11:30->16:00 embargo unlock, and Real Indian Corpus presets", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/bot-check");
    await expect(page.getByTestId("bot-quick-check-panel")).toBeVisible();

    // Core 1: Settled NIFTY fake-price scalp -> SETTLED_3LINE_VERDICT
    await page.getByTestId("preset-preset_settled_nifty_fake_scalp").click();
    await expect(page.getByTestId("bot-verdict-settled")).toBeVisible();
    await expect(page.getByTestId("bot-verdict-settled")).toContainText(
      "[FAKE_RUNNING_PRICE]",
    );
    await saveArtifactScreenshot(page, "07_bot_check_verdicts.png", { fullPage: true });

    // Core 2: Active 11:20 IST intraday call -> INTRADAY_EMBARGO_MASKED at 11:30 IST, SETTLED_3LINE_VERDICT at 16:00 IST
    await page.getByTestId("preset-preset_intraday_embargo_active").click();
    await expect(page.getByTestId("bot-verdict-embargo")).toBeVisible();
    expect(await page.getByTestId("bot-verdict-embargo").innerText()).not.toContain("24600");

    await page.getByTestId("clock-btn-1600-postmarket").click();
    await expect(page.getByTestId("bot-verdict-settled")).toBeVisible();
    await expect(page.getByTestId("bot-verdict-settled")).toContainText("24600");
    await page.getByTestId("clock-btn-1130-embargo").click();

    // Core 3: .apk scam bait -> NON_SIGNAL_SCAM_OR_NOISE
    await page.getByTestId("preset-preset_apk_upi_scam_bait").click();
    await expect(page.getByTestId("bot-verdict-non-signal")).toBeVisible();
    await expect(page.getByTestId("bot-verdict-non-signal")).toContainText(
      "[SCAM_BAIT_ALERT]",
    );
    await expect(page.getByTestId("bot-verdict-non-signal")).toContainText("MALICIOUS_APK");

    // Real Indian Corpus 1: SENSEX 'SL - PIAD' missing expiry
    await page.getByTestId("preset-preset_corpus_sensex_piad_sl").click();
    await expect(page.getByTestId("bot-verdict-settled")).toBeVisible();
    await expect(page.getByTestId("bot-verdict-settled")).toContainText(
      "[MISSING_EXPIRY_DATE]",
    );
    await expect(page.getByTestId("bot-verdict-settled")).toContainText(
      "VIP_PAYWALL_FUNNEL",
    );

    // Real Indian Corpus 2: WhatsApp account handling
    await page.getByTestId("preset-preset_corpus_whatsapp_account_handling").click();
    await expect(page.getByTestId("bot-verdict-non-signal")).toBeVisible();
    await expect(page.getByTestId("bot-verdict-non-signal")).toContainText(
      "ACCOUNT_HANDLING_PROFIT_SHARE",
    );

    // Real Indian Corpus 3: HEROMOTORS coordinated bulk pump
    await page.getByTestId("preset-preset_corpus_heromotors_bulk_pump").click();
    await expect(page.getByTestId("bot-verdict-non-signal")).toBeVisible();
    await expect(page.getByTestId("bot-verdict-non-signal")).toContainText(
      "COORDINATED_BULK_PUMP",
    );

    await assertZeroBns356ViolationsInDom(page);
  });

  test("Mobile Ergonomics (390x844) & Core Web Vitals (LCP < 2500ms, CLS < 0.10, INP < 200ms)", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await installCwvObservers(page);

    await page.goto("/channels/tg_1987654321");
    await expect(page.getByTestId("rupee-simulator-hero")).toBeVisible();

    await saveArtifactScreenshot(page, "08_mobile_390px_audit.png", { fullPage: true });

    const mobileAudit = await auditMobileViewportAndTapTargets(page);
    expect(mobileAudit.scrollWidth).toBeLessThanOrEqual(390);
    expect(
      mobileAudit.undersizedButtons,
      `Found buttons smaller than 48x48px: ${JSON.stringify(mobileAudit.undersizedButtons)}`,
    ).toEqual([]);
    expect(mobileAudit.checkedButtonsCount).toBeGreaterThanOrEqual(8);

    // Measure real lag-pill click INP
    await page.getByTestId("lag-pill-30").click();
    await expect(page.getByTestId("hero-card-realistic")).toContainText("[t+30s]");
    await page.getByTestId("lag-pill-60").click();
    await expect(page.getByTestId("hero-card-realistic")).toContainText("[t+60s]");
    await page.waitForTimeout(150);

    const cwv = await collectCwvSnapshot(page);
    expect(cwv.lcpMs).toBeLessThan(2500);
    expect(cwv.cls).toBeLessThan(0.1);
    expect(cwv.inpMs).toBeLessThan(200);

    ensureArtifactsDir();
    fs.writeFileSync(
      path.join(E2E_ARTIFACTS_DIR, "cwv_mobile_metrics.json"),
      JSON.stringify(
        {
          viewport: "390x844",
          scroll_width_px: mobileAudit.scrollWidth,
          checked_buttons_count: mobileAudit.checkedButtonsCount,
          undersized_buttons_count: mobileAudit.undersizedButtons.length,
          lcp_ms: Math.round(cwv.lcpMs * 100) / 100,
          cls: Math.round(cwv.cls * 10000) / 10000,
          inp_ms: Math.round(cwv.inpMs * 100) / 100,
        },
        null,
        2,
      ),
      "utf-8",
    );
  });
});
