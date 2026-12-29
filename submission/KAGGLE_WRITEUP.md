# Kaggle writeup: TrueP&L

Submission copy for the Gemini 4 Sprints Hyderabad Edition competition page on Kaggle.

---

## Title
TrueP&L: Paper-Trade Auditor for Indian Telegram Tip Channels

## Subtitle
Checks Telegram stock and option calls against real 1-minute NSE/BSE prices, 60-second entry lag, taxes, and deleted-message proofs.

---

**Focus Track.** Finance and AI for India.

## 1. The problem and who this is for

Every day, retail investors in India join free and paid Telegram channels that promise fast stock and option profits. In 2025, Indians reported ₹22,495 crore lost across 28.15 lakh cyber-fraud complaints on the MHA NCRP portal, and 76% of those losses came from investment and trading schemes. In Telangana alone, full-year 2025 TGCSB records logged ₹1,524 crore lost across 91,369 complaints, including ₹404.61 crore in Cyberabad and ₹261.68 crore in Hyderabad City where trading-scam FIRs averaged ₹31.74 lakh per victim. Separately, SEBI studies of 1.13 crore individual option traders documented ₹1.81 lakh crore in net retail F&O losses from FY22 to FY24, ₹1,05,603 crore in FY25, and ₹91,685 crore in FY26, with over 90% losing money.

### Who TrueP&L serves
TrueP&L is built for everyday Indian stock and options traders checking whether a Telegram channel actually makes money before trading its calls or paying ₹999 to ₹15,000 per month on Cosmofeed, SuperProfile, Rigi, or TagMango.

### Why existing checks leave a blind spot
1. **SEBI PaRRVA only covers registered advisors.** SEBI Circular `CIR/2025/51` audits registered Research Analysts and Investment Advisers, leaving unregistered Telegram tip channels unchecked.
2. **Personal broker P&L links only check the influencer's own account.** An operator can buy an illiquid option strike first, post the tip to 100,000 Telegram subscribers, profit as followers push the price up 60 seconds later, and quietly edit stop-losses or delete losing Telegram messages afterward.
3. **Scam pitches hide inside trading channels.** Fraudulent channels mix index option tips with sideloaded `.apk` trading apps, fake QIB institutional quota pitches, affiliate Demat churn links, banned WhatsApp profit-sharing offers, and personal `@okaxis` or `@ybl` UPI IDs that violate SEBI Circular `CIR/2025/86` requiring `.ra@valid` and `.ia@valid` handles.

---

## 2. What TrueP&L does

Instead of a vague trust score, TrueP&L paper-trades a Telegram channel's calls on a ₹1,00,000 starting balance against real 1-minute NSE and BSE candles and shows verified return and max drawdown across `7d`, `30d`, `90d`, `Q1`, `Q2`, `Last 100`, and `Since Joined` windows:
- **Channel Claimed:** Instant entry at the price typed in the Telegram message with zero fees.
- **Actual Follower:** Entry 60 seconds after the message timestamp, with 30-second and 3-minute toggles, real bid-ask spread, ₹20 per-order brokerage, GST, stamp duty, and the 0.15% option sell and exercise STT effective April 2026.
- **Took Tip & Forgot:** Entry 60 seconds after the post while ignoring fast mid-day chat exits and holding until the 3:15 PM broker auto-square-off or 3:29 PM expiry.

Users can paste or forward any single tip to `@TruePnLBot` on `/tip-check` with zero login for a 5-second check, or link one selected Telegram channel via a camera-scannable QR code. Every message, edit, and deletion is saved in an append-only archive alongside five risk checks: edit and delete rate, off-market entry price inflation, missing stop-loss and Hero-Zero exposure, brokerage and tax burn, and SEBI `INH` registration or UPI mismatches, plus the unparsed photo and voice rate.

![Three-Line Reality Comparison and Forensic Scorecard on Nifty Jackpot King VIP](https://raw.githubusercontent.com/vasishp/truepnl/main/docs/screenshots/02_jackpot_audit_3line.png)

---

## 3. How we built it with Gemini and Google Cloud

We built TrueP&L in Google Antigravity using modular skills from `github.com/google/skills` and `pstack`, and deployed it on Google Cloud in Mumbai `asia-south1`.

![TrueP&L System Architecture on Google Cloud Run, Firestore, and Vertex AI Gemini 2.5](https://raw.githubusercontent.com/vasishp/truepnl/main/docs/screenshots/00_architecture_diagram.png)

### How Gemini parses noisy Indian Telegram tips
Indian tip channels mix Hinglish, Devanagari, and shorthand like `"SENSEX 82800 CE ABOVE - 400 TRG - 420/450 SL - PIAD"` or `"Safe book 125, risky hold 180"`. TrueP&L processes each message in three steps:
1. **Pre-LLM scam and prompt-injection filter.** Zero-cost Python rules block forwarded winners inside tracked channels, scan messages and 6-hour bio snapshots for `.apk` downloads, paywall links, Demat referral spam, personal UPI handles, and mismatched SEBI `INH` numbers, count unparsed photo, voice, or sticker posts, and wrap raw text inside `<untrusted_telegram_message>` XML tags to block prompt injections.
2. **Gemini 2.5 structured extraction on Vertex AI Mumbai.** `gemini_extractor.py` calls `gemini-2.5-flash` at `temperature=0.0` via `google-genai` in `asia-south1` under zero-training governance per Telegram API ToS Clause 1.5 for 97% of messages, routing the hardest 3% of ambiguous reply chains to `gemini-2.5-pro`. Gemini returns a strict JSON schema with the symbol, strike, option type, explicit expiry date, entry range, targets, and stop-loss.
3. **Deterministic Python trade engine.** Gemini never calculates profit or timestamps. Python code enforces a 15-second typo window on post edits, keeps deleted losing calls in the ledger, skips option tips missing an explicit expiry date, rejects discontinued `"BANKNIFTY Weekly"` claims, splits `"safe book / risky hold"` exits 50/50, flags NSE Clearing `E-4` to `E-0` stock-option physical delivery margin traps, and prices fills on 1-minute candles.

### Google Cloud `asia-south1` stack
- **Cloud Run Services:** Runs the Next.js 15 web app and FastAPI backend, scaling to zero when idle and serving precomputed 4,077-byte channel summaries in `p95 = 10.64 ms`. An intraday guard masks live option strikes until 3:45 PM IST so historical audits never act as live tips.
- **Cloud Run Worker Pool and Reconciler Job:** Runs Telegram MTProto listeners fenced by 16 Firestore shard leases with a 10-second drain cooldown behind a socket filter that drops `peerUser` and `peerChat` private chat frames before parsing, paired with six `Asia/Kolkata` cron jobs at 09:14, 15:00, 15:15, 15:29, 15:31, and 00:05 IST.
- **Cloud Firestore, Cloud Storage, and Cloud KMS:** Stores append-only `message_events` linked by SHA-256 hashes under Firestore rules and a custom `archiveWriter` IAM role that deny updates and deletes, anchors daily RFC 6962 Merkle roots to locked Cloud Storage, and encrypts session keys in Cloud KMS for one-click `auth.logOut` and AES-256-GCM key deletion on disconnect.

![Cryptographic SHA-256 Tamper Proof and Statutory Tax Receipt Drawer](https://raw.githubusercontent.com/vasishp/truepnl/main/docs/screenshots/04_tamper_proof_drawer.png)

---

## 4. Verified results and how judges can test it

| Seeded Telegram channel | Profile | Channel Claimed | Actual Follower at 60s | Held till 3:15 PM | Key findings on ₹1,00,000 start |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Nifty Jackpot King VIP | Unregistered VIP tipster | ₹1,35,065 | ₹53,481, Max DD -52.2% | ₹25,470, Max DD -74.5% | Reconciled to ₹0 gap: -₹81,024 late entry and off-market price, -₹559 fees and taxes, -₹28,012 holding till 3:15 PM; ₹59,743 at 30s and ₹48,192 at 3m; 15.4% edited/deleted, 53.9% off-market price, 46.1% no-SL, 41.2% unparsed media |
| Alpha Quant Index Desk | Verified SEBI RA `INH000008421` | ₹1,18,585 | ₹1,15,507, Max DD -2.3% | ₹1,06,346, Max DD -3.0% | 6 trades across `NIFTY`, `SENSEX`, `BANKNIFTY`, and `RELIANCE` with 4 winners, 2 stop-loss exits, and 0% edited, deleted, or off-market flags |
| Institutional QIB Block Pool | APK and personal UPI funnel | ₹96,880 | ₹97,672 | ₹96,504 | Flags `.apk` file and personal `@ybl` UPI ID; hides 1 live call until 3:45 PM, unlocking at 4:00 PM to ₹1,00,260 Claimed, ₹1,01,045 Actual, and ₹98,191 at 3:15 PM |

Automated verification via `make verify` passes 151 Python and mutation tests with zero surviving mutants, 30 Vitest tests, and 6 Playwright browser flows, with `LCP = 188 ms`, `CLS = 0`, `INP = 24 ms`, and `60/60` mobile controls at or above `48x48 px`. Released under Apache License 2.0 in `LICENSE`.

![Zero-Login 5-Second Tip Check Verdicts on Real Indian Telegram Corpus](https://raw.githubusercontent.com/vasishp/truepnl/main/docs/screenshots/07_bot_check_verdicts.png)

### Test the live app with zero login
- **Live Cloud Run App:** https://truepnl-994696280964.asia-south1.run.app
- **1080p Demo Video:** https://youtu.be/W_qDiRvghZQ
- **Public GitHub Repo:** https://github.com/vasishp/truepnl

1. Open the Live Cloud Run App URL above. No account or Telegram login is required.
2. Click **View Track Record** on **Nifty Jackpot King VIP**, switch Entry Delay across 30s, 60s, and 3m, switch the window to `Since Joined`, and click **Proof** on the March 24 deleted trade to inspect the SHA-256 chain and tax breakdown.
3. Open **Institutional QIB Block Pool** at `Live · 11:30 AM`, then click **Closed · 4:00 PM** in the top Market bar to watch the 3:45 PM strike embargo unlock.
4. Click **Check a Tip** in the top bar and try any of the 10 sample chips, including the missing-expiry `"SL - PIAD"` `SENSEX` call, the WhatsApp account-handling pitch, and the `HEROMOTORS` bulk-sell alert.
