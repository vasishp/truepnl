import fs from "node:fs";
import path from "node:path";
import { chromium } from "../apps/web/node_modules/playwright/index.mjs";

const timingPath = process.argv[2];
const outDir = process.argv[3];
if (!timingPath || !outDir) {
  console.error("Usage: node record_walkthrough.mjs <timings.json> <outDir>");
  process.exit(2);
}

const timings = JSON.parse(fs.readFileSync(timingPath, "utf-8"));
// timings = { d1_ms, d2_ms, d3_ms, d4_ms, total_ms }

const VIEWPORT = { width: 1920, height: 1080 }; // Exact 1080p full-bleed viewport (zero grey margin)
const VIDEO_SIZE = { width: 1920, height: 1080 };
const BASE_URL = process.env.DEMO_BASE_URL || "http://localhost:3000";

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, Math.max(0, ms)));
}

async function moveAndClick(page, locator, pauseBeforeMs = 350, pauseAfterMs = 550) {
  await locator.waitFor({ state: "visible", timeout: 8000 });
  await locator.scrollIntoViewIfNeeded();
  const box = await locator.boundingBox();
  if (box) {
    const cx = box.x + box.width / 2;
    const cy = box.y + box.height / 2;
    await page.evaluate(
      ({ x, y }) => {
        window.__moveDemoCursor?.(x, y);
      },
      { x: cx, y: cy },
    );
    await sleep(pauseBeforeMs);
    await page.evaluate(
      ({ x, y }) => {
        window.__pulseDemoCursor?.(x, y);
      },
      { x: cx, y: cy },
    );
  }
  await locator.click();
  await sleep(pauseAfterMs);
}

async function moveOnly(page, locator, holdMs = 700) {
  await locator.waitFor({ state: "visible", timeout: 8000 });
  const box = await locator.boundingBox();
  if (box) {
    const cx = box.x + box.width / 2;
    const cy = box.y + box.height / 2;
    await page.evaluate(
      ({ x, y }) => {
        window.__moveDemoCursor?.(x, y);
      },
      { x: cx, y: cy },
    );
  }
  await sleep(holdMs);
}

async function setChapterBadge(page, tag, subtitle) {
  await page.evaluate(
    ({ t, s }) => {
      window.__setDemoChapter?.(t, s);
    },
    { t: tag, s: subtitle },
  );
}

async function smoothScrollTo(page, y, durationMs = 700) {
  await page.evaluate(
    async ({ targetY, dur }) => {
      const startY = window.scrollY;
      const diff = targetY - startY;
      const steps = Math.max(12, Math.round(dur / 25));
      for (let i = 1; i <= steps; i++) {
        const p = i / steps;
        const ease = p < 0.5 ? 2 * p * p : -1 + (4 - 2 * p) * p;
        window.scrollTo(0, startY + diff * ease);
        await new Promise((r) => setTimeout(r, dur / steps));
      }
    },
    { targetY: y, dur: durationMs },
  );
}

async function main() {
  fs.mkdirSync(outDir, { recursive: true });
  const chromeApp = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
  const launchOpts = fs.existsSync(chromeApp)
    ? { headless: true, executablePath: chromeApp }
    : { headless: true };

  const browser = await chromium.launch(launchOpts);
  const context = await browser.newContext({
    viewport: VIEWPORT,
    deviceScaleFactor: 2,
    recordVideo: {
      dir: outDir,
      size: VIDEO_SIZE,
    },
  });

  await context.addInitScript(() => {
    const installOverlay = () => {
      if (document.getElementById("__demo-cursor")) return;

      const cursor = document.createElement("div");
      cursor.id = "__demo-cursor";
      Object.assign(cursor.style, {
        position: "fixed",
        left: "720px",
        top: "405px",
        width: "22px",
        height: "22px",
        marginLeft: "-11px",
        marginTop: "-11px",
        borderRadius: "9999px",
        background: "rgba(16, 185, 129, 0.28)",
        border: "2.5px solid #0F172A",
        boxShadow: "0 0 0 3px rgba(255,255,255,0.85), 0 4px 12px rgba(15,23,42,0.3)",
        pointerEvents: "none",
        zIndex: "2147483647",
        transition: "left 320ms cubic-bezier(0.22, 1, 0.36, 1), top 320ms cubic-bezier(0.22, 1, 0.36, 1), transform 160ms ease",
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
        background: "rgba(15, 23, 42, 0.90)",
        color: "#F8FAFC",
        fontFamily: "system-ui, -apple-system, sans-serif",
        fontSize: "12.5px",
        boxShadow: "0 8px 24px rgba(15, 23, 42, 0.28)",
        border: "1px solid rgba(148, 163, 184, 0.3)",
        pointerEvents: "none",
        zIndex: "2147483646",
        backdropFilter: "blur(6px)",
      });
      badge.innerHTML = `<span id="__demo-ch-tag" style="background:#10B981;color:#052E16;font-weight:700;padding:2px 8px;border-radius:9999px;font-size:11px;letter-spacing:0.04em;">SITUATION</span><span id="__demo-ch-sub" style="font-weight:500;">TrueP&amp;L Live Demo</span>`;
      document.body.appendChild(badge);

      window.__moveDemoCursor = (x, y) => {
        cursor.style.left = `${x}px`;
        cursor.style.top = `${y}px`;
      };
      window.__pulseDemoCursor = () => {
        cursor.style.transform = "scale(0.72)";
        cursor.style.background = "rgba(16, 185, 129, 0.65)";
        setTimeout(() => {
          cursor.style.transform = "scale(1)";
          cursor.style.background = "rgba(16, 185, 129, 0.28)";
        }, 180);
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
    };

    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", installOverlay);
    } else {
      installOverlay();
    }
    setInterval(installOverlay, 250);
  });

  const page = await context.newPage();
  const tStart = Date.now();

  // ================= SCENE 1: SITUATION =================
  const s1End = tStart + timings.d1_ms;
  await page.goto(`${BASE_URL}/`, { waitUntil: "networkidle" });
  await setChapterBadge(
    page,
    "1 · SITUATION",
    "₹22,495 Cr India Fraud · ₹660+ Cr Hyderabad · 90%+ Retail F&O Losses",
  );
  await sleep(1400);
  await moveOnly(page, page.getByTestId("hero-chat-vs-reality-card"), 2800);
  await smoothScrollTo(page, 310, 900);
  await moveOnly(page, page.getByTestId("channel-card-tg_1987654321"), 2600);
  await moveOnly(page, page.getByTestId("channel-card-tg_1845120987"), 2600);
  await sleep(Math.max(0, s1End - Date.now()));

  // ================= SCENE 2: TASK & WHY NEEDED =================
  const s2End = s1End + timings.d2_ms;
  await setChapterBadge(
    page,
    "2 · WHY NEEDED",
    "SEBI PaRRVA Excludes Unregistered Telegram · Broker P&L Misses 60s Lag & Deletions",
  );
  await moveAndClick(page, page.getByTestId("sebi-filter-SEBI_REGISTERED_RA"), 400, 1800);
  await moveAndClick(page, page.getByTestId("sebi-filter-UNREGISTERED_OR_ALERT"), 400, 2000);
  await moveAndClick(page, page.getByTestId("sebi-filter-ALL"), 400, 1400);
  await smoothScrollTo(page, 680, 800);
  await moveAndClick(page, page.getByTestId("methodology-accordion-toggle"), 400, 2200);
  await smoothScrollTo(page, 0, 700);
  await sleep(Math.max(0, s2End - Date.now()));

  // ================= SCENE 3: ACTION =================
  const s3End = s2End + timings.d3_ms;
  await setChapterBadge(
    page,
    "3 · LIVE ACTION",
    "Zero-Login 5s Tip Check · Zero-DM QR Firewall · SEBI 3:45 PM Embargo Guard",
  );
  await page.goto(`${BASE_URL}/tip-check`, { waitUntil: "networkidle" });
  await setChapterBadge(
    page,
    "3 · LIVE ACTION",
    "5-Second Tip Verifier · Gemini 2.5 Hinglish Parser + Stage 0 Scam Shield",
  );
  await sleep(900);
  await moveAndClick(page, page.getByTestId("preset-preset_settled_nifty_fake_scalp"), 350, 2200);
  await moveAndClick(page, page.getByTestId("preset-preset_corpus_sensex_piad_sl"), 350, 2200);
  await moveAndClick(
    page,
    page.getByTestId("preset-preset_corpus_whatsapp_account_handling"),
    350,
    2000,
  );
  await moveAndClick(page, page.getByTestId("preset-preset_corpus_heromotors_bulk_pump"), 350, 2000);

  // QR Modal flow
  await smoothScrollTo(page, 0, 500);
  await moveAndClick(page, page.getByTestId("nav-open-qr-modal-btn"), 350, 900);
  const modal = page.getByTestId("telegram-qr-link-modal");
  await moveAndClick(page, modal.getByTestId("dpdp-consent-checkbox"), 300, 500);
  await moveAndClick(page, modal.getByTestId("generate-qr-token-btn"), 300, 1400);
  await moveAndClick(page, modal.getByTestId("sim-qr-scan-btn"), 300, 900);
  await modal.getByTestId("qr-state-pick-channel").waitFor({ state: "visible", timeout: 8000 });
  const pickOption = modal.locator('[role="radio"]').first();
  if ((await pickOption.count()) > 0) {
    await moveAndClick(page, pickOption, 250, 400);
  }
  await moveAndClick(page, modal.getByTestId("bind-selected-channel-btn"), 300, 1100);
  await moveAndClick(page, modal.getByTestId("unlink-channel-btn"), 300, 1800);
  await moveAndClick(page, modal.getByTestId("close-qr-modal-btn"), 250, 500);

  // Live 11:30 AM -> 4:00 PM SEBI Embargo Unlock
  await page.goto(`${BASE_URL}/channels/tg_1770043210`, { waitUntil: "networkidle" });
  await setChapterBadge(
    page,
    "3 · LIVE ACTION",
    "SEBI Intraday Guard · Active Strikes Hidden Till 3:45 PM Post-Market",
  );
  await smoothScrollTo(page, 520, 700);
  await moveOnly(page, page.getByTestId("ledger-row-trd_tg_1770043210_3005_v1"), 1800);
  await smoothScrollTo(page, 0, 500);
  await moveAndClick(page, page.getByTestId("clock-btn-1600-postmarket"), 350, 1400);
  await smoothScrollTo(page, 520, 600);
  await moveOnly(page, page.getByTestId("ledger-row-trd_tg_1770043210_3005_v1"), 1600);
  await moveAndClick(page, page.getByTestId("clock-btn-1130-embargo"), 250, 400);
  await sleep(Math.max(0, s3End - Date.now()));

  // ================= SCENE 4: RESULT =================
  const s4End = s3End + timings.d4_ms;
  await page.goto(`${BASE_URL}/channels/tg_1987654321`, { waitUntil: "networkidle" });
  await setChapterBadge(
    page,
    "4 · VERIFIED RESULT",
    "₹1,00,000 -> ₹1,35,065 Claimed vs ₹53,481 Actual (60s) vs ₹25,470 (3:15 PM)",
  );
  await sleep(1000);
  await moveOnly(page, page.getByTestId("hero-card-claimed"), 1600);
  await moveAndClick(page, page.getByTestId("lag-pill-30"), 300, 1200);
  await moveAndClick(page, page.getByTestId("lag-pill-180"), 300, 1200);
  await moveAndClick(page, page.getByTestId("lag-pill-60"), 300, 1400);
  await moveOnly(page, page.getByTestId("hero-card-forgot"), 1800);

  // Scroll to Growth Curve & SHA-256 Deleted Call Proof Drawer
  await smoothScrollTo(page, 380, 700);
  await sleep(1800);
  await smoothScrollTo(page, 1080, 800);
  await moveAndClick(
    page,
    page.getByTestId("inspect-proof-trd_tg_1987654321_1007_v1"),
    350,
    1800,
  );
  const drawer = page.getByTestId("tamper-proof-drawer");
  await moveAndClick(
    page,
    drawer.getByTestId("crypto-hashes-details").locator("summary"),
    300,
    2200,
  );
  await page.keyboard.press("Escape");
  await sleep(600);

  // Contrast with Verified SEBI RA Baseline (Alpha Quant Index Desk)
  await page.goto(`${BASE_URL}/channels/tg_1845120987`, { waitUntil: "networkidle" });
  await setChapterBadge(
    page,
    "4 · VERIFIED RESULT",
    "SEBI Registered RA Baseline (INH000008421) · ₹1,15,507 Actual (+15.5%, 0% Tamper)",
  );
  await moveOnly(page, page.getByTestId("hero-card-realistic"), 2000);
  await moveOnly(page, page.getByTestId("hero-card-forgot"), 1800);
  await smoothScrollTo(page, 340, 700);
  await sleep(Math.max(1200, s4End - Date.now() + 800));

  const video = page.video();
  await context.close();
  await browser.close();
  const recordedPath = await video.path();
  console.log(`RECORDED_WEBM=${recordedPath}`);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
