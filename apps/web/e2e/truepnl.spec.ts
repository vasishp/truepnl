import fs from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";
import { STATUTORY_DISCLAIMER_TEXT } from "@truepnl/contracts";
import {
  E2E_ARTIFACTS_DIR,
  assertZeroBns356ViolationsInDom,
  assertZeroRawBracketPrefixesInDom,
  auditMobileViewportAndTapTargets,
  collectCwvSnapshot,
  ensureArtifactsDir,
  installCwvObservers,
  parseInrTextValue,
  readHeroCardBalanceInr,
  saveArtifactScreenshot,
} from "./helpers";

test.describe("TrueP&L End-to-End Forensic Verification Suite", () => {
  test("Flow 1 (/): two-column hero, populated-first ordering, collapsible footer, zero bracket prefixes & BNS 356", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");

    const heroSection = page.getByTestId("home-hero-section");
    await expect(heroSection).toBeVisible();
    await expect(heroSection.locator("h1")).toHaveText(
      "See if Telegram tips actually make money.",
    );
    const chatVsRealityCard = page.getByTestId("hero-chat-vs-reality-card");
    await expect(chatVsRealityCard).toBeVisible();
    await expect(chatVsRealityCard).toContainText("Telegram VIP Chat");
    await expect(chatVsRealityCard).toContainText("Real ₹1,00,000 Paper Record");

    await expect(page.getByTestId("channel-card-tg_1987654321")).toBeVisible();
    await expect(page.getByTestId("channel-card-tg_1845120987")).toBeVisible();
    await expect(page.getByTestId("channel-card-tg_1770043210")).toBeVisible();
    await expect(page.getByTestId("channel-card-tg_1600000001")).toBeVisible();

    const cardIds = await page
      .locator('article[data-testid^="channel-card-"]')
      .evaluateAll((els) => els.map((el) => el.getAttribute("data-testid") ?? ""));
    expect(cardIds).toEqual([
      "channel-card-tg_1987654321",
      "channel-card-tg_1845120987",
      "channel-card-tg_1770043210",
      "channel-card-tg_1600000001",
    ]);

    const visibleBodyText = await page.locator("body").innerText();
    expect(visibleBodyText).toContain(
      "Sorted by connection status, never ranked by return.",
    );
    expect(visibleBodyText.toLowerCase()).not.toContain("top tipsters");

    const footerDetails = page.getByTestId("footer-disclaimer-details");
    await expect(footerDetails).toBeVisible();
    const footerDomText = await footerDetails.textContent();
    expect(footerDomText ?? "").toContain(STATUTORY_DISCLAIMER_TEXT);

    await assertZeroRawBracketPrefixesInDom(page);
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
    await expect(page.getByText("Actual (60s):")).toBeVisible();

    await saveArtifactScreenshot(page, "01_landing_channels.png", { fullPage: true });
  });

  test("Flow 2 (/channels/*): lag monotonicity, Alpha RA green benchmark & Max DD, Empty, and 15:45 IST Embargo", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });

    // 2a. tg_1987654321: claimed > 125000 > 100000 > realistic_60s > forgot_1515 + lag monotonicity
    await page.goto("/channels/tg_1987654321");
    await expect(page.getByTestId("rupee-simulator-hero")).toBeVisible();

    const jClaimed = await readHeroCardBalanceInr(page, "hero-card-claimed");
    const jRealistic60 = await readHeroCardBalanceInr(page, "hero-card-realistic");
    const jForgot = await readHeroCardBalanceInr(page, "hero-card-forgot");
    expect(jClaimed).toBeGreaterThan(125_000);
    expect(100_000).toBeGreaterThan(jRealistic60);
    expect(jRealistic60).toBeGreaterThan(jForgot);
    await expect(page.getByTestId("reconciliation-proof-badge")).toContainText(
      "Exact match (₹0 gap)",
    );
    await assertZeroRawBracketPrefixesInDom(page);
    await assertZeroBns356ViolationsInDom(page);

    await saveArtifactScreenshot(page, "02_jackpot_audit_3line.png", { fullPage: true });

    // Strict lag monotonicity: lag-pill-30 (₹59,743) > lag-pill-60 (₹53,481) > lag-pill-180 (₹48,192)
    await Promise.all([
      page.waitForResponse(
        (res) => res.url().includes("/audit") && res.url().includes("lag_sec=30") && res.ok(),
      ),
      page.getByTestId("lag-pill-30").click(),
    ]);
    await expect(page.getByTestId("hero-card-realistic")).toContainText("30s delay");
    await expect(page.getByTestId("hero-card-realistic")).toContainText("₹59,743");
    const bal30 = await readHeroCardBalanceInr(page, "hero-card-realistic");

    await Promise.all([
      page.waitForResponse(
        (res) => res.url().includes("/audit") && res.url().includes("lag_sec=60") && res.ok(),
      ),
      page.getByTestId("lag-pill-60").click(),
    ]);
    await expect(page.getByTestId("hero-card-realistic")).toContainText("60s delay");
    await expect(page.getByTestId("hero-card-realistic")).toContainText("₹53,481");
    const bal60 = await readHeroCardBalanceInr(page, "hero-card-realistic");

    await Promise.all([
      page.waitForResponse(
        (res) => res.url().includes("/audit") && res.url().includes("lag_sec=180") && res.ok(),
      ),
      page.getByTestId("lag-pill-180").click(),
    ]);
    await expect(page.getByTestId("hero-card-realistic")).toContainText("3m delay");
    await expect(page.getByTestId("hero-card-realistic")).toContainText("₹48,192");
    const bal180 = await readHeroCardBalanceInr(page, "hero-card-realistic");

    expect(bal30).toBe(59_743);
    expect(bal60).toBe(53_481);
    expect(bal180).toBe(48_192);
    expect(bal30).toBeGreaterThan(bal60);
    expect(bal60).toBeGreaterThan(bal180);

    await Promise.all([
      page.waitForResponse(
        (res) => res.url().includes("/audit") && res.url().includes("lag_sec=60") && res.ok(),
      ),
      page.getByTestId("lag-pill-60").click(),
    ]);

    // Window switching: 90d -> Since Joined + preset controls
    await page.getByTestId("window-tab-since_joined").click();
    await expect(page.getByTestId("since-joined-controls")).toBeVisible();
    await expect(page.getByTestId("since-joined-controls")).toContainText("15 Mar 2026");
    await page.getByRole("button", { name: "02 Mar 2026" }).click();
    await expect(page.getByTestId("since-joined-controls")).toContainText("02 Mar 2026");
    await Promise.all([
      page.waitForResponse(
        (res) => res.url().includes("/audit") && res.url().includes("window=90d") && res.ok(),
      ),
      page.getByTestId("window-tab-90d").click(),
    ]);
    await expect(page.getByTestId("since-joined-controls")).toHaveCount(0);
    await expect(page.getByTestId("forensic-scorecard-grid")).toContainText("53.9%");
    await expect(page.getByTestId("forensic-scorecard-grid")).toContainText("46.1%");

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
    await expect(noSlSwitch).toContainText("With Stop-Loss Only");
    const scorecardAfter = await page.getByTestId("forensic-scorecard-grid").innerText();
    expect(scorecardAfter).toBe(scorecardBefore);
    await Promise.all([
      page.waitForResponse(
        (res) =>
          res.url().includes("/audit") && res.url().includes("exclude_no_sl=false") && res.ok(),
      ),
      noSlSwitch.click(),
    ]);

    // 2b. tg_1845120987: claimed > realistic_60s > forgot_1515 > 100k, Max DD -2.3%, varied underlyings, green forgot card
    await page.goto("/channels/tg_1845120987");
    await expect(page.getByTestId("rupee-simulator-hero")).toBeVisible();
    await expect(page.getByTestId("header-sebi-badge")).toContainText("INH000008421");

    const aClaimed = await readHeroCardBalanceInr(page, "hero-card-claimed");
    const aRealistic = await readHeroCardBalanceInr(page, "hero-card-realistic");
    const aForgot = await readHeroCardBalanceInr(page, "hero-card-forgot");
    expect(aClaimed).toBeGreaterThan(aRealistic);
    expect(aRealistic).toBeGreaterThan(aForgot);
    expect(aForgot).toBeGreaterThan(100_000);
    expect(aForgot).toBe(106_346);

    await expect(page.getByTestId("hero-card-realistic")).toContainText("Max DD -2.3%");
    const forgotCard = page.getByTestId("hero-card-forgot");
    await expect(forgotCard).toContainText("₹1,06,346");
    await expect(forgotCard).toHaveClass(/border-severity-verified-border/);
    await expect(forgotCard).toHaveClass(/bg-severity-verified-bg/);
    await expect(forgotCard).not.toHaveClass(/critical/);
    await expect(forgotCard.locator("p.text-2xl")).toHaveClass(/text-severity-verified-ink/);

    const alphaLedgerText = await page.getByTestId("audited-trade-ledger").innerText();
    for (const sym of ["NIFTY", "SENSEX", "BANKNIFTY", "RELIANCE"]) {
      expect(alphaLedgerText).toContain(sym);
    }
    await assertZeroRawBracketPrefixesInDom(page);
    await assertZeroBns356ViolationsInDom(page);

    await saveArtifactScreenshot(page, "03_alpha_ra_benchmark.png", { fullPage: true });

    // 2c. tg_1600000001: Clean Empty state
    await page.goto("/channels/tg_1600000001");
    await expect(page.getByTestId("audit-state-empty")).toBeVisible();
    await expect(page.getByTestId("audit-state-empty")).toContainText(
      "No option or stock tips posted yet",
    );
    await expect(page.getByTestId("empty-cta-bot-check")).toBeVisible();
    await expect(page.getByTestId("empty-demo-link-tg_1987654321")).toBeVisible();
    await assertZeroRawBracketPrefixesInDom(page);

    // 2d. tg_1770043210: Live · 11:30 AM hides strike -> Closed · 4:00 PM unlocks NIFTY 2026-04-07 24600 CE
    await page.goto("/channels/tg_1770043210");
    await expect(page.getByTestId("clock-btn-1130-embargo")).toContainText("Live · 11:30 AM");
    await expect(page.getByTestId("clock-btn-1130-embargo")).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByTestId("audit-state-stale_or_embargoed")).toBeVisible();
    const embargoRow = page.getByTestId("ledger-row-trd_tg_1770043210_3005_v1");
    await expect(embargoRow).toContainText("Live option call · Hidden till 3:45 PM");
    expect(await page.locator("body").innerText()).not.toContain("24600");

    await saveArtifactScreenshot(page, "05a_qib_embargo_1130.png", { fullPage: true });

    await expect(page.getByTestId("clock-btn-1600-postmarket")).toContainText("Closed · 4:00 PM");
    await page.getByTestId("clock-btn-1600-postmarket").click();
    await expect(
      page.getByTestId("inspect-proof-trd_tg_1770043210_3005_v1"),
    ).toBeVisible();
    await expect(embargoRow).not.toContainText("Hidden till 3:45 PM");
    await expect(embargoRow).toContainText("NIFTY 2026-04-07 24600 CE");
    await assertZeroRawBracketPrefixesInDom(page);
    await assertZeroBns356ViolationsInDom(page);

    await saveArtifactScreenshot(page, "05b_qib_unlocked_1600.png", { fullPage: true });
  });

  test("Flow 3 (TamperProofDrawer): clean receipt, mutation timeline, fee drag sum, crypto hashes, dispute & Escape focus", async ({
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
    await expect(drawer).toContainText("Trade Receipt & Message Proof");
    await expect(drawer.getByTestId("side-by-side-tamper-diff")).toContainText(
      "Before & After Post Change",
    );
    await expect(drawer.getByTestId("side-by-side-tamper-diff")).toContainText(
      "Original post",
    );
    await expect(drawer.getByTestId("side-by-side-tamper-diff")).toContainText(
      "Deleted by admin",
    );
    await expect(drawer).toContainText("Message History");

    // Verify Brokerage & Statutory Taxes + Entry & Exit Spread Slippage = Total Execution & Tax Drag
    const readFeeRowInr = async (label: string): Promise<number> => {
      const cellText = await drawer
        .locator("tr", { hasText: label })
        .locator("td")
        .nth(1)
        .innerText();
      return parseInrTextValue(cellText, label);
    };
    const brokerageAndTaxesInr = await readFeeRowInr("Brokerage & Statutory Taxes");
    const spreadSlippageInr = await readFeeRowInr("Entry & Exit Spread Slippage");
    const totalDragInr = await readFeeRowInr("Total Execution & Tax Drag");
    expect(brokerageAndTaxesInr).toBeGreaterThan(0);
    expect(spreadSlippageInr).toBeGreaterThan(0);
    expect(Math.round((brokerageAndTaxesInr + spreadSlippageInr) * 100) / 100).toBe(
      totalDragInr,
    );

    // Expand <details data-testid="crypto-hashes-details"> to inspect SHA-256 & Merkle hashes
    const cryptoDetails = drawer.getByTestId("crypto-hashes-details");
    await cryptoDetails.locator("summary").click();
    await expect(cryptoDetails).toHaveAttribute("open", "");
    await expect(cryptoDetails).toContainText("Merkle Root:");
    await expect(cryptoDetails).toContainText("sha256");

    // Keep clean receipt, before/after mutation diff, and fee breakdown framed clearly
    await drawer.locator("div.overflow-y-auto").evaluate((el) => {
      el.scrollTop = 0;
    });
    await saveArtifactScreenshot(page, "04_tamper_proof_drawer.png", { fullPage: false });
    await assertZeroRawBracketPrefixesInDom(page);
    await assertZeroBns356ViolationsInDom(page);

    const disputeText =
      "Disputed parse verification: original post omitted explicit limit buffer.";
    await drawer.locator("#dispute-note-textarea").fill(disputeText);
    await drawer.getByTestId("submit-dispute-btn").click();
    await expect(drawer).toContainText(disputeText);

    await page.keyboard.press("Escape");
    await expect(drawer).toHaveCount(0);
    await expect(inspectBtn).toBeFocused();
  });

  test("Flow 4 (TelegramQrLinkModal): Connect Telegram -> consent -> scan -> bind -> 1-click disconnect", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");

    await page.getByTestId("nav-open-qr-modal-btn").click();
    const modal = page.getByTestId("telegram-qr-link-modal");
    await expect(modal).toBeVisible();
    await expect(modal).toContainText("Connect a Telegram Channel");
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
    await expect(modal.getByTestId("qr-state-bound")).toContainText("Channel Connected");

    await modal.getByTestId("unlink-channel-btn").click();
    const unlinkCard = modal.getByTestId("unlink-confirmation-card");
    await expect(unlinkCard).toBeVisible();
    await expect(unlinkCard).toContainText("Channel Disconnected");
    await expect(unlinkCard).toContainText("Logged out of Telegram device");
    await expect(unlinkCard).toContainText("Session encryption key deleted");
    await expect(unlinkCard).toContainText("Channel link removed");
    await expect(unlinkCard).toContainText("Public trade history kept");
    const unlinkText = await unlinkCard.innerText();
    expect(unlinkText).not.toContain(": true");
    expect(unlinkText).not.toContain(": false");
    expect(await unlinkCard.locator("li svg").count()).toBe(4);
    await assertZeroRawBracketPrefixesInDom(page);

    await modal.getByTestId("close-qr-modal-btn").click();
    await expect(modal).toHaveCount(0);
  });

  test("Flow 5 (/tip-check + /bot-check redirect): Core + Real Indian Corpus presets & 11:30 AM -> 4:00 PM toggle", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/bot-check");
    await expect(page).toHaveURL(/\/tip-check(?:\?|$)/);
    await expect(page.getByTestId("tip-check-route-header")).toContainText(
      "Check Any Telegram Tip in 5 Seconds",
    );
    await expect(page.getByTestId("bot-quick-check-panel")).toBeVisible();

    // Core 1: Settled NIFTY fake-price scalp -> SETTLED_3LINE_VERDICT
    await page.getByTestId("preset-preset_settled_nifty_fake_scalp").click();
    await expect(page.getByTestId("bot-verdict-settled")).toBeVisible();
    await expect(page.getByTestId("bot-verdict-settled")).toContainText(
      "Off-market entry:",
    );
    await saveArtifactScreenshot(page, "07_bot_check_verdicts.png", { fullPage: true });

    // Core 2: Active 11:20 AM intraday call -> hidden at 11:30 AM, unlocked at 4:00 PM
    await page.getByTestId("preset-preset_intraday_embargo_active").click();
    await expect(page.getByTestId("bot-verdict-embargo")).toBeVisible();
    await expect(page.getByTestId("bot-verdict-embargo")).toContainText(
      "Live call · Hidden till 3:45 PM",
    );
    expect(await page.getByTestId("bot-verdict-embargo").innerText()).not.toContain("24600");

    await page.getByTestId("clock-btn-1600-postmarket").click();
    await expect(page.getByTestId("bot-verdict-settled")).toBeVisible();
    await expect(page.getByTestId("bot-verdict-settled")).toContainText(
      "NIFTY 2026-04-07 24600 CE",
    );
    await page.getByTestId("clock-btn-1130-embargo").click();

    // Core 3: .apk scam bait -> NON_SIGNAL_SCAM_OR_NOISE
    await page.getByTestId("preset-preset_apk_upi_scam_bait").click();
    await expect(page.getByTestId("bot-verdict-non-signal")).toBeVisible();
    await expect(page.getByTestId("bot-verdict-non-signal")).toContainText(
      "High-Risk Scam or Payment Alert",
    );
    await expect(page.getByTestId("bot-verdict-non-signal")).toContainText("Malicious Apk");

    // Real Indian Corpus 1: SENSEX 'SL - PIAD' missing expiry + paid VIP funnel
    await page.getByTestId("preset-preset_corpus_sensex_piad_sl").click();
    await expect(page.getByTestId("bot-verdict-settled")).toBeVisible();
    await expect(page.getByTestId("bot-verdict-settled")).toContainText("Missing expiry:");
    await expect(page.getByTestId("bot-verdict-settled")).toContainText("Paid VIP funnel");

    // Real Indian Corpus 2: WhatsApp account handling
    await page.getByTestId("preset-preset_corpus_whatsapp_account_handling").click();
    await expect(page.getByTestId("bot-verdict-non-signal")).toBeVisible();
    await expect(page.getByTestId("bot-verdict-non-signal")).toContainText(
      "Account-handling pitch",
    );

    // Real Indian Corpus 3: HEROMOTORS coordinated bulk pump
    await page.getByTestId("preset-preset_corpus_heromotors_bulk_pump").click();
    await expect(page.getByTestId("bot-verdict-non-signal")).toBeVisible();
    await expect(page.getByTestId("bot-verdict-non-signal")).toContainText(
      "Bulk buy-now alert",
    );

    await assertZeroRawBracketPrefixesInDom(page);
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
    await expect(page.getByTestId("hero-card-realistic")).toContainText("30s delay");
    await page.getByTestId("lag-pill-60").click();
    await expect(page.getByTestId("hero-card-realistic")).toContainText("60s delay");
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
