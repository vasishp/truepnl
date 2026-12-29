import fs from "node:fs";
import path from "node:path";
import { expect, type Page } from "@playwright/test";
import { z } from "zod";
import { findBns356Violations } from "@truepnl/contracts";

export const E2E_ARTIFACTS_DIR = path.resolve(__dirname, "artifacts");

export const FORBIDDEN_RAW_BRACKET_PREFIXES = [
  "[CRITICAL]",
  "[WARNING]",
  "[VERIFIED]",
  "[AUDITED]",
  "[PARTIAL OR QUARANTINED]",
  "[SETTLED 3-LINE AUDIT]",
] as const;

export function ensureArtifactsDir(): string {
  fs.mkdirSync(E2E_ARTIFACTS_DIR, { recursive: true });
  return E2E_ARTIFACTS_DIR;
}

export async function saveArtifactScreenshot(
  page: Page,
  filename: string,
  options: { readonly fullPage?: boolean } = {},
): Promise<string> {
  const dir = ensureArtifactsDir();
  const targetPath = path.join(dir, filename);
  await page.screenshot({
    path: targetPath,
    fullPage: options.fullPage ?? false,
  });
  const stat = fs.statSync(targetPath);
  expect(stat.size).toBeGreaterThan(1024);
  return targetPath;
}

export function parseInrTextValue(rawText: string, contextLabel: string): number {
  const match = /([+-]?)₹([\d,]+(?:\.\d+)?)/.exec(rawText.trim());
  if (match === null) {
    throw new Error(`Unable to parse INR value from ${contextLabel}: "${rawText}"`);
  }
  const sign = match[1] === "-" ? -1 : 1;
  const digits = (match[2] ?? "0").replace(/,/g, "");
  const parsed = Number.parseFloat(digits);
  if (!Number.isFinite(parsed)) {
    throw new Error(`Non-finite INR value in ${contextLabel}: "${rawText}"`);
  }
  return sign * parsed;
}

export async function readHeroCardBalanceInr(
  page: Page,
  cardTestId: "hero-card-claimed" | "hero-card-realistic" | "hero-card-forgot",
): Promise<number> {
  const text = await page
    .getByTestId(cardTestId)
    .locator("p.text-2xl")
    .innerText();
  return parseInrTextValue(text, cardTestId);
}

export async function assertZeroBns356ViolationsInDom(page: Page): Promise<void> {
  const bodyText = await page.locator("body").innerText();
  const violations = findBns356Violations(bodyText);
  expect(
    violations,
    `DOM text matched forbidden BNS Section 356 pattern(s): ${violations.join(", ")}`,
  ).toEqual([]);
}

export async function assertZeroRawBracketPrefixesInDom(page: Page): Promise<void> {
  const visibleBodyText = await page.evaluate(() => document.body.innerText);
  const leakedPrefixes = FORBIDDEN_RAW_BRACKET_PREFIXES.filter((prefix) =>
    visibleBodyText.includes(prefix),
  );
  expect(
    leakedPrefixes,
    `Visible DOM leaked raw bracket prefix(es): ${leakedPrefixes.join(", ")}`,
  ).toEqual([]);
}

const CwvSnapshotSchema = z
  .object({
    lcpMs: z.number().nonnegative(),
    cls: z.number().nonnegative(),
    inpMs: z.number().nonnegative(),
  })
  .strict();

export type CwvSnapshot = z.infer<typeof CwvSnapshotSchema>;

const CWV_INIT_SCRIPT = `
(() => {
  const store = { lcpMs: 0, cls: 0, inpMs: 0 };
  Object.defineProperty(window, "__TRUEPNL_CWV__", {
    value: store,
    writable: false,
    configurable: true,
  });

  try {
    new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) {
        if (typeof entry.startTime === "number" && entry.startTime > store.lcpMs) {
          store.lcpMs = entry.startTime;
        }
      }
    }).observe({ type: "largest-contentful-paint", buffered: true });
  } catch {}

  try {
    new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) {
        if (!entry.hadRecentInput && typeof entry.value === "number") {
          store.cls += entry.value;
        }
      }
    }).observe({ type: "layout-shift", buffered: true });
  } catch {}

  try {
    new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) {
        if (typeof entry.duration === "number" && entry.duration > store.inpMs) {
          store.inpMs = entry.duration;
        }
      }
    }).observe({ type: "event", buffered: true, durationThreshold: 16 });
  } catch {}
})();
`;

export async function installCwvObservers(page: Page): Promise<void> {
  await page.addInitScript({ content: CWV_INIT_SCRIPT });
}

export async function collectCwvSnapshot(page: Page): Promise<CwvSnapshot> {
  const raw: unknown = await page.evaluate(() => {
    const candidate = Reflect.get(window, "__TRUEPNL_CWV__");
    if (typeof candidate === "object" && candidate !== null) {
      return {
        lcpMs: Number(Reflect.get(candidate, "lcpMs") ?? 0),
        cls: Number(Reflect.get(candidate, "cls") ?? 0),
        inpMs: Number(Reflect.get(candidate, "inpMs") ?? 0),
      };
    }
    return { lcpMs: 0, cls: 0, inpMs: 0 };
  });
  return CwvSnapshotSchema.parse(raw);
}

const MobileLayoutAuditSchema = z
  .object({
    scrollWidth: z.number().positive(),
    viewportWidth: z.number().positive(),
    checkedButtonsCount: z.number().int().nonnegative(),
    undersizedButtons: z.array(
      z
        .object({
          label: z.string(),
          width: z.number(),
          height: z.number(),
        })
        .strict(),
    ),
  })
  .strict();

export type MobileLayoutAudit = z.infer<typeof MobileLayoutAuditSchema>;

export async function auditMobileViewportAndTapTargets(
  page: Page,
): Promise<MobileLayoutAudit> {
  const raw: unknown = await page.evaluate(() => {
    const scrollWidth = document.documentElement.scrollWidth;
    const viewportWidth = window.innerWidth;
    const buttons = Array.from(document.querySelectorAll("button"));
    let checkedButtonsCount = 0;
    const undersizedButtons: { label: string; width: number; height: number }[] = [];

    for (const btn of buttons) {
      const style = window.getComputedStyle(btn);
      if (
        style.display === "none" ||
        style.visibility === "hidden" ||
        Number.parseFloat(style.opacity) === 0
      ) {
        continue;
      }
      const rect = btn.getBoundingClientRect();
      if (rect.width === 0 && rect.height === 0) {
        continue;
      }
      checkedButtonsCount += 1;
      if (rect.width < 47.5 || rect.height < 47.5) {
        const label =
          btn.getAttribute("data-testid") ??
          btn.getAttribute("aria-label") ??
          btn.textContent?.trim().slice(0, 48) ??
          "unnamed-button";
        undersizedButtons.push({
          label,
          width: Math.round(rect.width * 100) / 100,
          height: Math.round(rect.height * 100) / 100,
        });
      }
    }

    return {
      scrollWidth,
      viewportWidth,
      checkedButtonsCount,
      undersizedButtons,
    };
  });
  return MobileLayoutAuditSchema.parse(raw);
}
