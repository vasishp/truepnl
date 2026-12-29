# TrueP&L demo video voiceover script (STAR format)

**Target runtime:** ~2 minutes 30 seconds at natural conversational pace (~2,280 characters)  
**Format:** `Situation -> Task (Why It Matters) -> Action -> Result`  
**Screen-recording companion:** Run `make demo` and open `http://localhost:3000` (or your deployed Cloud Run URL).

---

## 1. Clean TTS paste block (for ElevenLabs text-to-speech)

Copy or generate from the block below. Indian rupee figures are phrased phonetically so text-to-speech pronounces lakhs, crores, and percentages naturally without stumbling over currency symbols.

```text
Last year across India, retail citizens reported 22,495 crore rupees lost to cyber fraud, and 76 percent of those rupee losses came from investment and trading schemes. Right here in Cyberabad and Hyderabad City alone, trading and task scams wiped out more than 660 crore rupees. At the same time, SEBI's multi-year derivatives study showed that over 90 percent of individual option traders lose money. Every single day, retail investors join Telegram tip channels flashing green profit screenshots and Hero Zero jackpot calls, with no objective way to check whether a channel's tips actually make money after real market prices and taxes.

Here is why True P and L is needed, and why existing tools miss the problem. SEBI's return verification agency, PaRRVA, only audits registered intermediaries. Unregistered Telegram channels sit completely outside it. Even broker Verified P and L links only check the influencer's own personal trading account. They do not show what happened to a follower entering 60 seconds later, and they never catch losing calls that a channel admin quietly edited or deleted after the market moved. Retail investors needed an independent reality engine before risking their savings or paying for a VIP group.

So we built True P and L using Google Antigravity, Google Agent Skills, Gemini 2.5 on Vertex AI in Mumbai, Google Cloud Run, and Cloud Firestore. Users have two ways to check a Telegram channel. With zero login, you can forward any single Telegram call to True P and L Bot and get a 5-second reality check. Or you can link a selected Telegram channel via QR code behind a socket-level firewall that drops all personal chats and direct messages before deserialization. Every channel post, edit, deletion, and bio change is locked into an append-only SHA-256 hash chain in Cloud Firestore, anchored nightly to locked Cloud Storage. Before paper trading, Stage 0 and Gemini parse noisy Hinglish option calls, block forwarded cherry-picked winners, and flag unverified SEBI registration numbers, sideloaded APK files, and personal UPI handles. Then our quant engine replays every valid call across three standardized curves on one lakh rupees of starting capital: what the tipster claimed at zero delay, what a realistic follower made 60 seconds later after real NSE and BSE slippage plus April 2026's 0.15 percent options tax and brokerage, and what happened if you took the tip, missed fast mid-day chat exits, and held until the 3:15 PM auto square-off. During market hours, active option strikes stay masked until 3:45 PM so True P and L never acts as a live tip feed.

Look at the result on a typical high-churn VIP channel in our audit. On one lakh rupees starting capital, the channel claims you finished with one lakh thirty-five thousand and sixty-five rupees. Enter 60 seconds after the post and pay real slippage, brokerage, and statutory taxes, and your one lakh actually drops to fifty-three thousand four hundred and eighty-one rupees. Miss the mid-day exit replies and hold until 3:15 PM, and you are left with twenty-five thousand four hundred and seventy rupees, reconciled down to zero residual error, with cryptographic proof of every edited stop-loss and deleted losing trade. Compare that side by side with a verified SEBI Research Analyst baseline, where actual 60-second follower capital grows cleanly to one lakh fifteen thousand five hundred and seven rupees across disciplined stop-loss trades. True P and L turns selective Telegram hype into audited rupee truth before retail traders lose their capital.
```

---

## 2. Timed screen-recording cue sheet (STAR breakdown)

| Section & timestamp | On-screen action (`http://localhost:3000`) | Spoken line cue |
| :--- | :--- | :--- |
| **S: Situation** (`0:00 - 0:32`) | Open `/` landing page. Pan slowly across the neutral channel directory header and the four channel cards (`Nifty Jackpot King VIP`, `Alpha Quant Index Desk`, `Institutional QIB Block Pool`, `Newly Linked VIP Room`). | *"Last year across India, retail citizens reported 22,495 crore rupees lost..."* through *"...after real market prices and taxes."* |
| **T: Task & Selling Point** (`0:32 - 1:02`) | Click the `SEBI Verified` and `Unregistered / Alerts` filter pills on `/`, then inspect the `How paper-trading works` section. | *"Here is why True P and L is needed..."* through *"...before risking their savings or paying for a VIP group."* |
| **A: Action** (`1:02 - 1:52`) | 1. Click `Check a Tip` (`/tip-check`) and click `SENSEX Call · 'SL - PIAD' & No Expiry` and `WhatsApp Account-Handling Pitch`.<br>2. Click `Connect Telegram` modal -> check DPDP consent -> `Generate QR Code` -> `Simulate Scan` -> close.<br>3. Open `/channels/tg_1770043210` at `Live · 11:30 AM` (`Live option call · Hidden till 3:45 PM`) and click `Closed · 4:00 PM` in the top Market clock bar to show embargo unlock (`₹1,00,260` / `₹1,01,045` / `₹98,191`). | *"So we built True P and L using Google Antigravity..."* through *"...so True P and L never acts as a live tip feed."* |
| **R: Result** (`1:52 - 2:35`) | 1. Open `/channels/tg_1987654321` (`Nifty Jackpot King VIP`). Highlight the `₹1,35,065 -> ₹53,481 -> ₹25,470` cards, the `Exact match (₹0 gap)` waterfall (`-₹81,024`, `-₹559`, `-₹28,012`), the `₹1,00,000 Growth Curve`, and the `5 Channel Risk Checks`.<br>2. Click `Proof` on the March 24 deleted call to show `Before & After Post Change` plus SHA-256 and statutory tax receipt.<br>3. Switch to `/channels/tg_1845120987` (`Alpha Quant Index Desk`) showing `₹1,18,585` claimed and `₹1,15,507` actual 60s follower balance. | *"Look at the result on a typical high-churn VIP channel..."* through *"...audited rupee truth before retail traders lose their capital."* |

---

## 3. Short 90-second cut (~1,180 characters, backup for tight free-tier TTS quota)

Use this version if your ElevenLabs account has fewer than 2,300 characters remaining this month:

```text
In 2025, Indians reported 22,495 crore rupees lost to cyber fraud, including over 660 crore rupees in Cyberabad and Hyderabad City, while SEBI found that 9 out of 10 retail option traders lose money. Retail investors join Telegram tip channels every day with no way to verify if those calls survive real market prices and taxes.

SEBI's PaRRVA agency only audits registered advisors, leaving unregistered Telegram channels unchecked, and broker Verified P and L screenshots never show follower lag or deleted losing calls.

We built True P and L on Google Cloud Run, Cloud Firestore, and Gemini 2.5 in Mumbai using Google Antigravity and Google Agent Skills. Forward any tip to True P and L Bot for a 5-second check with zero login, or link a channel via QR behind a socket firewall that drops all personal messages. Every post, edit, and deletion is chained with SHA-256 in Firestore. Gemini parses Hinglish option calls, catches unverified SEBI IDs, APK links, and personal UPI handles, and runs a three-line paper-trading engine against 1-minute NSE and BSE candles and April 2026's 0.15 percent options tax, while masking live intraday strikes until 3:45 PM.

On a typical VIP channel, a claimed balance of one lakh thirty-five thousand and sixty-five rupees on one lakh capital drops to fifty-three thousand four hundred and eighty-one rupees for an actual 60-second follower, and twenty-five thousand four hundred and seventy rupees if held to the 3:15 PM square-off, reconciled to zero error with cryptographic proof of every deleted loser. True P and L turns Telegram hype into audited rupee truth.
```
