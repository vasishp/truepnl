"""Slides 1 through 5 of the TrueP&L Buildathon Pitch Deck."""

from __future__ import annotations

from pathlib import Path
from pptx.presentation import Presentation

from slide_helpers import (
    AMBER_200,
    AMBER_50,
    AMBER_700,
    BLUE_200,
    BLUE_50,
    BLUE_700,
    CRIMSON_200,
    CRIMSON_50,
    CRIMSON_700,
    EMERALD_200,
    EMERALD_50,
    EMERALD_700,
    add_card,
    add_fitted_picture,
    add_footer,
    add_header,
)


def add_slides_1_to_5(prs: Presentation, imgs: dict[str, Path]) -> None:
    blank = prs.slide_layouts[6]

    # Slide 1: Executive overview
    s1 = prs.slides.add_slide(blank)
    add_header(
        s1,
        slide_num=1,
        kicker="Google Cloud asia-south1 & Vertex AI Gemini 2.5 Buildathon Submission",
        title="TrueP&L: Paper-Trade Reality Engine for Telegram Tip Channels",
        subtitle="Consumer fraud-detection utility converting selective Telegram option claims into net rupee truth",
    )
    add_card(
        s1,
        left=0.50,
        top=1.38,
        width=5.75,
        height=2.85,
        title="If You Started With INR 1,00,000 (Verified 90d Seed Audit)",
        bullets=[
            "1. Nifty Jackpot King VIP (tg_1987654321): Claimed INR 1,35,065 vs Actual 60s INR 53,481 vs Held till 3:15 PM INR 25,470.",
            "2. Alpha Quant Index Desk (Verified SEBI RA INH000008421): Claimed INR 1,18,585 vs Actual 60s INR 1,15,507 vs 3:15 PM INR 1,06,346.",
            "3. Zero-residual rupee waterfall reconciles lag, slippage, April 2026 0.15% STT, brokerage, and passive hold drag to INR 0.00 error.",
        ],
        fill_rgb=BLUE_50,
        border_rgb=BLUE_200,
        title_rgb=BLUE_700,
    )
    add_card(
        s1,
        left=0.50,
        top=4.40,
        width=5.75,
        height=2.52,
        title="Two Consumer Entry Paths (100% Telegram-Scoped)",
        bullets=[
            "Path A (@TruePnLBot 5s Quick Check at /tip-check): Forward any suspicious Telegram tip with zero login for a sub-6ms Stage 0 + NSE/BSE candle verdict.",
            "Path B (QR-Scoped MTProto Bridge): Audit private noforwards VIP channels with a Socket-Layer Zero-DM Firewall and 1-click DPDP key erasure.",
            "Built with Google Antigravity, Vertex AI Mumbai, Cloud Run, Firestore Native, KMS, and locked WORM storage.",
        ],
    )
    add_fitted_picture(s1, imgs["landing"], box_left=6.45, box_top=1.38, box_width=6.38, box_height=5.54)
    add_footer(s1, "One-command local demo: make demo  |  Full E2E + mutation verification gate: make verify")

    # Slide 2: Problem & primary-source evidence
    s2 = prs.slides.add_slide(blank)
    add_header(
        s2,
        slide_num=2,
        kicker="Verified Primary-Source Telemetry",
        title="Why Retail Investors Need Pre-Trade Telegram Forensic Verification",
        subtitle="Audited SEBI F&O loss studies, MHA / I4C NCRP records, and 2025 to 2026 regulatory mandates",
    )
    add_card(
        s2,
        left=0.50,
        top=1.38,
        width=4.00,
        height=2.75,
        title="SEBI Retail F&O Loss Studies",
        bullets=[
            "FY22 to FY24 (Sep 2024 study): 92.8% of 1.13 crore retail F&O traders lost INR 1.81 lakh crore net (91.1% in FY24 alone).",
            "FY25 & FY26 follow-ups: 91.0% lost INR 1,05,603 crore in FY25; 87.7% lost INR 91,685 crore in FY26.",
            "Transaction fees consumed >25% of gross retail losses before Finance Act Apr 2026 hiked option sell STT to 0.15%.",
        ],
        fill_rgb=CRIMSON_50,
        border_rgb=CRIMSON_200,
        title_rgb=CRIMSON_700,
    )
    add_card(
        s2,
        left=4.66,
        top=1.38,
        width=4.00,
        height=2.75,
        title="MHA / I4C & TGCSB Scam Data (2025)",
        bullets=[
            "India NCRP 2025: INR 22,495 crore lost across 28.15 lakh citizen complaints; ~76% of rupee losses tied to investment schemes.",
            "Telangana TGCSB 2025: INR 1,524 crore across 91,369 complaints; Cyberabad recorded INR 404.61 crore across 7,636 cases.",
            "Hyderabad City station logged INR 261.68 crore, averaging INR 31.74 lakh per trading-scam FIR.",
        ],
        fill_rgb=AMBER_50,
        border_rgb=AMBER_200,
        title_rgb=AMBER_700,
    )
    add_card(
        s2,
        left=8.82,
        top=1.38,
        width=4.01,
        height=2.75,
        title="SEBI PaRRVA & @valid UPI Gap",
        bullets=[
            "SEBI PaRRVA (CIR/2025/51, CARE + NSE PDC, May 2026) verifies regulated entities only and excludes unregistered Telegram channels.",
            "SEBI Circular CIR/2025/86 (Oct 1, 2025) mandates .ra@valid / .ia@valid UPI handles, exposing personal @okaxis / @ybl VIP funnels.",
            "Public scrapers miss private noforwards VIP rooms and lack SHA-256 edit/delete proofs.",
        ],
        fill_rgb=BLUE_50,
        border_rgb=BLUE_200,
        title_rgb=BLUE_700,
    )
    add_card(
        s2,
        left=0.50,
        top=4.32,
        width=6.05,
        height=2.60,
        title="Type 1 Off-Exchange Bait vs Type 2 Broker Tip Bleed",
        bullets=[
            "Type 1 (Counterfeit .apk apps, fake QIB allotments, mule UPI): Paper-trading alone cannot score fictional tickers, so Stage 0 blocks sideloaded binaries and personal UPI handles at ingestion.",
            "Type 2 (Deceptive F&O tips on Zerodha / Groww / Dhan): Operators inflate entry prices, edit stop-losses, delete losers, and churn 8 to 15 calls/day behind Cosmofeed, Rigi, or TagMango paywalls.",
        ],
    )
    add_card(
        s2,
        left=6.75,
        top=4.32,
        width=6.08,
        height=2.60,
        title="Why Broker Verified P&L Screenshots Mislead Followers",
        bullets=[
            "Self-verified broker screenshots reward thin-option front-runners who buy before posting and dump into follower market orders at t+60s.",
            "TrueP&L audits the actual Telegram broadcast stream from user join date against 1-minute NSE/BSE bars, OI/volume floors, and post-tax fills.",
        ],
    )
    add_footer(s2, "Sources: SEBI Sep 2024 / Jul 2025 / Aug 2026 F&O studies, SEBI CIR/2025/51 & CIR/2025/86, Finance Act 2026, MHA/I4C & TGCSB 2025.")

    # Slide 3: Three-Line Rupee Reality & Waterfall
    s3 = prs.slides.add_slide(blank)
    add_header(
        s3,
        slide_num=3,
        kicker="Innovation #1: Three-Line Paper-Trade Execution Engine",
        title="Converting Selective Point Claims into Reconciled INR 1,00,000 Outcomes",
        subtitle="Fixed-slot capital (5 x INR 20,000) with auto-expanding concurrency denominator and INR 0.00 residual",
    )
    add_card(
        s3,
        left=0.50,
        top=1.38,
        width=5.45,
        height=3.10,
        title="Three Standardized Execution Curves",
        bullets=[
            "Line 1 (Tipster Claimed, t+0s): Uses quoted entry_low and peak touched chat target with zero spread or tax drag.",
            "Line 2 (Realistic Follower, t+60s): Fills on real 1m NSE/BSE candles 60s after post time (30s / 3m toggles), SL_FIRST intrabar tie-breaker, bid-ask slippage, INR 20 brokerage, and 0.15% option sell STT.",
            "Line 3 ('Took Tip & Forgot', 15:15 IST / Expiry): Enters at t+60s and ignores chat exit replies, holding to 15:15 IST intraday square-off or 15:29 IST weekly/monthly expiry.",
        ],
    )
    add_card(
        s3,
        left=0.50,
        top=4.66,
        width=5.45,
        height=2.26,
        title="Exact Waterfall Proof (Nifty Jackpot King VIP)",
        bullets=[
            "Channel Claimed Balance (0s): INR 1,35,065 (+35.1%)",
            "Minus Late Entry & Off-Market Price (-INR 81,024) and Brokerage + Taxes (-INR 559) = Actual 60s: INR 53,481 (-46.5%; 30s: INR 59,743, 3m: INR 48,192)",
            "Minus Holding till 3:15 PM (-INR 28,012) = Took Tip & Forgot: INR 25,470 (-74.5%) [INR 0.00 residual].",
        ],
        fill_rgb=EMERALD_50,
        border_rgb=EMERALD_200,
        title_rgb=EMERALD_700,
    )
    add_fitted_picture(s3, imgs["jackpot_3line"], box_left=6.15, box_top=1.38, box_width=6.68, box_height=5.54)
    add_footer(s3, "Formal conservation property verified across randomized trade ledgers and mutation gates in tests/formal/.")

    # Slide 4: SEBI RA Benchmark vs Unregistered Tipster
    s4 = prs.slides.add_slide(blank)
    add_header(
        s4,
        slide_num=4,
        kicker="Neutral Audit Telemetry & 5-Badge Forensic Scorecard",
        title="Verified SEBI Research Analyst Baseline vs Manipulative Tip Channel",
        subtitle="Channels sort deterministically by link status and channel ID rather than return leaderboards",
    )
    add_card(
        s4,
        left=0.50,
        top=1.38,
        width=5.65,
        height=2.70,
        title="Alpha Quant Index Desk (Verified RA INH000008421)",
        bullets=[
            "INR 1,00,000 -> INR 1,18,585 Claimed (+18.6%) | INR 1,15,507 Actual 60s (+15.5%, Max DD -2.3%) | INR 1,06,346 3:15 PM (+6.3%).",
            "0.0% Edit/Delete Rate, 0.0% Fake-Price Inflation, 0.0% No-SL Exposure across 6 varied NIFTY, SENSEX, BANKNIFTY & RELIANCE trades.",
            "4 winners + 2 disciplined stop-loss exits; every call specifies contract expiry, stop-loss, and realistic live market entry.",
        ],
        fill_rgb=EMERALD_50,
        border_rgb=EMERALD_200,
        title_rgb=EMERALD_700,
    )
    add_card(
        s4,
        left=0.50,
        top=4.26,
        width=5.65,
        height=2.66,
        title="5 Channel Risk Checks (Never Filtered Out)",
        bullets=[
            "1. Edit & Delete Tamper Rate (15.4% on Jackpot VIP: 2 edited + 2 deleted losers).",
            "2. Fake Entry Price Inflation (53.9% quoted outside live 1m candle range; avg INR 7.4 off).",
            "3. No-SL & Hero-Zero Exposure (46.1%) + 4. Taxes & Brokerage (INR 559) + 5. SEBI & Scam Check.",
        ],
        fill_rgb=CRIMSON_50,
        border_rgb=CRIMSON_200,
        title_rgb=CRIMSON_700,
    )
    add_fitted_picture(s4, imgs["alpha_ra"], box_left=6.35, box_top=1.38, box_width=6.48, box_height=5.54)
    add_footer(s4, "Toggling 'With Stop-Loss Only' recomputes simulation curves while keeping the 5 Channel Risk Checks permanently visible.")

    # Slide 5: Cryptographic SHA-256 Chain & RFC 6962 WORM Proofs
    s5 = prs.slides.add_slide(blank)
    add_header(
        s5,
        slide_num=5,
        kicker="Innovation #2: Tamper-Evident Append-Only Archive",
        title="Catching Silent Message Edits and Deleted Losers with SHA-256 + WORM",
        subtitle="Cryptographic proof chain from Telegram socket capture to 5-year locked Cloud Storage",
    )
    add_card(
        s5,
        left=0.50,
        top=1.38,
        width=5.45,
        height=2.85,
        title="Append-Only Event Log & Custom IAM Enforcement",
        bullets=[
            "Captures MESSAGE_CREATED, MESSAGE_EDITED, MESSAGE_DELETED, AUDIT_GAP_DETECTED, and 6-hour CHANNEL_BIO_UPDATED events.",
            "Unicode NFC canonicalization ensures multi-script Hinglish and Devanagari hash deterministically.",
            "Firestore rules enforce allow update, delete: if false alongside custom archiveWriter IAM lacking update/delete permissions.",
        ],
    )
    add_card(
        s5,
        left=0.50,
        top=4.40,
        width=5.45,
        height=2.52,
        title="RFC 6962 WORM Merkle Anchor & Right of Reply",
        bullets=[
            "Nightly 00:05 IST job builds domain-separated RFC 6962 Merkle proofs (0x00 leaf, 0x01 node) in 5-year locked GCS WORM storage.",
            "Proof drawer renders Before & After Post Change diffs, 3-step SHA-256 history, statutory tax items, and non-destructive DISPUTED_PARSE notes.",
        ],
        fill_rgb=BLUE_50,
        border_rgb=BLUE_200,
        title_rgb=BLUE_700,
    )
    add_fitted_picture(s5, imgs["tamper_drawer"], box_left=6.15, box_top=1.38, box_width=6.68, box_height=5.54)
    add_footer(s5, "Telegram noforwards channels mask raw prose in public UI while preserving full SHA-256 mutation hashes and candle fills.")
