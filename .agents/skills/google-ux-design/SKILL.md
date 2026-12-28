---
name: google-ux-design
description: >-
  Google UX Design, Material, Core Web Vitals, and WCAG AA accessibility standards from skills.google
  and web.dev. Enforces clear financial information hierarchy, progressive disclosure, trust telemetry,
  complete UI state coverage, and mobile-first ergonomics.
---

# Google UX design and accessibility standards

Apply these product design, usability, and accessibility rules on every user-facing flow and review:

## 1. Information hierarchy and progressive disclosure
- **Above the fold (3-second comprehension)**: Answer the retail investor's core question first: *"What happened to ₹1,00,000 on this Telegram channel?"* Lead with the **3-Line Reality Comparison** (`Tipster Claimed` vs `Realistic Follower t+60s` vs `"Took Tip & Forgot" 15:15 IST`), ending rupee balances, and the **5 Forensic Red-Flag Badges**.
- **Progressive disclosure**: Keep per-trade execution logs, statutory STT/brokerage formulas, and raw SHA-256 / Merkle cryptographic proof hashes inside expandable drawers or secondary tabs so first-time users never face cognitive overload.

## 2. Exhaustive UI state coverage
Every screen and async widget must explicitly design and test:
- `loading`: Layout-stable skeleton placeholders (`CLS < 0.1`, zero layout shift).
- `empty`: Clear explanation when a newly linked channel has zero parsed calls yet, with an immediate action (test `@TruePnLBot` forward or load demo channel).
- `populated`: High-contrast tabular numerals (`font-variant-numeric: tabular-nums`) for rupee balances, percentages, and timestamps.
- `stale_or_embargoed`: Plain-English notice explaining why intraday open strikes remain masked until `15:45 IST` post-market per SEBI rules, showing historical closed performance meanwhile.
- `disputed_or_partial`: Transparent banners when `Unparsed Media Call Rate` is elevated (`> 20%` image/voice posts) or when backfill edits are quarantined.
- `error`: Specific recovery action for expired QR sessions, Telegram `FLOOD_WAIT` cooldowns, or network failures.

## 3. Accessibility (WCAG 2.1 AA) and Core Web Vitals
- Never convey profit/loss or badge severity by color alone: pair green/amber/crimson palettes with explicit `+`/`-` signs, icons, and text labels (`>= 4.5:1` text contrast).
- Maintain `>= 48x48 px` mobile tap targets (critical for Indian retail users opening links from Telegram on Android phones), semantic landmark headings (`h1` -> `h2` -> `h3`), visible keyboard `:focus-visible` rings, and `LCP < 2.5s` / `INP < 200ms`.

## 4. Trustworthy, non-advisory microcopy
- Use objective, BNS Section 356-safe factual telemetry ("14 of 42 calls edited after posting" rather than accusatory labels) and explicit non-SEBI-advisory disclaimers. Strip all AI-slop phrasing (`unslop`).
