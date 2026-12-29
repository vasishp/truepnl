import fs from "node:fs";
import path from "node:path";
import { chromium } from "../apps/web/node_modules/playwright/index.mjs";

const totalSecArg = Number.parseFloat(process.argv[2] || "151.1");
const framesDir = process.argv[3];
if (!framesDir || Number.isNaN(totalSecArg)) {
  console.error("Usage: node record_walkthrough.mjs <audioDurationSec> <framesDir>");
  process.exit(2);
}

const CAPTURE_FPS = 20;
const TOTAL_SEC = totalSecArg + 0.5;
const TOTAL_FRAMES = Math.ceil(TOTAL_SEC * CAPTURE_FPS);
const VIEWPORT = { width: 1440, height: 810 }; // Exact 16:9 @2x Retina -> 2880x1620 -> supersampled 1920x1080
const BASE_URL = process.env.DEMO_BASE_URL || "http://localhost:3000";

function easeInOutCubic(p) {
  return p < 0.5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2;
}

function secToFrame(sec) {
  return Math.max(0, Math.min(TOTAL_FRAMES - 1, Math.round(sec * CAPTURE_FPS)));
}

async function settleUi(page, ms = 90) {
  await page.waitForTimeout(ms);
}

async function resolveCenter(page, locator, offsetX = 0, offsetY = 0) {
  await locator.waitFor({ state: "visible", timeout: 8000 });
  let box = await locator.boundingBox();
  if (box && (box.y < 10 || box.y + box.height > VIEWPORT.height - 10)) {
    await locator.scrollIntoViewIfNeeded();
    await page.waitForTimeout(40);
    box = await locator.boundingBox();
  }
  if (!box) {
    return null;
  }
  return {
    x: box.x + box.width / 2 + offsetX,
    y: box.y + box.height / 2 + offsetY,
  };
}

async function main() {
  fs.mkdirSync(framesDir, { recursive: true });
  const chromeApp = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
  const launchOpts = fs.existsSync(chromeApp)
    ? { headless: true, executablePath: chromeApp }
    : { headless: true };

  const browser = await chromium.launch(launchOpts);
  const context = await browser.newContext({
    viewport: VIEWPORT,
    deviceScaleFactor: 2,
  });

  await context.addInitScript(() => {
    const installOverlay = () => {
      if (document.getElementById("__demo-cursor")) return;

      const cursor = document.createElement("div");
      cursor.id = "__demo-cursor";
      Object.assign(cursor.style, {
        position: "fixed",
        left: "720px",
        top: "380px",
        width: "24px",
        height: "24px",
        marginLeft: "-12px",
        marginTop: "-12px",
        borderRadius: "9999px",
        background: "rgba(16, 185, 129, 0.30)",
        border: "2.5px solid #0F172A",
        boxShadow: "0 0 0 3px rgba(255,255,255,0.9), 0 4px 12px rgba(15,23,42,0.32)",
        pointerEvents: "none",
        zIndex: "2147483647",
      });
      document.body.appendChild(cursor);

      const badge = document.createElement("div");
      badge.id = "__demo-chapter-badge";
      Object.assign(badge.style, {
        position: "fixed",
        left: "20px",
        bottom: "18px",
        display: "flex",
        alignItems: "center",
        gap: "10px",
        padding: "8px 14px",
        borderRadius: "9999px",
        background: "rgba(15, 23, 42, 0.92)",
        color: "#F8FAFC",
        fontFamily: "system-ui, -apple-system, sans-serif",
        fontSize: "12.5px",
        boxShadow: "0 8px 24px rgba(15, 23, 42, 0.28)",
        border: "1px solid rgba(148, 163, 184, 0.32)",
        pointerEvents: "none",
        zIndex: "2147483646",
      });
      badge.innerHTML = `<span id="__demo-ch-tag" style="background:#10B981;color:#052E16;font-weight:700;padding:2px 8px;border-radius:9999px;font-size:11px;letter-spacing:0.04em;">1 · SITUATION</span><span id="__demo-ch-sub" style="font-weight:500;">TrueP&amp;L Live Audit</span>`;
      document.body.appendChild(badge);

      window.__setDemoCursor = (x, y, scale = 1, alpha = 0.3) => {
        window.__lastCursor = { x, y, scale, alpha };
        const c = document.getElementById("__demo-cursor");
        if (c) {
          c.style.left = `${x}px`;
          c.style.top = `${y}px`;
          c.style.transform = `scale(${scale})`;
          c.style.background = `rgba(16, 185, 129, ${alpha})`;
        }
      };
      window.__setDemoChapter = (tag, sub) => {
        window.__lastChapter = { tag, sub };
        const tEl = document.getElementById("__demo-ch-tag");
        const sEl = document.getElementById("__demo-ch-sub");
        if (tEl) tEl.textContent = tag;
        if (sEl) sEl.textContent = sub;
      };
      if (window.__lastChapter) {
        window.__setDemoChapter(window.__lastChapter.tag, window.__lastChapter.sub);
      }
      if (window.__lastCursor) {
        const lc = window.__lastCursor;
        window.__setDemoCursor(lc.x, lc.y, lc.scale, lc.alpha);
      }
    };

    window.__installDemoOverlay = installOverlay;
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", installOverlay);
    } else {
      installOverlay();
    }
  });

  const page = await context.newPage();

  // Warm up Next.js routes BEFORE frame 0 so transitions are instantaneous and skeleton-free
  for (const warmPath of [
    "/",
    "/tip-check",
    "/channels/tg_1770043210",
    "/channels/tg_1987654321",
    "/channels/tg_1845120987",
  ]) {
    await page.goto(`${BASE_URL}${warmPath}`, { waitUntil: "networkidle" });
  }

  // Park cleanly on Landing Page BEFORE Frame 0 (t = 0.00s)
  await page.goto(`${BASE_URL}/?eval_clock_ist=2026-04-06T11%3A30%3A00%2B05%3A30`, {
    waitUntil: "networkidle",
  });
  await page.getByTestId("channel-card-tg_1987654321").waitFor({ state: "visible" });
  await page.evaluate(() => window.scrollTo(0, 0));

  let curX = 720;
  let curY = 320;
  let curScrollY = 0;
  let dirty = true;

  // Frame-indexed action map and active animations
  const frameActions = new Map();
  const activeAnims = [];

  function scheduleAt(sec, label, fn) {
    const f = secToFrame(sec);
    if (!frameActions.has(f)) frameActions.set(f, []);
    frameActions.get(f).push({ sec, label, fn });
  }

  function scheduleChapter(sec, tag, sub) {
    scheduleAt(sec, `chapter:${tag}`, async () => {
      await page.evaluate(
        ({ t, s }) => {
          if (!document.getElementById("__demo-chapter-badge")) return;
          window.__setDemoChapter?.(t, s);
        },
        { t: tag, s: sub },
      );
    });
  }

  function scheduleScroll(startSec, endSec, targetY) {
    const f0 = secToFrame(startSec);
    const f1 = Math.max(f0 + 1, secToFrame(endSec));
    scheduleAt(startSec, `scrollStart->${targetY}`, async () => {
      const startY = await page.evaluate(() => window.scrollY);
      curScrollY = startY;
      activeAnims.push({
        f0,
        f1,
        step: async (p) => {
          const y = Math.round(startY + (targetY - startY) * easeInOutCubic(p));
          curScrollY = y;
          await page.evaluate((yy) => window.scrollTo(0, yy), y);
        },
      });
    });
  }

  function scheduleGlide(startSec, endSec, getLocatorFn, offsetX = 0, offsetY = 0) {
    const f0 = secToFrame(startSec);
    const f1 = Math.max(f0 + 1, secToFrame(endSec));
    scheduleAt(startSec, `glide@${startSec.toFixed(2)}s`, async () => {
      const loc = getLocatorFn();
      const pt = await resolveCenter(page, loc, offsetX, offsetY);
      if (!pt) return;
      const sx = curX;
      const sy = curY;
      activeAnims.push({
        f0,
        f1,
        step: async (p) => {
          const ep = easeInOutCubic(p);
          curX = sx + (pt.x - sx) * ep;
          curY = sy + (pt.y - sy) * ep;
          await page.evaluate(
            ({ x, y }) => window.__setDemoCursor?.(x, y, 1, 0.3),
            { x: curX, y: curY },
          );
        },
      });
    });
  }

  function scheduleClick(clickSec, label, getLocatorFn, glideDur = 0.45, settleMs = 140) {
    const glideStart = Math.max(0, clickSec - glideDur);
    scheduleGlide(glideStart, clickSec - 0.05, getLocatorFn);
    const fClick = secToFrame(clickSec);
    scheduleAt(clickSec, `click:${label}`, async () => {
      const loc = getLocatorFn();
      const pt = await resolveCenter(page, loc);
      if (pt) {
        curX = pt.x;
        curY = pt.y;
      }
      await page.evaluate(
        ({ x, y }) => window.__setDemoCursor?.(x, y, 0.72, 0.72),
        { x: curX, y: curY },
      );
      await loc.click();
      await settleUi(page, settleMs);
      activeAnims.push({
        f0: fClick + 1,
        f1: fClick + 4,
        step: async (p) => {
          const sc = 0.72 + 0.28 * p;
          const al = 0.72 - 0.42 * p;
          await page.evaluate(
            ({ x, y, s, a }) => window.__setDemoCursor?.(x, y, s, a),
            { x: curX, y: curY, s: sc, a: al },
          );
        },
      });
    });
  }

  function scheduleNavigate(sec, urlPath, waitTestId, tag, sub) {
    scheduleAt(sec, `goto:${urlPath}`, async () => {
      await page.goto(`${BASE_URL}${urlPath}`, { waitUntil: "networkidle" });
      if (waitTestId) {
        await page.getByTestId(waitTestId).waitFor({ state: "visible", timeout: 8000 });
      }
      await page.evaluate(() => window.scrollTo(0, 0));
      curScrollY = 0;
      await page.evaluate(
        ({ t, s, x, y }) => {
          window.__installDemoOverlay?.();
          window.__setDemoChapter?.(t, s);
          window.__setDemoCursor?.(x, y, 1, 0.3);
        },
        { t: tag, s: sub, x: curX, y: curY },
      );
      await settleUi(page, 80);
    });
  }

  // =========================================================================
  // EXACT ACOUSTIC TIMELINE LOCKED TO submission/TruePnL_Voiceover_STAR.mp3
  // =========================================================================

  // --- SCENE 1: SITUATION (0.00s -> 36.88s) ---
  // 0.00s - 1.63s: "Last year across India,"
  scheduleChapter(
    0.0,
    "1 · SITUATION",
    "₹22,495 Cr India Cyber Fraud · 76% Investment & Trading Scams",
  );
  // 1.91s - 7.99s: "retail citizens reported 22,495 crore rupees lost to cyber fraud,"
  scheduleGlide(1.8, 2.7, () => page.getByTestId("hero-chat-vs-reality-card"), -80, -30);
  // 8.38s - 12.44s: "and 76 percent of those losses came from investment and trading schemes."
  scheduleGlide(8.3, 9.2, () => page.getByTestId("hero-chat-vs-reality-card"), 95, 42);

  // 12.96s - 20.49s: "Right here in Cyberabad and Hyderabad City alone, trading and task scams wiped out more than 660 crore rupees,"
  scheduleChapter(
    12.95,
    "1 · SITUATION",
    "₹660+ Cr Lost in Cyberabad & Hyderabad · 90%+ Retail F&O Traders Lose Money",
  );
  scheduleScroll(13.0, 14.0, 320);
  scheduleGlide(14.3, 15.2, () => page.getByTestId("channel-card-tg_1770043210"));

  // 20.84s - 24.95s: "while SEBI found that over 90 percent of individual option traders lose money."
  scheduleGlide(20.85, 21.7, () => page.getByTestId("channel-card-tg_1845120987"));

  // 25.55s - 32.23s: "Every day, retail investors join Telegram tip channels flashing green profit screenshots and Hero Zero calls,"
  scheduleGlide(25.55, 26.4, () => page.getByTestId("channel-card-tg_1987654321"), -110, 18);

  // 32.51s - 36.35s: "with no way to check if those tips survive real market prices and taxes."
  scheduleGlide(32.5, 33.3, () => page.getByTestId("channel-card-tg_1987654321"), 60, 24);

  // --- SCENE 2: TASK & WHY NEEDED (36.88s -> 64.57s) ---
  // 36.88s - 41.34s: "Here is why True P and L is needed, and why existing tools miss the problem."
  scheduleChapter(
    36.88,
    "2 · WHY NEEDED",
    "SEBI PaRRVA Excludes Unregistered Telegram · Broker P&L Misses 60s Lag & Deletions",
  );
  scheduleScroll(37.0, 37.8, 250);
  scheduleGlide(38.2, 39.2, () => page.getByTestId("sebi-filter-SEBI_REGISTERED_RA"));

  // 42.04s - 46.93s: "SEBI's return verification agency, PaRRVA, only audits registered advisors,"
  scheduleClick(42.1, "SEBI Verified filter", () =>
    page.getByTestId("sebi-filter-SEBI_REGISTERED_RA"),
  );
  scheduleGlide(43.2, 44.0, () => page.getByTestId("channel-card-tg_1845120987"));

  // 47.21s - 50.41s: "leaving unregistered Telegram channels completely unchecked."
  scheduleClick(47.25, "Unregistered / Alerts filter", () =>
    page.getByTestId("sebi-filter-UNREGISTERED_OR_ALERT"),
  );
  scheduleGlide(48.2, 49.0, () => page.getByTestId("channel-card-tg_1987654321"));

  // 50.88s - 55.70s: "Even broker Verified P and L links only check the influencer's own personal account."
  scheduleClick(51.1, "All Channels filter", () => page.getByTestId("sebi-filter-ALL"));
  scheduleScroll(52.4, 53.4, 600);

  // 56.18s - 59.54s: "They never show what happened to a follower entering 60 seconds later,"
  scheduleClick(56.25, "How paper-trading works", () =>
    page.getByTestId("methodology-accordion-toggle"),
  );

  // 59.94s - 64.05s: "and they never catch losing calls that an admin quietly edited or deleted."
  scheduleScroll(60.0, 61.0, 0);
  scheduleGlide(61.3, 62.2, () => page.getByTestId("hero-chat-vs-reality-card"), 90, 52);

  // --- SCENE 3: LIVE ACTION (64.57s -> 103.76s) ---
  // 64.57s - 73.91s: "So we built True P and L using Google Antigravity, Google Agent Skills, Gemini 2.5 in Mumbai, Google Cloud Run, and Cloud Firestore."
  scheduleChapter(
    64.57,
    "3 · LIVE ACTION",
    "Built with Google Antigravity · Google Agent Skills · Gemini 2.5 Mumbai · Cloud Run · Firestore",
  );
  scheduleGlide(66.2, 67.4, () => page.getByTestId("clock-btn-1130-embargo"));
  scheduleGlide(69.5, 70.7, () => page.getByTestId("nav-open-qr-modal-btn"));
  scheduleGlide(72.2, 73.3, () => page.locator('a[href^="/tip-check"]').first());

  // 74.43s - 81.16s: "With zero login, paste or forward any single Telegram call to check its real NSE and BSE outcome in 5 seconds,"
  scheduleNavigate(
    74.4,
    "/tip-check?eval_clock_ist=2026-04-06T11%3A30%3A00%2B05%3A30",
    "preset-preset_settled_nifty_fake_scalp",
    "3 · LIVE ACTION",
    "Zero-Login 5-Second Tip Verifier · Real 1-Minute NSE & BSE Candles",
  );
  scheduleClick(
    76.3,
    "Fake Running Price Scalp preset",
    () => page.getByTestId("preset-preset_settled_nifty_fake_scalp"),
    0.45,
    220,
  );
  scheduleScroll(77.2, 78.1, 290);

  // 81.37s - 84.03s: "catching paywalled stop-losses,"
  scheduleClick(
    81.45,
    "SENSEX SL - PIAD preset",
    () => page.getByTestId("preset-preset_corpus_sensex_piad_sl"),
    0.4,
    220,
  );

  // 84.26s - 85.90s: "prohibited WhatsApp account handling,"
  scheduleClick(
    84.3,
    "WhatsApp Account-Handling preset",
    () => page.getByTestId("preset-preset_corpus_whatsapp_account_handling"),
    0.35,
    220,
  );

  // 86.11s - 87.66s: "and coordinated stock pumps."
  scheduleClick(
    86.15,
    "HEROMOTORS Bulk-Sell Pump preset",
    () => page.getByTestId("preset-preset_corpus_heromotors_bulk_pump"),
    0.35,
    220,
  );

  // 88.13s - 93.89s: "Or connect a Telegram channel via QR code behind a socket firewall that blocks all personal chats,"
  scheduleScroll(87.7, 88.05, 0);
  scheduleChapter(
    88.1,
    "3 · LIVE ACTION",
    "QR Channel Link · Socket Firewall Drops Personal Chats & DMs",
  );
  scheduleClick(88.25, "Open Connect Telegram Modal", () =>
    page.getByTestId("nav-open-qr-modal-btn"),
  );
  scheduleClick(
    89.35,
    "Check DPDP Consent",
    () => page.getByTestId("telegram-qr-link-modal").getByTestId("dpdp-consent-checkbox"),
    0.35,
    120,
  );
  scheduleClick(
    90.35,
    "Show QR Code",
    () => page.getByTestId("telegram-qr-link-modal").getByTestId("generate-qr-token-btn"),
    0.35,
    220,
  );
  scheduleClick(
    91.85,
    "Simulate QR Scan",
    () => page.getByTestId("telegram-qr-link-modal").getByTestId("sim-qr-scan-btn"),
    0.35,
    240,
  );
  scheduleClick(
    93.15,
    "Connect Selected Channel",
    () => page.getByTestId("telegram-qr-link-modal").getByTestId("bind-selected-channel-btn"),
    0.35,
    240,
  );

  // 94.15s - 95.58s: "with one-click key deletion."
  scheduleClick(
    94.25,
    "Disconnect & Shred Encryption Key",
    () => page.getByTestId("telegram-qr-link-modal").getByTestId("unlink-channel-btn"),
    0.3,
    240,
  );
  scheduleClick(
    95.85,
    "Close QR Modal",
    () => page.getByTestId("telegram-qr-link-modal").getByTestId("close-qr-modal-btn"),
    0.25,
    100,
  );

  // 96.11s - 100.48s: "During market hours, active option strikes stay hidden until 3:45 PM,"
  scheduleNavigate(
    96.15,
    "/channels/tg_1770043210?eval_clock_ist=2026-04-06T11%3A30%3A00%2B05%3A30",
    "hero-card-claimed",
    "3 · LIVE ACTION",
    "SEBI Intraday Guard · Active Option Strikes Masked Until 3:45 PM",
  );
  scheduleScroll(96.9, 97.7, 520);
  scheduleGlide(97.9, 98.7, () => page.getByTestId("ledger-row-trd_tg_1770043210_3005_v1"));

  // 100.80s - 103.29s: "and unlock automatically after market close."
  scheduleScroll(100.2, 100.6, 0);
  scheduleClick(
    100.85,
    "Unlock 4:00 PM Post-Market Clock",
    () => page.getByTestId("clock-btn-1600-postmarket"),
    0.3,
    260,
  );
  scheduleGlide(101.6, 102.3, () => page.getByTestId("hero-card-realistic"));

  // --- SCENE 4: VERIFIED RESULT (103.76s -> 151.07s) ---
  // 103.76s - 107.73s: "Look at the result on a typical VIP channel starting with one lakh rupees."
  scheduleNavigate(
    103.75,
    "/channels/tg_1987654321?eval_clock_ist=2026-04-06T11%3A30%3A00%2B05%3A30",
    "hero-card-claimed",
    "4 · VERIFIED RESULT",
    "Nifty Jackpot King VIP · ₹1,00,000 Starting Capital Reality Check",
  );
  scheduleGlide(104.8, 105.8, () => page.getByTestId("hero-card-claimed"), 0, -45);

  // 108.23s - 112.74s: "The channel claims you finished with one lakh thirty-five thousand and sixty-five rupees."
  scheduleChapter(
    108.25,
    "4 · VERIFIED RESULT",
    "Channel Claimed (0s Delay, ₹0 Fees): ₹1,35,065 (+35.1%)",
  );
  scheduleGlide(108.3, 109.1, () => page.getByTestId("hero-card-claimed"));

  // 113.17s - 120.48s: "Enter 60 seconds later and pay real slippage, brokerage, and April 2026's 0.15 percent options tax,"
  scheduleClick(113.6, "30s Delay Pill", () => page.getByTestId("lag-pill-30"), 0.4, 200);
  scheduleClick(115.6, "3m Delay Pill", () => page.getByTestId("lag-pill-180"), 0.4, 200);
  scheduleClick(117.6, "60s Delay Pill", () => page.getByTestId("lag-pill-60"), 0.4, 200);

  // 120.75s - 124.86s: "and your one lakh drops to fifty-three thousand four hundred and eighty-one rupees."
  scheduleChapter(
    120.75,
    "4 · VERIFIED RESULT",
    "Actual Follower (60s Delay + Slippage & 0.15% STT): ₹53,481 (-46.5%)",
  );
  scheduleGlide(120.8, 121.5, () => page.getByTestId("hero-card-realistic"));

  // 125.33s - 132.25s: "Miss fast chat exits and hold till 3:15 PM, and you are left with twenty-five thousand four hundred and seventy rupees,"
  scheduleChapter(
    125.35,
    "4 · VERIFIED RESULT",
    "Took Tip & Forgot (Held Till 3:15 PM): ₹25,470 (-74.5%) · ₹0 Gap Reconciled",
  );
  scheduleGlide(125.4, 126.2, () => page.getByTestId("hero-card-forgot"));
  scheduleScroll(129.8, 130.7, 340);

  // 132.51s - 136.46s: "with SHA-256 proof of every deleted losing trade."
  scheduleScroll(132.2, 132.8, 1060);
  scheduleChapter(
    132.5,
    "4 · VERIFIED RESULT",
    "Append-Only SHA-256 & Merkle Proof of Deleted Losing Call",
  );
  scheduleClick(
    133.1,
    "Open Deleted Call Proof Drawer",
    () => page.getByTestId("inspect-proof-trd_tg_1987654321_1007_v1"),
    0.3,
    240,
  );
  scheduleClick(
    134.35,
    "Expand SHA-256 & Merkle Hashes",
    () =>
      page
        .getByTestId("tamper-proof-drawer")
        .getByTestId("crypto-hashes-details")
        .locator("summary"),
    0.3,
    150,
  );

  // 136.87s - 140.40s: "Compare that against a verified SEBI Research Analyst baseline,"
  scheduleNavigate(
    136.85,
    "/channels/tg_1845120987?eval_clock_ist=2026-04-06T11%3A30%3A00%2B05%3A30",
    "hero-card-realistic",
    "4 · VERIFIED RESULT",
    "SEBI Registered RA Baseline (INH000008421) · ₹1,15,507 Actual (+15.5%, 0% Tamper)",
  );

  // 140.67s - 146.40s: "where actual follower capital grows cleanly to one lakh fifteen thousand five hundred and seven rupees."
  scheduleGlide(140.75, 141.5, () => page.getByTestId("hero-card-realistic"));
  scheduleScroll(144.4, 145.3, 300);

  // 146.86s - 151.07s: "True P and L turns Telegram hype into audited rupee truth."
  scheduleChapter(
    146.85,
    "TRUEP&L",
    "Audited Rupee Truth for Indian Telegram Tip Channels",
  );

  // =========================================================================
  // DETERMINISTIC FRAME-EXACT RENDER LOOP (ZERO DRIFT BY CONSTRUCTION)
  // =========================================================================
  let lastFramePath = null;
  let capturedCount = 0;
  let linkedCount = 0;

  for (let f = 0; f < TOTAL_FRAMES; f++) {
    for (let i = activeAnims.length - 1; i >= 0; i--) {
      const anim = activeAnims[i];
      if (f >= anim.f0 && f <= anim.f1) {
        const p = anim.f1 === anim.f0 ? 1 : (f - anim.f0) / (anim.f1 - anim.f0);
        await anim.step(Math.max(0, Math.min(1, p)));
        dirty = true;
      }
      if (f >= anim.f1) {
        activeAnims.splice(i, 1);
      }
    }

    const actions = frameActions.get(f);
    if (actions) {
      for (const act of actions) {
        await act.fn();
        dirty = true;
      }
    }

    const framePath = path.join(framesDir, `frame_${String(f).padStart(5, "0")}.jpg`);
    if (dirty || !lastFramePath) {
      await page.screenshot({ path: framePath, type: "jpeg", quality: 92 });
      lastFramePath = framePath;
      dirty = false;
      capturedCount++;
    } else {
      fs.linkSync(lastFramePath, framePath);
      linkedCount++;
    }

    if (f % 400 === 0 || f === TOTAL_FRAMES - 1) {
      console.log(
        `[FrameSync] frame=${f}/${TOTAL_FRAMES} t=${(f / CAPTURE_FPS).toFixed(2)}s captured=${capturedCount} linked=${linkedCount}`,
      );
    }
  }

  await context.close();
  await browser.close();
  console.log(`FRAMES_READY=${framesDir} total_frames=${TOTAL_FRAMES} fps=${CAPTURE_FPS}`);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
