# TrueP&L submission brief

- **Project:** TrueP&L: Paper-Trade Auditor for Indian Telegram Tip Channels
- **Live Cloud Run App:** https://truepnl-994696280964.asia-south1.run.app
- **1080p Demo Video:** https://youtu.be/W_qDiRvghZQ
- **Public GitHub Repository:** https://github.com/vasishp/truepnl
- **Cloud Region:** Google Cloud `asia-south1` Mumbai
- **Local Quickstart:** `make demo` and `make verify`

---

## 1. Problem and primary-source numbers

Retail investors in India face two overlapping harms inside Telegram trading channels: fake off-exchange trading apps and manipulative option tip rooms executed inside real brokerage accounts.

1. **SEBI retail option loss studies:** Across 1.13 crore individual F&O traders, 92.8% lost ₹1.81 lakh crore net between FY22 and FY24, with brokerage and statutory taxes eating over a quarter of gross losses. Follow-up SEBI releases logged ₹1,05,603 crore in net retail losses across 91.0% of traders in FY25 and ₹91,685 crore across 87.7% in FY26.
2. **National and Hyderabad cyber-fraud losses:** In 2025, citizens reported ₹22,495 crore lost across 28.15 lakh complaints on the MHA NCRP portal, with roughly 76% tied to investment and trading scams. Full-year 2025 Telangana Cyber Security Bureau data logged ₹1,524 crore across 91,369 complaints, including ₹404.61 crore in Cyberabad and ₹261.68 crore in Hyderabad City.
3. **2025 and 2026 regulatory and tax rules:**
   - **SEBI `@valid` UPI rule:** Effective October 2025, registered Research Analysts and Investment Advisers must collect fees through `.ra@valid` or `.ia@valid` UPI handles, whereas unregistered Telegram VIP rooms solicit personal `@ybl` or `@okaxis` transfers and creator paywalls.
   - **April 2026 option tax increase:** Finance Act 2026 raised option sell and exercise STT from 0.10% to 0.15%, pushing high-turnover option scalping further negative after ₹20 brokerage, GST, and stamp duty.
   - **SEBI PaRRVA scope gap:** SEBI's return verification agency audits registered intermediaries only, leaving unregistered Telegram channels unchecked.

---

## 2. Core engineering components

1. **Three-line ₹1,00,000 reality simulator:** Compares Channel Claimed at 0-second delay against Actual Follower at 60-second delay and Took Tip & Forgot holding until 3:15 PM square-off or 3:29 PM expiry, reconciling every rupee of late-entry slippage and statutory taxes to zero residual error.
2. **Append-only SHA-256 archive and nightly Merkle anchor:** Chains every created, edited, and deleted Telegram post in Cloud Firestore under `allow update, delete: if false` and anchors a daily RFC 6962 Merkle root to locked Cloud Storage.
3. **Three-step scam filter and Gemini 2.5 parser:** Screens forwards, `.apk` files, paywalls, personal UPI IDs, and mismatched `INH` IDs in Python, wraps message text in `<untrusted_telegram_message>` XML tags, extracts structured fields via `gemini-2.5-flash` and `gemini-2.5-pro` in Mumbai, and prices trades in pure Python.
4. **Indian options danger checks:** Flags final-week stock-option physical delivery margin traps on `HDFCBANK 1700 CE`, skips calls missing explicit expiry dates like `"SENSEX 82800 CE SL - PIAD"`, rejects zero-volume illiquid strikes, and tags overnight gap-downs and Hero-Zero lottery calls.
5. **Zero-DM QR bridge and one-click key deletion:** Drops personal user and group chat frames at the socket layer before parsing, fences 16 worker shards in Firestore, and shreds the AES-256-GCM session key on disconnect.
6. **Intraday 3:45 PM strike embargo:** Masks open same-day option strikes and levels before 3:45 PM IST so historical audits never act as live trade tips, and enforces objective numerical wording compliant with Bharatiya Nyaya Sanhita Section 356.

---

## 3. Real 12-channel Indian Telegram corpus coverage in `sample_trading_channels.json`

| Real Telegram pattern | Sample post or bio | TrueP&L handling |
| :--- | :--- | :--- |
| Paywalled stop-loss and missing expiry on `@TECHNICAL_CALLS_FREE` | `"SENSEX 82800 CE ABOVE - 400 TRG - 420/450/470+++ SL - PIAD"` | Skips trade for missing expiry with ₹0 profit credit, flags missing stop-loss and VIP paywall funnel |
| Banned WhatsApp account handling on `@aakankshatrading9` | Bio cites `INH000013457` while posting `"FOR BEST ACCOUNT HANDLING SERVICE DM - https://wa.me/..."` | Flags prohibited profit-share account handling and `INH` entity mismatch |
| Coordinated cash-equity pump in private group `206` | `"Bulk trading close position notification Stock Name: HEROMOTORS Sell time: 9:30-10:00"` | Flags synchronized bulk-sell exit window before any LLM call |
| Hindsight `#DEMO TRADE` boast on `@aakankshatradingn` | `"180 TO 310 ALL TARGET DONE JACKPOT TRADE #DEMO TRADE"` | Rejects unanchored target boast with zero trade credit |
| RA impersonation clone on `@Indextradingnitinmurarkas` | Clones verified `@indextradingnitin` `INH100001849` with slot-reservation payment pitches | Surfaces SEBI impersonation mismatch and scam-bait warning |
| Verified RA delivery calls on `@motilaloswalofficial` | `"Conviction Delivery Idea BUY INDUSINDBK CMP 1015.25 SL 974 TGT 1098.65"` | Credits risk-defined call accurately and skips non-trade market commentary |

---

## 4. Three-minute judge walkthrough

Open https://truepnl-994696280964.asia-south1.run.app or run `make demo` locally at `http://localhost:3000`.

1. **Channel comparison on `/`:** Filter between `SEBI Verified` and `Unregistered / Alerts` to compare **Alpha Quant Index Desk** at ₹1,15,507 actual follower balance against **Nifty Jackpot King VIP** at ₹53,481 actual and ₹25,470 held till 3:15 PM.
2. **Rupee breakdown and delay toggles:** Open **Nifty Jackpot King VIP**, switch Entry Delay across 30s, 60s, and 3m, switch time window to `Since Joined`, and click `Proof` on the March 24 deleted call to inspect the SHA-256 chain and tax breakdown.
3. **Intraday embargo switch:** Open **Institutional QIB Block Pool** at `Live · 11:30 AM` to see the live option call masked until 3:45 PM, then click `Closed · 4:00 PM` in the top bar to unlock the settled trade.
4. **5-second tip check and QR flow:** Open `Check a Tip` at `/tip-check` to test the 10 sample chips with zero login, then click `Connect Telegram` in the top bar to step through channel selection and one-click key deletion.
