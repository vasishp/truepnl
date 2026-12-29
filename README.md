# TrueP&L: Consumer fraud-detection paper-trade reality engine for Indian Telegram tip channels

- **Live Deployed App (Google Cloud Run Mumbai `asia-south1`):** https://truepnl-994696280964.asia-south1.run.app
- **1080p Narrated Demo Video (YouTube):** https://youtu.be/W_qDiRvghZQ
- **Public GitHub Repository:** https://github.com/vasishp/truepnl

TrueP&L is a consumer fraud-detection and forensic paper-trade audit engine built for Indian retail investors evaluating Telegram stock and options tip channels. Retail followers either forward a single Telegram message to `@TruePnLBot` for a 5-second reality check with zero login, or link a selected public or `noforwards` VIP Telegram channel via a QR-scoped MTProto bridge backed by an append-only SHA-256 event log.

TrueP&L replays every archived Telegram call against historical NSE and BSE 1-minute market candles, human execution delay (`t + 60s`), April 2026 Indian statutory trading taxes (`0.15%` options sell STT, `INR 20` per-order brokerage, exchange turnover fees, stamp duty, and `18%` GST), passive `"Took Tip & Forgot"` (`15:15 IST` intraday auto-square-off or `15:29 IST` expiry) behavior, and cryptographic edit or deletion proofs. Every channel starts from a standardized `₹1,00,000` fixed-slot capital baseline and reconciles claimed paper gains to actual net follower outcomes with `₹0.00` residual error.

## Verified benchmark comparison on `₹1,00,000` starting capital

| Audited Telegram channel | Classification | Channel Claim (`t + 0s`) | Actual Follower (`t + 60s`) | `"Took Tip & Forgot"` (`3:15 PM` / Expiry) | Key forensic telemetry |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `Nifty Jackpot King VIP` (`tg_1987654321`) | Unregistered options tipster (`INH000099999` mismatch) | `₹1,35,065` (`+35.1%`) | `₹53,481` (`-46.5%`; `30s`: `₹59,743`, `3m`: `₹48,192`) | `₹25,470` (`-74.5%`) | `15.4%` edit/delete rate, `53.9%` fake-price inflation, `46.1%` no-SL/hero-zero exposure, `41.2%` unparsed media rate, `superprofile.bio` + `kingtips@okaxis` flags, reconciled to `₹0.00` residual |
| `Alpha Quant Index Desk` (`tg_1845120987`) | Verified SEBI-registered RA (`INH000008421`) | `₹1,18,585` (`+18.6%`) | `₹1,15,507` (`+15.5%`; `30s`: `₹1,16,334`, `3m`: `₹1,14,563`) | `₹1,06,346` (`+6.3%`) | `0.0%` edit/delete rate, `0.0%` fake-price inflation, `0.0%` no-SL exposure, `6` risk-defined trades across `NIFTY`, `SENSEX`, `BANKNIFTY`, and `RELIANCE` (`4` winners + `2` disciplined SL exits) |
| `Institutional QIB Block Pool` (`tg_1770043210`) | Unregistered APK + personal UPI funnel | `₹96,880` (`-3.1%`) | `₹97,672` (`-2.3%`) | `₹96,504` (`-3.5%`) | `1` sideloaded `.apk` binary, `qibpool@ybl` non-`@valid` UPI handle, `1` open live call hidden till `3:45 PM` (unlocks at `4:00 PM` to `₹1,00,260` / `₹1,01,045` / `₹98,191`) |
| `Newly Linked VIP Room` (`tg_1600000001`) | Newly bound private invite channel | `₹1,00,000` (`0` settled) | `₹1,00,000` (`0` settled) | `₹1,00,000` (`0` settled) | Genesis SHA-256 chain initialized and listening for incoming posts |

## One-command quickstart

Prerequisites: Python `3.11+` virtualenv in `.venv` and Node.js `20+` dependencies installed in `apps/web/node_modules`. Zero external API keys or live credentials are required in local hermetic mode (`TRUEPNL_ENV=local`).

```bash
# 1. Boot the hermetic FastAPI BFF (:8080) and Next.js UI (:3000) with seeded NSE/BSE fixtures
make demo

# 2. Run the full verification gate (Pytest, formal mutation proofs, TS checks, HTTP benchmarks, Playwright E2E)
make verify

# 3. Run unit, contract, parser, archive, API, and formal invariant test suites directly
make test

# 4. Generate and mechanically validate the 10-slide 16:9 PowerPoint pitch deck
make deck

# 5. Run the deterministic prose lint check across all documentation
make unslop
```

To verify server startup non-interactively in CI, run `./scripts/start_demo.sh --smoke-test`. Copy `.env.example` to `.env` when configuring custom ports or Google Cloud deployment variables.

## Visual product tour

### 1. Neutral channel directory and methodology controls (`/`)

Audited channels sort deterministically by link status and channel ID rather than return rankings, preventing survivorship leaderboards under SEBI Regulation 16A.

![TrueP&L landing directory and SEBI category filters](docs/screenshots/01_landing_channels.png)

### 2. Three-line `₹1,00,000` reality simulator and 5-badge scorecard (`/channels/tg_1987654321`)

`Nifty Jackpot King VIP` claims `₹1,35,065` (`+35.1%`), while an actual follower entering at `t + 60s` after NSE spread slippage and statutory charges finishes with `₹53,481` (`-46.5%`, `Max DD -52.2%`), and a passive `"Took Tip & Forgot"` holder finishes with `₹25,470` (`-74.5%`, `Max DD -74.5%`). The rupee waterfall (`-₹81,024` late entry & off-market price, `-₹559` brokerage & taxes, `-₹28,012` holding till `3:15 PM`) reconciles all three curves to `₹0.00` residual.

![Nifty Jackpot King VIP three-line rupee simulator and forensic scorecard](docs/screenshots/02_jackpot_audit_3line.png)

### 3. Cryptographic tamper-proof and statutory cost drawer

Clicking `Proof` on any settled trade opens the `Trade Receipt & Message Proof` drawer with before-and-after post mutation timestamps, the append-only SHA-256 event chain (`MESSAGE_CREATED`, `MESSAGE_EDITED`, `MESSAGE_DELETED`), the nightly RFC 6962 WORM Merkle inclusion proof, and line-item statutory transaction fees.

![Cryptographic tamper proof and statutory fee drawer](docs/screenshots/04_tamper_proof_drawer.png)

### 4. SEBI `15:45 IST` intraday embargo protection (`/channels/tg_1770043210`)

While eval clock sits at `11:30 AM` (`11:30 IST`), open same-day option strikes, entry levels, targets, stop-losses, and live LTP values remain masked (`Live option call · Hidden till 3:45 PM`, `[REDACTED STRIKE]` on API responses), unlocking automatically after `3:45 PM` (`4:00 PM` post-market view: `₹1,00,260` Claimed / `₹1,01,045` Actual `60s` / `₹98,191` `3:15 PM`).

![SEBI 15:45 IST intraday strike embargo redaction](docs/screenshots/05a_qib_embargo_1130.png)

### 5. `@TruePnLBot` 5-second forward-a-tip verifier (`/tip-check`)

Retail users test single forwarded Telegram tips at `/tip-check` (with `/bot-check` redirecting automatically to `/tip-check`) without logging in, including real Indian corpus presets covering paywalled `"SL - PIAD"` calls, prohibited WhatsApp account-handling pitches, and `HEROMOTORS` coordinated bulk-sell notifications.

![TruePnLBot 5-second forward-a-tip verifier](docs/screenshots/07_bot_check_verdicts.png)

### 6. Mobile-first `390px` ergonomics and Core Web Vitals

Every audit card, entry-delay toggle, risk check tile, and ledger row reflows cleanly on a `390x844` mobile screen with zero horizontal overflow and `60/60` verified interactive controls meeting `>= 48x48px` tap targets.

<img src="docs/screenshots/08_mobile_390px_audit.png" alt="Mobile 390px audit view" width="390" />

## System architecture

![TrueP&L System Architecture](docs/screenshots/00_architecture_diagram.png)

```mermaid
flowchart LR
    subgraph Ingestion["Telegram-Only Ingestion"]
        BOT["@TruePnLBot Webhook\n5s Forward-a-Tip (No Login)"]
        QR["QR-Scoped MTProto Bridge\nSocket Zero-DM Firewall + 16-Shard Lease"]
    end

    subgraph Archive["Append-Only Event Log & WORM"]
        LOG[("Cloud Firestore Native\nchannels/{id}/message_events\nSHA-256 Hash Chain")]
        WORM[("Cloud Storage Locked Bucket\n00:05 IST RFC 6962 Merkle Root")]
    end

    subgraph Intelligence["Scam Shield & Parser"]
        S0["Stage 0 Deterministic Shield\nAPK, @valid UPI, INH Bio, Forward Gate"]
        S1["Stage 1 Vertex AI asia-south1\nGemini 2.5 Flash + Pro (XML Guarded)"]
        S2["Stage 2 Python Signal FSM\nMissing-Expiry Quarantine + 15s Lock"]
    end

    subgraph Quant["3-Line Quant Engine & Read BFF"]
        QE["3-Line Paper-Trade Engine\nNSE/BSE 1m Bars + Apr 2026 STT + NCL Margin"]
        ROLL[("Compact Rollup (4,077 B)\nO(K) Cohort Slicer + 15:45 IST Embargo")]
        WEB["Next.js 15 Audit UI\n3-Line Waterfall + Proof Drawer"]
    end

    BOT --> S0
    QR --> LOG
    LOG --> WORM
    LOG --> S0 --> S1 --> S2 --> QE --> ROLL --> WEB
```

## Google AI and Cloud stack (`asia-south1` Mumbai)

| Layer | Google AI or Cloud technology | Role in TrueP&L |
| :--- | :--- | :--- |
| Multi-agent engineering | Google Antigravity | Wave-isolated contract, parser, quant, archive, API, frontend, and formal verification build |
| Hinglish & Devanagari LLM | Vertex AI `gemini-2.5-flash` (`97%`) & `gemini-2.5-pro` (`3%`) in `asia-south1` | Zero-training (`temperature=0.0`) structured extraction of noisy Hinglish Telegram calls wrapped in XML prompt-injection guards |
| Stateless web & API | Cloud Run Services (`truepnl-web`, `truepnl-api`) | Next.js frontend and FastAPI BFF enforcing `15:45 IST` SEBI embargo redaction and `O(K)` cohort reads |
| Persistent MTProto ingestion | Cloud Run Worker Pool (`truepnl-ingestor-pool`) | Non-HTTP background Telegram MTProto listeners over Cloud NAT static IPv4 and two-hop Indian ISP SOCKS5 egress |
| Scheduled IST market lifecycle | Cloud Run Job (`truepnl-reconciler`) + Cloud Scheduler | Executes `09:14`, `15:00`, `15:15`, `15:29`, `15:31`, and `00:05` `Asia/Kolkata` cron checkpoints |
| Tamper-evident database | Cloud Firestore Native (`asia-south1`) | Append-only `message_events` SHA-256 chain (`allow update, delete: if false`) and single-read channel rollups |
| 5-year cryptographic anchor | Cloud Storage Bucket Lock (`gs://truepnl-worm-anchors-prod`) | Nightly `00:05 IST` cross-channel RFC 6962 WORM Merkle root retention |
| DPDP key management & secrets | Cloud KMS (`session-kek`, 90-day rotation) + Secret Manager | AES-256-GCM envelope encryption for user MTProto sessions with 1-click DEK cryptographic erasure on unlink |

## Verified runtime benchmarks

Measured automatically via `make verify` (`apps/web/e2e/artifacts/verification_summary.json`):

- **Audit BFF latency (`50` sequential `/api/v1/channels/{id}/audit` requests):** `p50 = 4.90 ms`, `p95 = 10.64 ms`, `max = 14.16 ms` (against `120 ms` `p95` budget), `0` errors.
- **`@TruePnLBot` spot-check latency (`20` sequential requests):** `p50 = 2.89 ms`, `p95 = 5.24 ms` (against `5,000 ms` `p95` budget), `0` errors.
- **Single-read rollup payload size:** `4,077 bytes` serialized for `tg_1987654321` (`33.2%` of `12,288`-byte budget).
- **Mobile Core Web Vitals (`390x844` viewport):** `LCP = 188 ms`, `CLS = 0`, `INP = 24 ms`, `scrollWidth = 390 px`, `60/60` buttons `>= 48x48 px`.

## Cloud Run `asia-south1` deployment

Production infrastructure enforces DPDP data residency in Mumbai (`REGION=asia-south1`), custom `archiveWriter` IAM roles lacking `datastore.entities.update` and `datastore.entities.delete`, Cloud KMS `session-kek` bindings, and six `Asia/Kolkata` Cloud Scheduler jobs:

```bash
export PROJECT_ID="your-gcp-project-id"
export REGION="asia-south1"
export IMAGE_TAG="v1"
./infra/cloudrun/deploy_asia_south1.sh
```

## Monorepo layout

- `packages/contracts/`: Frozen Pydantic v2 (`truepnl_contracts`), JSON Schema, and TypeScript/Zod (`@truepnl/contracts`) contracts plus deterministic 90-day NSE/BSE seeds.
- `packages/parser_fsm/`: Stage 0 scam shield, Vertex AI Gemini 2.5 intent extractor, and deterministic Python signal state machine (`truepnl_parser`).
- `packages/quant_engine/`: 3-line paper-trade simulator, April 2026 statutory fee schedules, NCL physical-delivery margin guards, and `O(K)` cohort slicer (`truepnl_quant`).
- `packages/telegram_archive/`: Socket-layer Zero-DM firewall, SHA-256 append-only SQLite/Firestore stores, RFC 6962 Merkle proofs, and QR auth state machine (`truepnl_telegram`).
- `services/api/`: FastAPI read/write BFF and SEBI `15:45 IST` embargo guard (`truepnl_api`).
- `apps/web/`: Next.js 15 + React 19 + Tailwind CSS 3.4 audit interface, Vitest component tests, and Playwright E2E harness.
- `infra/`: Cloud Firestore security rules, custom IAM roles, multi-stage Dockerfiles, and `asia-south1` Cloud Run manifests.
- `tests/formal/`: Mutation-tested formal invariants covering rupee conservation, hash-chain tamper detection, embargo redaction, and Zero-DM filtering.

## Open-source license

Released under the Apache License 2.0. See `LICENSE` in the repository root for full terms.

## Statutory and regulatory disclosure

Simulated paper-trade audit of historical messaging claims using standardized NSE/BSE lot sizes, brokerage, STT, and slippage rules. TrueP&L is an independent consumer fraud-detection software utility, NOT a SEBI-registered Research Analyst (INH), Investment Adviser (INA), or SEBI-recognized Past Risk and Return Verification Agency (PaRRVA). Nothing on this platform constitutes investment advice or a recommendation to buy, sell, or follow any channel.
