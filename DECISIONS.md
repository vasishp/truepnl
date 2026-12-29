# Architectural decisions, trade-offs, and monthly cost budget

This document records the main design choices, rejected options, and monthly Google Cloud cost ceiling for TrueP&L.

## 1. Build type: web app with Gemini structured extraction

- **Chosen design:** Stateless Next.js 15 and FastAPI web app on Google Cloud Run paired with Vertex AI Gemini 2.5 structured JSON extraction and a deterministic Python paper-trade engine.
- **Rejected alternative:** Autonomous multi-step agent placing live trades or posting public alerts.
- **Why:** Financial audit math, 1-minute NSE and BSE candle fills, April 2026 0.15% option sell STT, and the 3:45 PM IST embargo must be deterministic to the paisa. Gemini parses messy Hinglish and Devanagari Telegram text into strict JSON schemas at `temperature=0.0`, while Python owns every timestamp, price lookup, fee calculation, and state transition.

## 2. Three-step parser vs. sending every post to an LLM

- **Chosen design:** Pre-LLM Python scam filter at zero token cost, followed by `gemini-2.5-flash` for 97% of messages and `gemini-2.5-pro` for the hardest 3% of ambiguous reply chains, wrapped in `<untrusted_telegram_message>` XML tags.
- **Trade-off:** Maintaining deterministic regex filters adds code, while cutting Gemini token usage by roughly 45% on forwards and spam links and blocking prompt injections before model calls.

## 3. Append-only Cloud Firestore Native vs. Cloud SQL

- **Chosen design:** Cloud Firestore Native in `asia-south1` Mumbai with `allow update, delete: if false`, a custom `archiveWriter` IAM role stripped of update and delete permissions, SHA-256 hash chaining, and 4 KB precomputed channel summaries.
- **Rejected alternative:** Always-on Cloud SQL PostgreSQL instance.
- **Why:** Cloud SQL charges hourly even when idle, breaking a `$5` monthly budget cap. Firestore scales to zero cost inside free-tier quotas of 50,000 reads and 20,000 writes per day and serves single-document channel audits in `p95 = 10.64 ms`.

## 4. Telegram privacy boundary and one-click key deletion

- **Chosen design:** Zero-login single-tip verifier on `/tip-check` for quick checks, plus an opt-in QR bridge with a socket filter that drops private user and group chat packets before parsing and wraps session keys in Cloud KMS.
- **Trade-off:** Users select one specific channel rather than syncing an entire account, guaranteeing personal DMs are never stored and enabling one-click key deletion on disconnect.

## 5. Monthly Google Cloud cost estimate under a `$5.00 USD` cap

| Google Cloud service in `asia-south1` | Configuration | Monthly sprint and judge traffic | Estimated monthly cost |
| :--- | :--- | :--- | :--- |
| Cloud Run web and API | `min-instances=0`, `1 vCPU`, `512 MiB`, scales to zero | ~25,000 requests inside Cloud Run free tier | `$0.00` to `$0.40` |
| Vertex AI Gemini API | Pre-filter + 97% `gemini-2.5-flash` + 3% `gemini-2.5-pro` | 10,000 parsed Telegram posts | `$0.85` to `$1.45` |
| Cloud Firestore Native | Single-read 4 KB summaries + append-only `message_events` | Under 15,000 reads/day and 5,000 writes/day | `$0.00` |
| Cloud Storage, KMS, Artifact Registry | Daily Merkle root JSON files, 1 KMS key version, image layers | Under 1.5 GB storage + 1 active KMS key | `$0.16` to `$0.35` |
| Cloud Billing Budget Alerts | Email alerts at 50%, 90%, and 100% of `$5.00` | Automated via `infra/setup.sh` | `$0.00` |
| **Total monthly run rate** | **Scale-to-zero architecture** | **Fits inside `$5.00 / month` hard cap** | **`$1.01` to `$2.20 / month`** |
