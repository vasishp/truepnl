# TrueP&L: Paper-trade auditor for Indian Telegram tip channels

- **Live Deployed App:** https://truepnl-994696280964.asia-south1.run.app
- **1080p Demo Video:** https://youtu.be/W_qDiRvghZQ
- **Public GitHub Repository:** https://github.com/vasishp/truepnl

TrueP&L checks whether Indian Telegram stock and option tip channels actually make money after real market prices, follower delay, brokerage, and statutory taxes. Users either paste or forward a single Telegram tip on `/tip-check` with zero login for a 5-second reality check, or connect one selected Telegram channel via QR code behind a socket filter that drops private chats and DMs.

Every archived call is replayed on a ₹1,00,000 starting balance against 1-minute NSE and BSE candles across three side-by-side curves: Channel Claimed at 0-second delay, Actual Follower at 60-second delay with April 2026 0.15% option sell STT and ₹20 per-order brokerage, and Took Tip & Forgot holding until the 3:15 PM square-off or 3:29 PM expiry. Posts, edits, and deletions are chained with SHA-256 hashes so wiped losing calls stay on the record.

## Verified benchmark on ₹1,00,000 starting capital

| Telegram channel | Profile | Channel Claimed | Actual Follower at 60s | Held till 3:15 PM | Key findings |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Nifty Jackpot King VIP | Unregistered VIP tipster | ₹1,35,065 | ₹53,481 | ₹25,470 | ₹81,024 lost to late entry and off-market prices, ₹559 to fees and taxes, 15.4% posts edited or deleted, 41.2% unparsed media posts |
| Alpha Quant Index Desk | Verified SEBI RA `INH000008421` | ₹1,18,585 | ₹1,15,507 | ₹1,06,346 | 6 trades across `NIFTY`, `SENSEX`, `BANKNIFTY`, and `RELIANCE` with 4 winners, 2 stop-loss exits, and 0% edited or deleted posts |
| Institutional QIB Block Pool | APK and personal UPI funnel | ₹96,880 | ₹97,672 | ₹96,504 | Flags sideloaded `.apk` binary and personal `@ybl` UPI ID; masks 1 open call until 3:45 PM, unlocking to ₹1,01,045 at 4:00 PM |
| Newly Linked VIP Room | Newly connected private channel | ₹1,00,000 | ₹1,00,000 | ₹1,00,000 | Genesis SHA-256 chain initialized and listening for incoming posts |

## Quickstart

Prerequisites: Python 3.11+ virtualenv in `.venv` and Node.js 20+ packages installed in `apps/web/node_modules`. Local mode runs offline with seeded NSE and BSE market fixtures and requires zero API keys.

```bash
# 1. Start the local FastAPI backend on :8080 and Next.js web app on :3000
make demo

# 2. Run the full verification suite: pytest, mutation checks, TypeScript, HTTP benchmarks, and Playwright E2E
make verify

# 3. Run unit, contract, parser, archive, API, and formal invariant tests
make test

# 4. Generate and validate the 10-slide 16:9 PowerPoint deck
make deck

# 5. Run the prose lint check across documentation
make unslop
```

For non-interactive CI startup checks, run `./scripts/start_demo.sh --smoke-test`. Copy `.env.example` to `.env` when configuring custom ports or Google Cloud variables.

## Product tour

### 1. Neutral channel directory

Tracked channels sort by connection status and channel ID rather than return rankings, avoiding survivorship leaderboards.

![TrueP&L landing directory and SEBI category filters](docs/screenshots/01_landing_channels.png)

### 2. Three-line ₹1,00,000 reality simulator and risk checks

On Nifty Jackpot King VIP, the channel claims ₹1,35,065, while a follower entering 60 seconds later finishes with ₹53,481 and a passive holder finishes with ₹25,470. The rupee breakdown reconciles all three totals to zero residual gap.

![Nifty Jackpot King VIP three-line rupee simulator and forensic scorecard](docs/screenshots/02_jackpot_audit_3line.png)

### 3. Tamper proof and tax receipt drawer

Clicking `Proof` on any settled trade opens the before-and-after edit or deletion timestamps, the SHA-256 event hash chain, the daily Merkle root proof, and itemized brokerage and statutory taxes.

![Cryptographic tamper proof and statutory fee drawer](docs/screenshots/04_tamper_proof_drawer.png)

### 4. Intraday 3:45 PM strike embargo

While the market clock is set to 11:30 AM IST, open same-day option strikes, entry levels, targets, and stop-losses stay hidden until 3:45 PM IST so historical audits cannot be used as live trade tips.

![SEBI 15:45 IST intraday strike embargo redaction](docs/screenshots/05a_qib_embargo_1130.png)

### 5. Zero-login 5-second tip check

Users test single Telegram tips on `/tip-check` without signing in, including real Indian Telegram samples covering paywalled stop-losses, banned WhatsApp account handling, and coordinated bulk-sell alerts.

![TruePnLBot 5-second forward-a-tip verifier](docs/screenshots/07_bot_check_verdicts.png)

### 6. Mobile layout at 390px width

Every summary card, entry-delay toggle, risk tile, and trade row fits a `390x844` mobile viewport without horizontal scrolling and meets `48x48px` tap targets across all 60 interactive controls.

<img src="docs/screenshots/08_mobile_390px_audit.png" alt="Mobile 390px audit view" width="390" />

## System architecture

![TrueP&L System Architecture](docs/screenshots/00_architecture_diagram.png)

```mermaid
flowchart LR
    subgraph Ingestion["Telegram Ingestion"]
        BOT["@TruePnLBot Webhook\n5s Tip Check, Zero Login"]
        QR["QR MTProto Bridge\nSocket Zero-DM Filter + 16-Shard Lease"]
    end

    subgraph Archive["Append-Only Archive"]
        LOG[("Cloud Firestore Native\nmessage_events\nSHA-256 Hash Chain")]
        WORM[("Cloud Storage Locked Bucket\n00:05 IST Merkle Root")]
    end

    subgraph Intelligence["Scam Filter & Gemini Parser"]
        S0["Stage 0 Python Filter\nAPK, @valid UPI, INH Bio, Forward Gate"]
        S1["Stage 1 Vertex AI Mumbai\nGemini 2.5 Flash + Pro, XML Fenced"]
        S2["Stage 2 Python Signal FSM\nMissing-Expiry Skip + 15s Edit Lock"]
    end

    subgraph Quant["3-Line Quant Engine & BFF"]
        QE["3-Line Paper-Trade Engine\nNSE/BSE 1m Bars + Apr 2026 STT"]
        ROLL[("4 KB Channel Rollup\nCohort Slicer + 3:45 PM Embargo")]
        WEB["Next.js 15 Audit UI\n3-Line Chart + Proof Drawer"]
    end

    BOT --> S0
    QR --> LOG
    LOG --> WORM
    LOG --> S0 --> S1 --> S2 --> QE --> ROLL --> WEB
```

## Google AI and Cloud stack in Mumbai `asia-south1`

| Layer | Google technology | Role in TrueP&L |
| :--- | :--- | :--- |
| Multi-agent build | Google Antigravity | Parallel contract, parser, quant, archive, API, UI, and formal test waves |
| Hinglish & Devanagari extraction | Vertex AI `gemini-2.5-flash` and `gemini-2.5-pro` | Extracts structured JSON trade fields at `temperature=0.0` inside XML prompt-injection tags |
| Web app & API | Cloud Run Services | Hosts Next.js 15 and FastAPI, scaling to zero and masking active strikes before 3:45 PM IST |
| Telegram channel listeners | Cloud Run Worker Pool | Runs stateful MTProto workers fenced by 16 Firestore shard leases |
| Market schedule jobs | Cloud Run Job + Cloud Scheduler | Runs six `Asia/Kolkata` checkpoints at 09:14, 15:00, 15:15, 15:29, 15:31, and 00:05 IST |
| Append-only database | Cloud Firestore Native | Stores `message_events` with `allow update, delete: if false` and 4 KB channel rollups |
| Daily root retention | Cloud Storage Bucket Lock | Retains nightly cross-channel RFC 6962 Merkle roots |
| Session key security | Cloud KMS + Secret Manager | Wraps per-session AES-256-GCM keys and shreds the data key on one-click disconnect |

## Runtime benchmarks

Measured automatically via `make verify` in `apps/web/e2e/artifacts/verification_summary.json`:

- **Channel audit API latency across 50 requests:** `p50 = 4.90 ms`, `p95 = 10.64 ms`, `max = 14.16 ms`, zero errors.
- **Single-tip check latency across 20 requests:** `p50 = 2.89 ms`, `p95 = 5.24 ms`, zero errors.
- **Channel rollup payload size:** `4,077 bytes` serialized against a `12,288`-byte budget.
- **Mobile Core Web Vitals at `390x844`:** `LCP = 188 ms`, `CLS = 0`, `INP = 24 ms`, `60/60` controls `>= 48x48 px`.

## Cloud deployment

Bootstrap Google Cloud APIs, service accounts, Firestore, Secret Manager, and a `$5` monthly budget alert in Mumbai `asia-south1`, then deploy:

```bash
export PROJECT_ID="your-gcp-project-id"
export REGION="asia-south1"
./infra/setup.sh
./infra/cloudrun/deploy_asia_south1.sh
```

See `DECISIONS.md` for architectural trade-offs and the monthly cost breakdown, and `./infra/teardown.sh` for interactive resource cleanup.

## Repository layout

- `packages/contracts/`: Shared Pydantic v2, JSON Schema, and TypeScript Zod schemas plus seeded 90-day NSE and BSE fixtures.
- `packages/parser_fsm/`: Pre-LLM scam filter, Vertex AI Gemini 2.5 structured extractor, and Python signal state machine.
- `packages/quant_engine/`: Three-line paper-trade engine, April 2026 tax calculator, stock-option delivery margin check, and cohort slicer.
- `packages/telegram_archive/`: Socket Zero-DM filter, SHA-256 append-only SQLite and Firestore stores, Merkle proofs, and QR coordinator.
- `services/api/`: FastAPI backend and 3:45 PM IST embargo guard.
- `apps/web/`: Next.js 15, React 19, and Tailwind CSS 3.4 web app with Vitest and Playwright suites.
- `infra/`: Firestore security rules, custom IAM role, Dockerfiles, Cloud Run manifests, and `setup.sh` / `teardown.sh`.
- `tests/formal/`: Mutation-tested invariants for rupee conservation, hash-chain tamper detection, embargo redaction, and Zero-DM filtering.

## Open-source license

Released under the Apache License 2.0. See `LICENSE` in the repository root for full terms.

## Regulatory disclosure

TrueP&L is a consumer software tool that paper-trades historical messaging claims using standardized NSE and BSE lot sizes, brokerage, STT, and slippage rules. TrueP&L is not a SEBI-registered Research Analyst, Investment Adviser, or Past Risk and Return Verification Agency. Nothing in this project is investment advice or a recommendation to buy, sell, or follow any channel.
