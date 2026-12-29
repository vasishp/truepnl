# Architectural decisions, trade-offs, and monthly cost budget

This document records the core engineering choices, rejected alternatives, and Google Cloud monthly cost ceiling for TrueP&L.

## 1. Build type choice: web application with Gemini structured extraction

- **Chosen shape:** Stateless Next.js 15 and FastAPI web application on Google Cloud Run paired with Vertex AI Gemini 2.5 structured JSON extraction and a deterministic Python paper-trade state machine.
- **Rejected alternative:** Autonomous multi-step Agent Development Kit agent executing live brokerage orders or posting public social alerts.
- **Why:** Financial audit math, NSE and BSE candle fills, April 2026 `0.15%` option STT, and SEBI `15:45 IST` embargo redaction must be deterministic and reproducible to the paisa. Gemini parses messy Hinglish and Devanagari Telegram text into strict Pydantic schemas at `temperature=0.0`, while pure Python owns every timestamp, price lookup, fee calculation, and state transition.

## 2. Hybrid 3-stage parser vs. pure LLM parsing

- **Chosen shape:** Stage 0 deterministic regex shield (`INR 0` LLM cost) followed by `gemini-2.5-flash` (`97%` of calls, `thinking_budget=0`) and `gemini-2.5-pro` (`3%` ambiguous orphan replies, `thinking_budget=256`), wrapped in `<untrusted_telegram_message>` XML delimiters.
- **Trade-off:** Maintaining Stage 0 regex patterns adds deterministic code, while cutting Gemini token spend by roughly `45%` on chatter, forwards, and spam links and blocking prompt-injection strings before model invocation.

## 3. Append-only Cloud Firestore Native vs. Cloud SQL

- **Chosen shape:** Cloud Firestore Native in `asia-south1` Mumbai with `allow update, delete: if false`, a custom `archiveWriter` IAM role stripped of update and delete permissions, SHA-256 event hash chaining, and `4,077`-byte precomputed channel rollups.
- **Rejected alternative:** Always-on Cloud SQL PostgreSQL instance.
- **Why:** Cloud SQL incurs hourly instance charges that exceed a `$5` monthly budget cap, whereas Firestore scales to zero cost under free-tier read and write quotas (`50,000` reads and `20,000` writes per day) and serves single-document channel audits in `p95 = 10.64 ms`.

## 4. Telegram privacy boundary and DPDP erasure

- **Chosen shape:** Zero-login `@TruePnLBot` single-tip webhook (`/tip-check`) for instant checks, plus an opt-in QR bridge with a socket-layer Zero-DM firewall that drops `peerUser` and `peerChat` packets before deserialization and encrypts per-user session keys via Cloud KMS envelope encryption.
- **Trade-off:** Requires explicit user channel selection rather than bulk account scraping, guaranteeing personal chats are never stored and enabling 1-click cryptographic key destruction (`auth.logOut` plus AES-256-GCM DEK shred).

## 5. Monthly Google Cloud cost estimate (`<= $5.00 USD` cap)

| Google Cloud service (`asia-south1`) | Configuration | Estimated monthly usage (sprint & judge traffic) | Estimated monthly cost (USD) |
| :--- | :--- | :--- | :--- |
| Cloud Run (`truepnl` web + API) | `min-instances=0`, `1 vCPU`, `512 MiB`, scales to zero when idle | `~25,000` requests within Cloud Run free tier (`2M` req/mo, `180k` vCPU-sec) | `$0.00` to `$0.40` |
| Vertex AI Gemini API (`asia-south1`) | Stage 0 pre-filter + `97%` `gemini-2.5-flash` + `3%` `gemini-2.5-pro` | `10,000` parsed Telegram posts (`~3.5M` input tokens, `~0.8M` output tokens) | `$0.85` to `$1.45` |
| Cloud Firestore Native (`asia-south1`) | Single-read `4 KB` rollups + append-only `message_events` | `< 15,000` reads/day and `< 5,000` writes/day (inside free tier) | `$0.00` |
| Cloud Storage + KMS + Artifact Registry | Daily Merkle root JSON objects, `1` KMS key version, container image layers | `< 1.5 GB` storage + `1` active KMS key version | `$0.16` to `$0.35` |
| Cloud Billing Budget Alerts | Threshold notifications at `50%` (`$2.50`), `90%` (`$4.50`), and `100%` (`$5.00`) | Automated email alerts via `infra/setup.sh` | `$0.00` |
| **Total estimated monthly run rate** | **Scale-to-zero architecture** | **Fits comfortably inside `$5.00 / month` hard cap** | **`$1.01` to `$2.20 / month`** |
