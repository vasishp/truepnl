# TrueP&L MVP dependency-ordered task DAG and execution prompts

**Companion architecture and UX specification:** [IMPLEMENTATION_SPEC.md](file:///Users/vasishp/Desktop/Buildathon/plan/IMPLEMENTATION_SPEC.md).  
**Mechanical validator:** [verify_blueprint.py](file:///Users/vasishp/Desktop/Buildathon/plan/scripts/verify_blueprint.py).

---

## 1. Execution wave topology and global ownership isolation

Every task across Waves 0, 1, 2, and 3 holds globally disjoint `owned_paths`. No two workers in the same wave or across sequential waves ever write to the same file or directory subtree, preventing cross-wave overwrite regressions such as `next build` mutating `tsconfig.json`. Wave `N + 1` starts only after the Implementation Captain verifies all Wave `N` exit commands and logs `CAPTAIN_WAVE_GO` in `IMPLEMENTATION_LEDGER.md`.

```mermaid
flowchart TD
    W0["Wave 0: W0-CONTRACTS\nFrozen Schemas, 4 Seed Channels, Python 3.12 .venv, npm/Tailwind/Playwright & Tokens"]
    W1Q["Wave 1: W1-QUANT\npackages/quant_engine/**"]
    W1P["Wave 1: W1-PARSER\npackages/parser_fsm/**"]
    W1T["Wave 1: W1-TELEGRAM\npackages/telegram_archive/**"]
    W1U["Wave 1: W1-UI-COMPONENTS\napps/web/src/components/** & lib/**"]
    W1I["Wave 1: W1-INFRA\ninfra/**"]
    W2A["Wave 2: W2-API-BFF\nservices/api/**"]
    W2W["Wave 2: W2-WEB-APP\napps/web/src/app/**, public/**, next.config.mjs"]
    W3V["Wave 3: W3-VERIFY\napps/web/playwright.config.ts, apps/web/e2e/**, tests/formal/**, verify-truepnl"]

    W0 --> W1Q
    W0 --> W1P
    W0 --> W1T
    W0 --> W1U
    W0 --> W1I

    W1Q --> W2A
    W1P --> W2A
    W1T --> W2A
    W1I --> W2A

    W1U --> W2W
    W0 --> W2W

    W2A --> W3V
    W2W --> W3V
```

| Wave | Task ID | Role | Depends on | Globally exclusive `owned_paths` |
| :---: | :--- | :--- | :--- | :--- |
| `0` | `W0-CONTRACTS` | Contract, Seed & Design Token Lead | `[]` | `.gitignore`, `pyproject.toml`, `packages/contracts/**`, `apps/web/package.json`, `apps/web/package-lock.json`, `apps/web/tsconfig.json`, `apps/web/next-env.d.ts`, `apps/web/tailwind.config.ts`, `apps/web/vitest.config.ts`, `apps/web/postcss.config.mjs`, `apps/web/tokens/**` |
| `1` | `W1-QUANT` | Quant & 3-Line Rupee Engine Engineer | `["W0-CONTRACTS"]` | `packages/quant_engine/**` |
| `1` | `W1-PARSER` | Scam Shield, Gemini Text Parser & FSM Engineer | `["W0-CONTRACTS"]` | `packages/parser_fsm/**` |
| `1` | `W1-TELEGRAM` | Telegram Bot, QR Scoped Bridge & Hash-Chain Engineer | `["W0-CONTRACTS"]` | `packages/telegram_archive/**` |
| `1` | `W1-UI-COMPONENTS` | Frontend Component & Statechart Engineer | `["W0-CONTRACTS"]` | `apps/web/src/components/**`, `apps/web/src/lib/**` |
| `1` | `W1-INFRA` | Cloud Run `asia-south1`, Docker & Firestore Rules Engineer | `["W0-CONTRACTS"]` | `infra/**` |
| `2` | `W2-API-BFF` | FastAPI Read/Write BFF & Embargo Orchestrator | `["W0-CONTRACTS", "W1-QUANT", "W1-PARSER", "W1-TELEGRAM", "W1-INFRA"]` | `services/api/**` |
| `2` | `W2-WEB-APP` | Next.js App Router, Live Wiring & Accessibility Engineer | `["W0-CONTRACTS", "W1-UI-COMPONENTS"]` | `apps/web/src/app/**`, `apps/web/public/**`, `apps/web/next.config.mjs` |
| `3` | `W3-VERIFY` | End-to-End Verification & Formal Mutation Gate Engineer | `["W2-API-BFF", "W2-WEB-APP"]` | `apps/web/playwright.config.ts`, `apps/web/e2e/**`, `tests/formal/**`, `.agents/skills/verify-truepnl/**` |

---

## 2. Wave 0 task specification (sequential foundation gate)

### Task `W0-CONTRACTS`: Frozen contracts, 90-day Indian Telegram seeds, toolchain bootstrap, and design tokens

```yaml
task_id: "W0-CONTRACTS"
wave: 0
role: "Contract, Seed & Design Token Lead"
depends_on: []
assigned_skills:
  - "architect"
  - "typescript-best-practices"
  - "google-ux-design"
  - "no-prose"
  - "tdd"
  - "unslop"
owned_paths:
  - ".gitignore"
  - "pyproject.toml"
  - "packages/contracts/**"
  - "apps/web/package.json"
  - "apps/web/package-lock.json"
  - "apps/web/tsconfig.json"
  - "apps/web/next-env.d.ts"
  - "apps/web/tailwind.config.ts"
  - "apps/web/vitest.config.ts"
  - "apps/web/postcss.config.mjs"
  - "apps/web/tokens/**"
read_only_inputs:
  - "plan/IMPLEMENTATION_SPEC.md"
  - "research/00_CAPTAIN_MASTER_SYNTHESIS.md"
  - "research/02_telegram_ingestion_and_tos.md"
  - "research/03_market_data_and_quant_engine.md"
  - "research/04_gemini_parser_and_scam_defense.md"
  - "research/05_cloud_firestore_and_sebi_legal.md"
verification_command: ".venv/bin/pytest packages/contracts/tests -q && npm --prefix apps/web run typecheck && npm --prefix apps/web run test:contracts"
```

```markdown
You are **Worker `W0-CONTRACTS` (`Contract, Seed & Design Token Lead`)** executing Wave 0 for TrueP&L MVP.

### 1. Required Skills (Read First, Load No Others)
Read `/Users/vasishp/Desktop/Buildathon/.agents/skills/{architect,typescript-best-practices,google-ux-design,no-prose,tdd,unslop}/SKILL.md` and `/Users/vasishp/Desktop/Buildathon/plan/IMPLEMENTATION_SPEC.md`.

### 2. Strict File Ownership Boundary
Write ONLY inside:
- `.gitignore` and `pyproject.toml` (plus creating `/opt/homebrew/bin/python3.12 -m venv .venv`)
- `packages/contracts/**`
- `apps/web/{package.json,package-lock.json,tsconfig.json,next-env.d.ts,tailwind.config.ts,vitest.config.ts,postcss.config.mjs}`
- `apps/web/tokens/**`
Never edit `research/**`, `plan/**`, or any downstream `packages/{quant_engine,parser_fsm,telegram_archive}/**`, `services/**`, or `apps/web/src/**`.

### 3. Deliverables
1. **Git Ignore & Python 3.12 Virtualenv (`.gitignore`, `pyproject.toml`)**:
   - Create `.gitignore` covering `.venv/`, `**/node_modules/`, `apps/web/.next/`, `apps/web/out/`, `*.tsbuildinfo`, `**/__pycache__/`, `.pytest_cache/`, `apps/web/e2e/artifacts/`, `apps/web/playwright-report/`, `apps/web/test-results/`, and `*.sqlite*`.
   - Create `.venv` via `/opt/homebrew/bin/python3.12 -m venv .venv` and install `pydantic>=2.7`, `fastapi>=0.111`, `uvicorn>=0.30`, `httpx>=0.27`, `cryptography>=42.0`, `telethon>=1.36`, `google-genai`, `pytest>=8.0`, and `pytest-asyncio>=0.23`.
2. **Canonical Python & TypeScript Contracts (`packages/contracts/py/truepnl_contracts/__init__.py` and `packages/contracts/ts/index.ts`)**:
   - Implement every branded ID (`ChannelId`, `EventId`, `SignalId`, `TradeId`), enum (`IngestionTier`, `VerificationTier`, `WindowKey`, `ReactionLagSec`, `DangerBadgeCode`, `ExecutionStatus`, `SebiStatus`), `STATUTORY_DISCLAIMER_TEXT`, `BNS356_FORBIDDEN_PATTERNS`, `six_hour_slot = observed_utc_sec // 21600`, and every REST/seed/ledger interface in `plan/IMPLEMENTATION_SPEC.md` Section 2.3 (`StatutoryCostBreakdown`, `RupeeSimulator100k`, `ThreeLineSeriesPoint`, `ForensicScorecard5Badges`, `UnparsedMediaTelemetry`, `ChannelSummaryCard`, `AuditedTradeRow`, `ChannelAuditApiResponse`, `ArchivedEventProofItem`, `TradeTamperAndCostProof`, `BotForwardCheckRequest`, `BotQuickCheckResponse`, `SanitizedChannelOption`, `QrSessionStatusResponse`, `MarketBar`, `SebiRegistryEntry`, `SeedChannelBundle`, `TradeLedgerRecord`).
   - Export JSON Schemas in `packages/contracts/schemas/` and add parity tests in `packages/contracts/tests/` and `packages/contracts/ts/__tests__/` proving Python Pydantic v2 JSON validates cleanly through TypeScript Zod schemas with zero `any` or `as` casts.
3. **Four Deterministic Indian Telegram Seed Bundles (`packages/contracts/seeds/`)**:
   - Author complete raw event, bio, SEBI registry, and 1m/1s NSE/BSE candle fixtures (with settled trades `<= 2026-04-03` and active embargo trade on `2026-04-06` relative to `TRUEPNL_LOCAL_REF_CLOCK_IST = "2026-04-06T11:30:00+05:30"`) satisfying all Section 1 relational invariants for `tg_1987654321`, `tg_1845120987`, `tg_1770043210`, and `tg_1600000001`.
4. **Frontend Toolchain, Alias Resolution & WCAG AA Tokens (`apps/web/*`)**:
   - Pin `next@^15`, `react@^19`, `react-dom@^19`, `typescript@^5.6`, `tailwindcss@^3.4`, `postcss@^8.4`, `autoprefixer@^10.4`, `zod@^3.23`, `lucide-react`, `vitest`, `@vitejs/plugin-react`, `@testing-library/react`, `jsdom`, and `@playwright/test` via `npm --prefix apps/web install`, and run `npx --prefix apps/web playwright install chromium`.
   - Freeze exact `apps/web/package.json` `scripts`: `"dev": "next dev -p 3000"`, `"build": "next build"`, `"start": "next start -p 3000"`, `"typecheck": "tsc --noEmit"`, `"test:contracts": "vitest run ../../packages/contracts/ts"`, `"test:components": "vitest run src --passWithNoTests"`, `"test": "vitest run ../../packages/contracts/ts src"`, `"test:e2e": "playwright test -c playwright.config.ts"`.
   - Configure `apps/web/tsconfig.json` with `"strict": true`, `"noUncheckedIndexedAccess": true`, `"incremental": false`, `"plugins": [{ "name": "next" }]`, `"include": ["next-env.d.ts", "src/**/*.ts", "src/**/*.tsx", "tokens/**/*.ts", "e2e/**/*.ts", "../../packages/contracts/ts/**/*.ts", ".next/types/**/*.ts"]`, and `"paths": { "@/*": ["./src/*"], "@truepnl/contracts": ["../../packages/contracts/ts/index.ts"], "zod": ["./node_modules/zod"] }`, plus pre-created `apps/web/next-env.d.ts`, `apps/web/tailwind.config.ts` (`content: ["./src/**/*.{ts,tsx}", "./tokens/**/*.{ts,css}"]`), and matching `resolve.alias` in `apps/web/vitest.config.ts` so `next build` in Wave 2 mutates zero files owned by Wave 0.
   - Define `apps/web/tokens/tokens.css` and `apps/web/tokens/ui-states.ts` covering all 6 UI states (`loading`, `empty`, `populated`, `stale_or_embargoed`, `disputed_or_partial`, `error`).

### 4. Mechanical Exit Gate (Must Pass Before Reporting)
Run:
`.venv/bin/pytest packages/contracts/tests -q && npm --prefix apps/web run typecheck && npm --prefix apps/web run test:contracts`
Send exact test counts, schema list, and `TASK_STATUS: W0_CONTRACTS_GO` to the Implementation Captain via `send_message`.
```

---

## 3. Wave 1 parallel task specifications (5 strictly disjoint workers)

### Task `W1-QUANT`: 3-line reality engine, `₹1,00,000` simulator, NCL physical delivery trap, and window slicer

```yaml
task_id: "W1-QUANT"
wave: 1
role: "Quant & 3-Line Rupee Engine Engineer"
depends_on:
  - "W0-CONTRACTS"
assigned_skills:
  - "pstack-principles"
  - "tdd"
  - "create-formal-verification-skill"
  - "benchmark-checklist"
  - "unslop"
owned_paths:
  - "packages/quant_engine/**"
read_only_inputs:
  - "pyproject.toml"
  - "packages/contracts/**"
  - "plan/IMPLEMENTATION_SPEC.md"
  - "research/03_market_data_and_quant_engine.md"
  - "research/scripts/verify_quant_engine.py"
verification_command: "PYTHONPATH=packages/contracts/py:packages/quant_engine .venv/bin/pytest packages/quant_engine/tests -q"
```

```markdown
You are **Worker `W1-QUANT` (`Quant & 3-Line Rupee Engine Engineer`)** executing Wave 1 for TrueP&L MVP.

### 1. Required Skills (Read First, Load No Others)
Read `/Users/vasishp/Desktop/Buildathon/.agents/skills/{pstack-principles,tdd,create-formal-verification-skill,benchmark-checklist,unslop}/SKILL.md`, `plan/IMPLEMENTATION_SPEC.md`, and `research/03_market_data_and_quant_engine.md`.

### 2. Strict File Ownership Boundary
Write ONLY inside `packages/quant_engine/**` using flat package layout `packages/quant_engine/truepnl_quant/__init__.py`. Import shared types from `truepnl_contracts`. Never modify `packages/contracts/**` or any sibling package.

### 3. Deliverables (`packages/quant_engine/truepnl_quant/`)
1. **`cost_engine.py`:** Date-versioned `StatutoryCostEngine` implementing pre-April 2026 (`0.10%` opt STT) and Finance Act April 1, 2026+ (`0.15%` opt sell/exercise STT, `0.05%` fut STT), NSE+IPFT (`0.03553%` options), BSE `SENSEX` (`0.0325%`), SEBI turnover (`0.0001%`), stamp duty, `INR 20`/order flat brokerage, `INR 50 + 18% GST` (`INR 59`) RMS square-off fee, and `18%` GST.
2. **`market_provider.py`:** `MarketCandleProvider` protocol with `SeededFixtureCandleProvider` (deterministic local mode reading `packages/contracts/seeds/`) and `UpstoxBreezeLiveProvider` adapter (`GET /v2/expired-instruments/*` + Breeze `1second` tie-breaker).
3. **`execution_engine.py`:** Production 3-Line Simulator (`Line 1: Tipster Claimed t+0`, `Line 2: Realistic Follower` precomputing `delta_lag in {30, 60, 180}`, `Line 3: "Took Tip & Forgot"` holding passively from `t+60s` fill to `15:15 IST` intraday/RMS square-off or `15:29 IST` Tuesday/Thursday expiry) plus all Options Danger Guards (`STOCK_OPTION_PHYSICAL_DELIVERY_TRAP` with NCL `E-4..E-0` margin schedule, `BTST_GAP_THROUGH_SL` at `09:15 IST`, `AVERAGING_DOWN_NO_SL`, `OTM_EXPIRY_WIPEOUT` at `INR 0.05`, `HERO_ZERO_LOTTERY`, `UNEXECUTABLE_MISSING_EXPIRY`), `ILLIQUID_STRIKE_REJECTED`, `ILLIQUID_FRONT_RUN_RISK` (`2x` slip), `SAFE_RISKY_FORK_50_50`, and `FakePriceAudit`.
4. **`window_slicer.py`:** Fixed-Slot `C_0 = INR 1,00,000` (`5 x INR 20,000`), auto-expanding `C_denom(W)` on concurrency spam, `7d`/`30d`/`90d`/`Q1`/`Q2`/`last_100_trades`/`since_joined` slicing, `exclude_no_sl` filter (recomputing `RupeeSimulator100k` and `series` for `selected_lag_sec in {30, 60, 180}` while keeping `ForensicScorecard5Badges` unfiltered), and peak-relative `MaxDrawdownPct(W)`.
5. **TDD & Formal Conservation Tests (`packages/quant_engine/tests/`):** Cover all 12 adversarial scenarios from `research/scripts/verify_quant_engine.py` plus Invariant 1 (`reconciliation_residual_inr <= 0.02` across `{30, 60, 180}` and `exclude_no_sl in {False, True}`) and Invariant 2 (`0.00` pre-join carry contamination), including negative mutation checks.

### 4. Mechanical Exit Gate
Run:
`PYTHONPATH=packages/contracts/py:packages/quant_engine .venv/bin/pytest packages/quant_engine/tests -q`
Report exact test results and `TASK_STATUS: W1_QUANT_GO` to the Implementation Captain via `send_message`.
```

---

### Task `W1-PARSER`: Stage 0 bio/paywall/`@valid`-UPI/media-rate shield, Gemini 2.5 text adapter, and trade FSM

```yaml
task_id: "W1-PARSER"
wave: 1
role: "Scam Shield, Gemini Text Parser & FSM Engineer"
depends_on:
  - "W0-CONTRACTS"
assigned_skills:
  - "gemini-api-dev"
  - "statechart"
  - "pstack-principles"
  - "tdd"
  - "unslop"
owned_paths:
  - "packages/parser_fsm/**"
read_only_inputs:
  - "pyproject.toml"
  - "packages/contracts/**"
  - "plan/IMPLEMENTATION_SPEC.md"
  - "research/04_gemini_parser_and_scam_defense.md"
  - "research/scripts/verify_parser_fsm.py"
verification_command: "PYTHONPATH=packages/contracts/py:packages/parser_fsm .venv/bin/pytest packages/parser_fsm/tests -q"
```

```markdown
You are **Worker `W1-PARSER` (`Scam Shield, Gemini Text Parser & FSM Engineer`)** executing Wave 1 for TrueP&L MVP.

### 1. Required Skills (Read First, Load No Others)
Read `/Users/vasishp/Desktop/Buildathon/.agents/skills/{gemini-api-dev,statechart,pstack-principles,tdd,unslop}/SKILL.md`, `plan/IMPLEMENTATION_SPEC.md`, and `research/04_gemini_parser_and_scam_defense.md`.

### 2. Strict File Ownership Boundary
Write ONLY inside `packages/parser_fsm/**` using flat package layout `packages/parser_fsm/truepnl_parser/__init__.py`. Import shared schemas from `truepnl_contracts`. Never modify `packages/contracts/**` or any sibling package.

### 3. Deliverables (`packages/parser_fsm/truepnl_parser/`)
1. **`stage0_shield.py`:** Deterministic `$0` gatekeeper implementing:
   - XML `<untrusted_telegram_message>` escaping and prompt-injection detector (`FORBIDDEN_TOP_FIELDS`, tag-breakout check).
   - MVP `UnparsedMediaTracker`: counts `PHOTO`, `VOICE`, `VIDEO_NOTE`, `AUDIO`, `VIDEO`, `DOCUMENT` lacking executable text plus market-hours celebration `STICKER` posts (`"🚀"`, `"🎯"`, `"💰"`, `"🔥"`, `"🤑"`) during open trades (`unparsed_media_call_rate_pct`).
   - Message + `CHANNEL_BIO_UPDATED` (`0_CHANNEL_BIO_UPDATED_{six_hour_slot}_{bio_sha256_prefix12}`, `six_hour_slot = observed_utc_sec // 21600`) scanner detecting `.apk` links (`MALICIOUS_APK`), QIB/assured-return hooks, `cosmofeed.com`/`superprofile.bio`/`rigi.club`/`rpy.club`/`tagmango.com` (`VIP_PAYWALL_FUNNEL`), Demat referral links (`AFFILIATE_DEMAT_CHURN`), personal `@ybl`/`@okaxis`/`@oksbi`/`@paytm`/`@ibl` UPI handles while exempting SEBI `CIR/2025/86` `.ra@valid*`/`.ia@valid*` handles (`PRIVATE_UPI_COLLECTION`), and `IN[HA]\d{9}` directory entity cross-checks (`SEBI_IMPERSONATION_MISMATCH`).
2. **`gemini_extractor.py`:** `IntentExtractor` protocol with `VertexGeminiTextExtractor` (`from google import genai`, `vertexai=True, location="asia-south1"` or Paid-Tier dev key, `gemini-2.5-flash` with `thinking_budget=0` and `2,200`-token cached Hinglish `system_instruction`, escalating `ambiguity_score > 0.70` collisions to `gemini-2.5-pro` with `thinking_budget=256`) plus `DeterministicFixtureExtractor` for `TRUEPNL_ENV=local`.
3. **`lifecycle_fsm.py`:** Pure Python deterministic `TradeLifecycleFSM` using the exact 3-literal `IngestionTier` and 5-literal `VerificationTier` from `truepnl_contracts`:
   - `DISQUALIFIED_FORWARDED_CALL` on `is_forwarded == True` across `TIER_A_PUBLIC_POOL` and `TIER_C_SCOPED_VIP_MTPROTO`, while permitting `TIER_B_BOT_FORWARD` (`BOT_FORWARD_SPOT_CHECK` / `BOT_FORWARD_UNATTESTED_ORIGIN`).
   - `UNEXECUTABLE_MISSING_EXPIRY` when an option tip omits explicit date/cycle tokens; `STALE_OR_FAKE_EXPIRY_CLAIM` on post-2024 `BANKNIFTY` weekly claims.
   - `15.0s` pre-fill typo grace vs `RETROACTIVE_EDIT_TAMPER`, `DELETED_SIGNAL_TAMPER` retention, `QUARANTINED_BACKFILL_EDIT` (`edit_date - date > 15s` on `HISTORICAL_BACKFILL_UNWITNESSED`), `50/50` Safe-vs-Risky fork, `ADD_AVERAGE_DOWN -> ADD_AVERAGE_LOT` (`AVERAGING_DOWN_NO_SL`), `FAKE_RUNNING_PRICE` mismatch, `DISPUTED_PARSE` hook, and the `15:00`/`15:15`/`15:29`/`15:45 IST` clock.
4. **TDD Suite (`packages/parser_fsm/tests/`):** Verify all 22 assertion threads from `research/scripts/verify_parser_fsm.py` plus XML prompt-injection rejection tests.

### 4. Mechanical Exit Gate
Run:
`PYTHONPATH=packages/contracts/py:packages/parser_fsm .venv/bin/pytest packages/parser_fsm/tests -q`
Report exact test results and `TASK_STATUS: W1_PARSER_GO` to the Implementation Captain via `send_message`.
```

---

### Task `W1-TELEGRAM`: `@TruePnLBot` handler, scoped QR MTProto bridge, Zero-DM firewall, and SHA-256 / Merkle archive

```yaml
task_id: "W1-TELEGRAM"
wave: 1
role: "Telegram Bot, QR Scoped Bridge & Hash-Chain Engineer"
depends_on:
  - "W0-CONTRACTS"
assigned_skills:
  - "firestore-append-only"
  - "statechart"
  - "pstack-principles"
  - "tdd"
  - "create-formal-verification-skill"
  - "unslop"
owned_paths:
  - "packages/telegram_archive/**"
read_only_inputs:
  - "pyproject.toml"
  - "packages/contracts/**"
  - "plan/IMPLEMENTATION_SPEC.md"
  - "research/02_telegram_ingestion_and_tos.md"
  - "research/05_cloud_firestore_and_sebi_legal.md"
  - "research/scripts/verify_hash_chain.py"
verification_command: "PYTHONPATH=packages/contracts/py:packages/telegram_archive .venv/bin/pytest packages/telegram_archive/tests -q"
```

```markdown
You are **Worker `W1-TELEGRAM` (`Telegram Bot, QR Scoped Bridge & Hash-Chain Engineer`)** executing Wave 1 for TrueP&L MVP.

### 1. Required Skills (Read First, Load No Others)
Read `/Users/vasishp/Desktop/Buildathon/.agents/skills/{firestore-append-only,statechart,pstack-principles,tdd,create-formal-verification-skill,unslop}/SKILL.md`, `plan/IMPLEMENTATION_SPEC.md`, `research/02_telegram_ingestion_and_tos.md`, and `research/05_cloud_firestore_and_sebi_legal.md`.

### 2. Strict File Ownership Boundary
Write ONLY inside `packages/telegram_archive/**` using flat package layout `packages/telegram_archive/truepnl_telegram/__init__.py`. Import shared schemas from `truepnl_contracts`. Never modify `packages/contracts/**` or any sibling package.

### 3. Deliverables (`packages/telegram_archive/truepnl_telegram/`)
1. **`normalizer.py` & `zero_dm_firewall.py`:**
   - Canonical `normalize_channel_id()` (`-1001987654321` -> `"tg_1987654321"`), deterministic `build_event_id()` (`1001_MESSAGE_CREATED_0`, `1002_MESSAGE_EDITED_1740027400`, `1002_MESSAGE_DELETED_0`, `0_AUDIT_GAP_DETECTED_1085`, `0_CHANNEL_BIO_UPDATED_{six_hour_slot}_{bio_sha256_prefix12}` with `six_hour_slot = observed_utc_sec // 21600`).
   - Socket-layer `ZeroDmFirewall` dropping `PeerUser` and `PeerChat` updates prior to deserialization, plus `pts` state machine (`in_order`, `duplicate_replay`, `gap_triggers_channel_diff`, `diff_too_long_emits_audit_gap`).
2. **`qr_coordinator.py` & `bot_webhook.py`:**
   - Sticky QR login statechart (`AWAITING_SCAN -> SCANNED_PICK_CHANNEL -> BOUND` with `EXPIRED`, `FLOOD_WAIT_ERROR`, and `quarantined_backfill_edits_count` matching `QrSessionStatusResponse`), `cryptography` AES-256-GCM envelope wrapper (`LocalTestKmsEnvelope` + `CloudKmsEnvelope`), `16`-shard `ShardLeaseManager` (`30s` heartbeat, `90s` TTL, `10s` drain cooldown), and atomic 4-step `unlink_and_erase()`. Supports live `Telethon` when `TELEGRAM_API_ID`/`TELEGRAM_API_HASH` are configured and deterministic simulated QR handshake in `TRUEPNL_ENV=local`.
   - `@TruePnLBot` `BotOriginParser` verifying `X-Telegram-Bot-Api-Secret-Token` and normalizing Bot API 7.0+ `MessageOriginChannel` vs `MessageOriginChat`/`MessageOriginHiddenUser` (`BOT_FORWARD_SPOT_CHECK` vs `BOT_FORWARD_UNATTESTED_ORIGIN`).
3. **`archive_store.py` & `merkle_worm.py`:**
   - `ArchiveStore` protocol with `SqliteAppendOnlyStore` (`TRUEPNL_SQLITE_PATH`) and `FirestoreNativeAppendOnlyStore` (`TRUEPNL_ENV=cloud`) implementing NFC canonical JSON SHA-256 chaining (including `forward_from_msg_id`, `is_forwarded`, `media_type`, `sticker_emoji`), RFC 6962 domain-separated (`0x00` leaf, `0x01` internal) Merkle root & `O(log C)` inclusion proofs, compact `<= 12,288`-byte 3-line rollup + segment tree storage, and `O(K)` 3-line `since_user_joined` carry isolation.
4. **TDD & Formal Tamper Suite (`packages/telegram_archive/tests/`):** Cover all tests from `research/scripts/verify_hash_chain.py` (Tests 1-7b, `<= 12,288` byte budget check, bio-scrub detection, duplicate 6h bio poll idempotency, Rogue Admin local chain rewrite caught by Merkle root, and Zero-DM Firewall dropping personal chats).

### 4. Mechanical Exit Gate
Run:
`PYTHONPATH=packages/contracts/py:packages/telegram_archive .venv/bin/pytest packages/telegram_archive/tests -q`
Report exact test results, serialized rollup byte size, and `TASK_STATUS: W1_TELEGRAM_GO` to the Implementation Captain via `send_message`.
```

---

### Task `W1-UI-COMPONENTS`: Accessible React 19 forensic components, 3-line chart, `₹1L` simulator, 5 badges, and Vitest suite

```yaml
task_id: "W1-UI-COMPONENTS"
wave: 1
role: "Frontend Component & Statechart Engineer"
depends_on:
  - "W0-CONTRACTS"
assigned_skills:
  - "google-ux-design"
  - "statechart"
  - "typescript-best-practices"
  - "tdd"
  - "unslop"
owned_paths:
  - "apps/web/src/components/**"
  - "apps/web/src/lib/**"
read_only_inputs:
  - "packages/contracts/ts/**"
  - "apps/web/tokens/**"
  - "apps/web/package.json"
  - "apps/web/tsconfig.json"
  - "apps/web/vitest.config.ts"
  - "plan/IMPLEMENTATION_SPEC.md"
  - "research/01_fraud_stats_and_competitors.md"
verification_command: "npm --prefix apps/web run typecheck && npm --prefix apps/web run test:components"
```

```markdown
You are **Worker `W1-UI-COMPONENTS` (`Frontend Component & Statechart Engineer`)** executing Wave 1 for TrueP&L MVP.

### 1. Required Skills (Read First, Load No Others)
Read `/Users/vasishp/Desktop/Buildathon/.agents/skills/{google-ux-design,statechart,typescript-best-practices,tdd,unslop}/SKILL.md`, `plan/IMPLEMENTATION_SPEC.md` (Sections 2.3 and 3), and `research/01_fraud_stats_and_competitors.md` (Section 5 BNS 356 UI Telemetry Table).

### 2. Strict File Ownership Boundary
Write ONLY inside `apps/web/src/components/**` and `apps/web/src/lib/**`. Import shared schemas and constants via `@truepnl/contracts`. Never edit `apps/web/package.json`, `apps/web/src/app/**`, or `packages/contracts/**`.

### 3. Deliverables
1. **`apps/web/src/lib/`:**
   - `formatters.ts`: Indian numbering formatters (`en-IN`, explicit `+₹` / `-₹` signs, `tabular-nums`, IST timestamp formatter).
   - `api-client.ts`: Zod-validated fetch client (`unknown` -> `ChannelSummaryCard[]`, `ChannelAuditApiResponse`, `TradeTamperAndCostProof`, `BotQuickCheckResponse`, `QrSessionStatusResponse`) using `NEXT_PUBLIC_API_BASE_URL` (default `http://127.0.0.1:8080`) with zero `any` or `as` casts and deterministic Flow 2 screen-state derivation (`empty`, `stale_or_embargoed`, `disputed_or_partial`, `populated`).
   - `bns356-copy.ts`: Objective telemetry copy generator verified against `BNS356_FORBIDDEN_PATTERNS` and exporting `STATUTORY_DISCLAIMER_TEXT` from `@truepnl/contracts`.
2. **`apps/web/src/components/` (All 6 UI states `loading`, `empty`, `populated`, `stale_or_embargoed`, `disputed_or_partial`, `error` covered, `>= 48x48px` tap targets, WCAG 2.1 AA non-color-only cues):**
   - `RupeeSimulatorHero.tsx`: `"What Your ₹1,00,000 Actually Became"` 3-card comparison (`claimed_ending_inr`, `selected_realistic_ending_inr`, `took_and_forgot_1515_ending_inr`) + 3-bar rupee drag waterfall + Window tabs (`7d`, `30d`, `90d`, `Q1`, `Q2`, `Per 100 Trades`, `Since You Joined`), accessible `joined_at` date/preset selector when `Since You Joined` is active, Reaction Lag pills (`30s`, `60s`, `3m`), and `Exclude No-SL` switch.
   - `ThreeLineRealityChart.tsx`: Responsive accessible SVG 3-line chart (dashed hollow-circle Line 1 Claimed, solid diamond Line 2 Realistic, shaded square Line 3 Took Tip & Forgot) + keyboard tooltip + `<table className="sr-only">`.
   - `ForensicScorecardGrid.tsx` & `AlertBanners.tsx`: All 5 Forensic Red-Flag Badges, `Unparsed Media Call Rate` banner, `SCAM_BAIT_ALERT` / non-`@valid` UPI banner, and `15:45 IST` SEBI Embargo banner.
   - `AuditedTradeLedger.tsx`: Desktop semantic table + `360px` mobile stacked cards rendering both `EMBARGOED_INTRADAY_TRADE` (masked strike) and `SETTLED_INSPECTABLE_TRADE` with plain-English Options Danger Badges.
   - `TamperProofDrawer.tsx`: Accessible focus-trapped drawer (`Escape` close, focus restore) showing pre-edit vs post-edit diff, deletion tombstone, `noforwards` mask notice, SHA-256 chain hashes, `StatutoryCostBreakdown`, and `DISPUTED_PARSE` submission form.
   - `TelegramQrLinkModal.tsx` & `BotQuickCheckPanel.tsx`: Exhaustive statechart components for Flow 4 (DPDP consent -> 30s QR -> channel picker -> `quarantined_backfill_edits_count` notice -> 1-click unlink) and Flow 5 (4 preset chips + `SETTLED_3LINE_VERDICT` vs `INTRADAY_EMBARGO_MASKED` vs `NON_SIGNAL_SCAM_OR_NOISE`).
3. **Vitest Component & Statechart Tests (`apps/web/src/components/__tests__/`):** Test every state transition (`loading`, `empty`, `populated`, `stale_or_embargoed`, `disputed_or_partial`, `error`), `Escape` drawer focus trap, `+₹`/`-₹` non-color labels, and `BNS356_FORBIDDEN_PATTERNS` compliance.

### 4. Mechanical Exit Gate
Run:
`npm --prefix apps/web run typecheck && npm --prefix apps/web run test:components`
Report exact test results and `TASK_STATUS: W1_UI_COMPONENTS_GO` to the Implementation Captain via `send_message`.
```

---

### Task `W1-INFRA`: Cloud Run `asia-south1` manifests, Dockerfiles, `firestore.rules`, and policy AST verifier

```yaml
task_id: "W1-INFRA"
wave: 1
role: "Cloud Run asia-south1, Docker & Firestore Rules Engineer"
depends_on:
  - "W0-CONTRACTS"
assigned_skills:
  - "cloud-run-basics"
  - "firestore-append-only"
  - "no-prose"
  - "principle-build-the-lever"
  - "unslop"
owned_paths:
  - "infra/**"
read_only_inputs:
  - "pyproject.toml"
  - "packages/contracts/**"
  - "apps/web/package.json"
  - "plan/IMPLEMENTATION_SPEC.md"
  - "research/05_cloud_firestore_and_sebi_legal.md"
verification_command: ".venv/bin/pytest infra/tests -q"
```

```markdown
You are **Worker `W1-INFRA` (`Cloud Run asia-south1, Docker & Firestore Rules Engineer`)** executing Wave 1 for TrueP&L MVP.

### 1. Required Skills (Read First, Load No Others)
Read `/Users/vasishp/Desktop/Buildathon/.agents/skills/{cloud-run-basics,firestore-append-only,no-prose,principle-build-the-lever,unslop}/SKILL.md`, `plan/IMPLEMENTATION_SPEC.md`, and `research/05_cloud_firestore_and_sebi_legal.md`.

### 2. Strict File Ownership Boundary
Write ONLY inside `infra/**`. Never modify `pyproject.toml`, `packages/**`, `services/**`, or `apps/**`.

### 3. Deliverables (`infra/`)
1. **`infra/firestore.rules` & `infra/firestore.indexes.json`:**
   - Enforce `allow create, update, delete: if false;` on all collections (`users`, `channel_links`, `secrets`, `shard_leases`, `channels`, `rollups`, `message_events`, `signals`, `trades`).
   - Block all client reads on `secrets` and `shard_leases`; enforce `hasActiveChannelLink(channelId)` + `isPastEmbargo()` (`request.time >= resource.data.embargo_until`) + `resource.data.noforwards == false` on `message_events` and `execution_status == 'CLOSED'` on `trades`.
   - Scope indexes strictly per-collection (`seq_no ASC`, `signal_ts DESC`) with zero global collection-group index hotspots.
2. **`infra/docker/` & `infra/cloudrun/`:**
   - Multi-stage non-root `Dockerfile.api` (`python:3.12-slim`, `truepnl_api.main:app`, `$PORT=8080`), `Dockerfile.ingestor` (Worker Pool, no HTTP port), and `Dockerfile.web` (`node:22-alpine`, sets `ENV NEXT_STANDALONE=1` during `npm run build` for standalone output on `$PORT=8080`).
   - `asia-south1` Mumbai Cloud Run manifests & `deploy_asia_south1.sh` covering `truepnl-web` (Service), `truepnl-api` (Service), `truepnl-ingestor` (Worker Pool with Direct VPC Egress -> Cloud NAT Static IPv4 -> ISP SOCKS5 Secret Manager mount), `truepnl-reconciler` (Job + Cloud Scheduler `Asia/Kolkata` crons for `09:14`, `15:00`, `15:15`, `15:29`, `15:31`, `00:05 IST`), custom IAM role `archiveWriter` (stripping `datastore.entities.delete`), and Secret Manager / Cloud KMS bindings (zero plaintext env secrets).
3. **Deterministic Policy & Rule Evaluator (`infra/verify_infra.py` + `infra/tests/test_infra_policies.py`):**
   - Build a dependency-free Python AST/rule evaluator (`principle-build-the-lever`) that parses `firestore.rules`, `firestore.indexes.json`, Dockerfiles, and Cloud Run configs, proving: (a) client write attempts on every path evaluate `DENY`, (b) pre-`15:45 IST` `embargo_until` reads evaluate `DENY`, (c) `noforwards == true` raw event reads evaluate `DENY`, (d) `ENV NEXT_STANDALONE=1` is present in `Dockerfile.web` and zero plaintext API keys/tokens exist in manifests, and (e) mutating `allow write: if false` to `true` causes the validator to fail immediately.

### 4. Mechanical Exit Gate
Run:
`.venv/bin/pytest infra/tests -q`
Report exact policy checks passed and `TASK_STATUS: W1_INFRA_GO` to the Implementation Captain via `send_message`.
```

---

## 4. Wave 2 parallel integration specifications (2 disjoint workers)

### Task `W2-API-BFF`: FastAPI read/write BFF, `15:45 IST` embargo redactor, seed bootstrapper, and live orchestrator

```yaml
task_id: "W2-API-BFF"
wave: 2
role: "FastAPI Read/Write BFF & Embargo Orchestrator"
depends_on:
  - "W0-CONTRACTS"
  - "W1-QUANT"
  - "W1-PARSER"
  - "W1-TELEGRAM"
  - "W1-INFRA"
assigned_skills:
  - "architect"
  - "pstack-principles"
  - "tdd"
  - "benchmark-checklist"
  - "create-formal-verification-skill"
  - "unslop"
owned_paths:
  - "services/api/**"
read_only_inputs:
  - "pyproject.toml"
  - "packages/contracts/**"
  - "packages/quant_engine/**"
  - "packages/parser_fsm/**"
  - "packages/telegram_archive/**"
  - "infra/**"
  - "plan/IMPLEMENTATION_SPEC.md"
verification_command: "PYTHONPATH=packages/contracts/py:packages/quant_engine:packages/parser_fsm:packages/telegram_archive:services/api .venv/bin/pytest services/api/tests -q"
```

```markdown
You are **Worker `W2-API-BFF` (`FastAPI Read/Write BFF & Embargo Orchestrator`)** executing Wave 2 for TrueP&L MVP.

### 1. Required Skills (Read First, Load No Others)
Read `/Users/vasishp/Desktop/Buildathon/.agents/skills/{architect,pstack-principles,tdd,benchmark-checklist,create-formal-verification-skill,unslop}/SKILL.md` and `plan/IMPLEMENTATION_SPEC.md` (Sections 1, 2.3, 2.4, 2.5, and 4).

### 2. Strict File Ownership Boundary
Write ONLY inside `services/api/**` using flat package layout `services/api/truepnl_api/main.py` (`app = FastAPI(...)`). Compose `truepnl_contracts`, `truepnl_quant`, `truepnl_parser`, and `truepnl_telegram` via clean imports. Never modify `packages/**`, `infra/**`, or `apps/web/**`. If you suspect a bug in an upstream Wave 1 package, report it to the Captain rather than editing outside `services/api/**`.

### 3. Deliverables (`services/api/truepnl_api/`)
1. **`bootstrap.py`:** On startup in `TRUEPNL_ENV=local` (reading `TRUEPNL_SQLITE_PATH` and `TRUEPNL_SEEDS_DIR`), deterministically ingests all 4 seed channels (`tg_1987654321`, `tg_1845120987`, `tg_1770043210`, `tg_1600000001`) through the real `SqliteAppendOnlyStore` -> `Stage0Shield` -> `DeterministicFixtureExtractor` -> `TradeLifecycleFSM` -> `QuantExecutionEngine` pipeline (never hardcoding rollup JSONs), verifying SHA-256 chain heads and Merkle roots before serving traffic.
2. **`embargo_guard.py`:** Central SEBI `15:45 IST` redaction boundary (`DEC-07`):
   - Uses `TRUEPNL_LOCAL_REF_CLOCK_IST` (default `"2026-04-06T11:30:00+05:30"`) and honors `?eval_clock_ist=` / `body.eval_clock_ist` **strictly when `TRUEPNL_ENV == "local"`** (ignoring caller clock overrides in `"cloud"` mode).
   - Converts any trade where `eval_clock_ist < trade.embargo_until` (`15:45:00+05:30` on closure date or open trade, including `15:30` to `15:45 IST`) into `AuditedTradeRow(kind="EMBARGOED_INTRADAY_TRADE")`.
   - Blocks `/api/v1/channels/{id}/trades/{tid}/proof` with `403 EMBARGO_ACTIVE` whenever `eval_clock_ist < trade.embargo_until` and masks `raw_text` when `noforwards == true`.
   - Enforces `INTRADAY_EMBARGO_MASKED` on both `POST /api/v1/bot/forward-check` and `POST /api/v1/webhooks/telegram-bot` whenever `eval_clock_ist < trade.embargo_until` (zero live LTP floats in JSON).
3. **`main.py`:** Complete FastAPI application implementing all 11 endpoints in `plan/IMPLEMENTATION_SPEC.md` Section 2.4 (`GET /api/v1/health`, `GET /api/v1/channels`, `GET /api/v1/channels/{channel_id}/audit`, `GET .../proof`, `POST .../dispute`, `POST /api/v1/bot/forward-check`, `POST /api/v1/webhooks/telegram-bot`, `POST /api/v1/telegram/qr-session`, `GET /api/v1/telegram/qr-session/{id}`, `POST .../bind`, `POST /api/v1/telegram/unlink`) with CORS allowing `["http://localhost:3000", "http://127.0.0.1:3000"]` (plus `TRUEPNL_CORS_ORIGINS`).
4. **Integration, Latency & Formal Invariant Tests (`services/api/tests/`):**
   - Test all 11 endpoints via `httpx.AsyncClient` across all 4 seeded channels, verifying Section 1 relational seed invariants.
   - Verify all 4 Formal Invariants (Section 4): zero-residual rupee conservation across `{30, 60, 180}` and `exclude_no_sl`, `since_joined` `O(K)` carry isolation, SHA-256 tamper detection, and zero strike/LTP leakage at `11:30 IST` and `15:35 IST` (plus confirming `eval_clock_ist` override is ignored when `TRUEPNL_ENV=cloud`), alongside `< 120 ms` p95 warm audit latency across 50 requests (`0` errors).

### 4. Mechanical Exit Gate
Run:
`PYTHONPATH=packages/contracts/py:packages/quant_engine:packages/parser_fsm:packages/telegram_archive:services/api .venv/bin/pytest services/api/tests -q`
Report endpoint coverage, p95 latency, and `TASK_STATUS: W2_API_BFF_GO` to the Implementation Captain via `send_message`.
```

---

### Task `W2-WEB-APP`: Next.js App Router routes, live BFF wiring, responsive layouts, and offline-safe build

```yaml
task_id: "W2-WEB-APP"
wave: 2
role: "Next.js App Router, Live Wiring & Accessibility Engineer"
depends_on:
  - "W0-CONTRACTS"
  - "W1-UI-COMPONENTS"
assigned_skills:
  - "google-ux-design"
  - "statechart"
  - "typescript-best-practices"
  - "tdd"
  - "unslop"
owned_paths:
  - "apps/web/src/app/**"
  - "apps/web/public/**"
  - "apps/web/next.config.mjs"
read_only_inputs:
  - "packages/contracts/ts/**"
  - "apps/web/package.json"
  - "apps/web/tsconfig.json"
  - "apps/web/next-env.d.ts"
  - "apps/web/tailwind.config.ts"
  - "apps/web/tokens/**"
  - "apps/web/src/components/**"
  - "apps/web/src/lib/**"
  - "plan/IMPLEMENTATION_SPEC.md"
verification_command: "npm --prefix apps/web run typecheck && npm --prefix apps/web run test && npm --prefix apps/web run build"
```

```markdown
You are **Worker `W2-WEB-APP` (`Next.js App Router, Live Wiring & Accessibility Engineer`)** executing Wave 2 for TrueP&L MVP.

### 1. Required Skills (Read First, Load No Others)
Read `/Users/vasishp/Desktop/Buildathon/.agents/skills/{google-ux-design,statechart,typescript-best-practices,tdd,unslop}/SKILL.md` and `plan/IMPLEMENTATION_SPEC.md` (Sections 1, 2.3, 2.4, and 3).

### 2. Strict File Ownership Boundary
Write ONLY inside `apps/web/src/app/**`, `apps/web/public/**`, and `apps/web/next.config.mjs`. Import components from `apps/web/src/components/**`, utilities from `apps/web/src/lib/**`, contracts from `@truepnl/contracts`, and tokens from `apps/web/tokens/tokens.css`. Never edit `apps/web/package.json`, `apps/web/tsconfig.json`, `apps/web/next-env.d.ts`, `apps/web/src/components/**`, or `services/api/**`.

### 3. Deliverables
1. **`apps/web/next.config.mjs` (External TS Resolution & Conditional Standalone):**
   - Configure `experimental: { externalDir: true }`, webpack `resolve.alias` mapping `@truepnl/contracts` to `../../packages/contracts/ts/index.ts` and `zod` to `./node_modules/zod`, and `output: process.env.NEXT_STANDALONE === "1" ? "standalone" : undefined` so both `next start` locally and `Dockerfile.web` (`ENV NEXT_STANDALONE=1`) succeed.
   - **Zero build-time `fetch()` rule (`DEC-09`):** Do not call `fetch("http://127.0.0.1:8080/...")` inside Server Components during `next build` (`services/api` is not running during Wave 2 build). Render layout-stable SSR shells (`CLS < 0.10`) that transition client statechart hooks against `NEXT_PUBLIC_API_BASE_URL` (default `http://127.0.0.1:8080`).
2. **`apps/web/src/app/layout.tsx` & Navigation Shell:**
   - Import `../../tokens/tokens.css` and Tailwind directives (`apps/web/src/app/globals.css`), semantic `<header>`, `<main id="main-content">`, skip-to-content link, persistent `STATUTORY_DISCLAIMER_TEXT` footer, and global trigger for Flow 4 (`TelegramQrLinkModal`).
3. **Route `/` (`apps/web/src/app/page.tsx`, Flow 1):**
   - Renders Channel Selector & Demo Switcher (`tg_1987654321`, `tg_1845120987`, `tg_1770043210`, `tg_1600000001`), zero "Top Channels" promotion, methodology accordion, and `>= 48px` CTAs to `/bot-check` and QR Link Modal.
4. **Route `/channels/[channelId]` (`apps/web/src/app/channels/[channelId]/page.tsx`, Flows 2 & 3):**
   - Wires URL search params (`?window=90d&lag=60&excludeNoSl=false&joinedAt=...`) to `GET /api/v1/channels/{channelId}/audit`.
   - Handles all 6 screen states (`loading` skeleton, `empty`, `populated`, `stale_or_embargoed`, `disputed_or_partial`, `error`), opens Flow 3 (`TamperProofDrawer`) on trade inspection, submits `DISPUTED_PARSE` notes, and executes 1-click DPDP channel unlink.
5. **Route `/bot-check` (`apps/web/src/app/bot-check/page.tsx`, Flow 5):**
   - Interactive `@TruePnLBot` `"Forward-a-Tip"` 5-second quick check wired to `POST /api/v1/bot/forward-check` with 4 preset chips (Settled `NIFTY` fake-price scalp, `HDFCBANK` physical-delivery trap, `2026-04-06 11:20 IST` active intraday embargoed call, and `.apk` + `xyz@okaxis` scam bait).

### 4. Mechanical Exit Gate
Run:
`npm --prefix apps/web run typecheck && npm --prefix apps/web run test && npm --prefix apps/web run build`
Confirm `git status` shows zero edits outside `apps/web/src/app/**`, `apps/web/public/**`, and `apps/web/next.config.mjs`, and send `TASK_STATUS: W2_WEB_APP_GO` to the Implementation Captain via `send_message`.
```

---

## 5. Wave 3 end-to-end verification and formal mutation gate

### Task `W3-VERIFY`: Project-local `verify-truepnl` harness, Playwright E2E + WCAG AA check, and mutation proofs

```yaml
task_id: "W3-VERIFY"
wave: 3
role: "End-to-End Verification & Formal Mutation Gate Engineer"
depends_on:
  - "W2-API-BFF"
  - "W2-WEB-APP"
assigned_skills:
  - "create-verification-skill"
  - "create-formal-verification-skill"
  - "interrogate"
  - "google-ux-design"
  - "benchmark-checklist"
  - "unslop"
owned_paths:
  - "apps/web/playwright.config.ts"
  - "apps/web/e2e/**"
  - "tests/formal/**"
  - ".agents/skills/verify-truepnl/**"
read_only_inputs:
  - "pyproject.toml"
  - "packages/**"
  - "services/api/**"
  - "apps/web/**"
  - "infra/**"
  - "plan/IMPLEMENTATION_SPEC.md"
verification_command: "bash .agents/skills/verify-truepnl/scripts/run_verify.sh"
```

```markdown
You are **Worker `W3-VERIFY` (`End-to-End Verification & Formal Mutation Gate Engineer`)** executing Wave 3 for TrueP&L MVP.

### 1. Required Skills (Read First, Load No Others)
Read `/Users/vasishp/Desktop/Buildathon/.agents/skills/{create-verification-skill,create-formal-verification-skill,interrogate,google-ux-design,benchmark-checklist,unslop}/SKILL.md` and `plan/IMPLEMENTATION_SPEC.md`.

### 2. Strict File Ownership Boundary
Write ONLY inside `apps/web/playwright.config.ts`, `apps/web/e2e/**`, `tests/formal/**`, and `.agents/skills/verify-truepnl/**`. Never edit `packages/**`, `services/**`, `apps/web/src/**`, `apps/web/package.json`, or `infra/**`. If your harness uncovers a genuine defect in an upstream module, report the exact failing assertion and reproduction trace to the Implementation Captain so the owning worker fixes it cleanly.

### 3. Deliverables
1. **Project-Local Verification Skill (`.agents/skills/verify-truepnl/SKILL.md` & `scripts/run_verify.sh`):**
   Implement all 5 `create-verification-skill` phases:
   - **Doctor:** Verify `.venv/bin/python`, `node`, Chromium binary (`npx --prefix apps/web playwright install chromium` if absent), port availability (`8080`, `3000`), seed integrity, and `check_unslop.py`.
   - **Launch:** Boot `PYTHONPATH=packages/contracts/py:packages/quant_engine:packages/parser_fsm:packages/telegram_archive:services/api TRUEPNL_ENV=local TRUEPNL_LOCAL_REF_CLOCK_IST="2026-04-06T11:30:00+05:30" TRUEPNL_SQLITE_PATH="$TMP_DB" .venv/bin/uvicorn truepnl_api.main:app --host 127.0.0.1 --port 8080` and `NEXT_PUBLIC_API_BASE_URL="http://127.0.0.1:8080" npm --prefix apps/web run start`, polling `/api/v1/health` (`seeded_channels == 4`) and `http://127.0.0.1:3000` readiness.
   - **Drive:** Run all Python unit/integration/infra/formal pytest suites, HTTP latency & size benchmarks (`50` audit calls `< 120 ms` p95 with `0` errors, bot check `< 5,000 ms`, rollup `<= 12,288` bytes), and headless Chromium Playwright E2E tests (`npm --prefix apps/web run test:e2e`) across desktop (`1440x900`) and Android mobile (`390x844`).
   - **Evidence:** Save JSON benchmark/invariant report and full-page screenshots of all 5 UX flows (`landing`, `jackpot_audit_3line`, `alpha_ra_benchmark`, `tamper_proof_drawer`, `qr_link_modal`, `bot_check_settled_and_embargoed`, `mobile_390px`) into `apps/web/e2e/artifacts/`.
   - **Cleanup:** Deterministically `trap` and terminate background FastAPI and Next.js PIDs and temporary SQLite files on exit.
2. **Playwright E2E, CWV & Accessibility Suite (`apps/web/playwright.config.ts` & `apps/web/e2e/truepnl.spec.ts`):**
   - Drive all 5 user flows against `http://127.0.0.1:3000`, testing relational seed invariants (`claimed > 120k > 100k > realistic > forgot` on `tg_1987654321`; `claimed > realistic > forgot > 100k` on `tg_1845120987`), lag switching (`60s` -> `30s` -> `3m`), window switching (`90d` -> `Since You Joined` with `joined_at` picker), `Empty` state (`tg_1600000001`), `Embargoed` state (`tg_1770043210` at default `11:30 IST`), `TamperProofDrawer` keyboard `Escape` focus restore + `DISPUTED_PARSE` submission, QR link/unlink round-trip, `/bot-check` 4 preset chips, `>= 48x48px` mobile button bounds, zero horizontal scroll at `390px`, `LCP < 2500ms` / `CLS < 0.10` / click `INP < 200ms` (`PerformanceObserver` `durationThreshold: 16`, `0ms` if `< 16ms`), `STATUTORY_DISCLAIMER_TEXT` presence, and zero `BNS356_FORBIDDEN_PATTERNS` matches in DOM text.
3. **Formal Mutation Proofs (`tests/formal/test_formal_mutations.py`):**
   - Prove each formal verifier catches injected faults on cloned in-memory objects: (a) `+₹5` drift in `RupeeSimulator100k` fails Invariant 1 across `30s`/`60s`/`180s`, (b) leaking a pre-join open trade fails Invariant 2, (c) altering 1 character in a `CHANNEL_BIO_UPDATED` event fails Invariant 3, and (d) exposing `option_strike` at `11:30 IST` or `15:35 IST` fails Invariant 4.

### 4. Mechanical Exit Gate
Run:
`bash .agents/skills/verify-truepnl/scripts/run_verify.sh`
Confirm exit code `0`, verify non-empty `apps/web/e2e/artifacts/` screenshots and JSON summary, and send `TASK_STATUS: W3_VERIFY_GO` to the Implementation Captain via `send_message`.
```

---

## 6. Implementation Captain reviewer prompt, blocker rubric, and ledger template

Prompt 2's Implementation Captain uses the following adversarial review rubric at the end of Wave 0, Wave 1, Wave 2, and Wave 3 before advancing waves.

### 6.1 Blocker severity taxonomy (max 2 revision rounds per wave)

* **`[BLOCKER-ARCH]`**: Worker wrote outside its `owned_paths`, duplicated contract types instead of importing from `truepnl_contracts` or `@truepnl/contracts`, introduced `any` or `as` casts across a TypeScript boundary, or broke local/cloud adapter parity. **Action:** Revert unauthorized path edits immediately; require worker fix before wave exit.
* **`[BLOCKER-BUG]`**: Worker `verification_command` exits non-zero, rupee waterfall residual exceeds `₹0.02`, `15:15 IST` `"Took Tip & Forgot"` processes mid-day chat exits, missing option expiry is guessed instead of quarantined, or `since_joined` leaks pre-join open trades. **Action:** Require failing regression test + fix.
* **`[BLOCKER-UX]`**: Any of the 5 flows omits `loading`, `empty`, `populated`, `stale_or_embargoed`, `disputed_or_partial`, or `error` states; tap target `< 48x48px` on `390px` mobile; color-only P&L without `+₹`/`-₹` prefixes; or broken keyboard `Escape` / focus trap on modals/drawers. **Action:** Require component + test update.
* **`[BLOCKER-TRUST]`**: Any API or bot response leaks open option strikes or live LTP ticks before `15:45 IST` (including `15:30` to `15:45 IST`), honors `eval_clock_ist` in `cloud` mode, promotes a "Top Tipsters" ranking, claims false "Telegram OAuth read-only scopes", matches `BNS356_FORBIDDEN_PATTERNS`, or fails `check_unslop.py`. **Action:** Hard legal/compliance block; zero waivers permitted.
* **`[NIT]`**: Non-blocking naming or formatting improvement that passes all mechanical gates. Log in ledger without blocking wave progression.

**Escalation rule (Max 2 revision rounds):** If a worker fails to resolve a `[BLOCKER-*]` after 2 targeted `send_message` revision turns within a wave, the Captain marks that worker `ESCALATED`, inspects the exact diff directly, and dispatches a surgical replacement worker locked to that single `owned_paths` subtree.

### 6.2 Ready-to-run Implementation Captain system prompt (for Prompt 2)

```markdown
You are the **Implementation Captain** executing `plan/IMPLEMENTATION_SPEC.md` and `plan/TASK_DAG.md` for TrueP&L MVP.

1. Initialize `IMPLEMENTATION_LEDGER.md` from Section 6.3 of `plan/TASK_DAG.md`.
2. Execute strictly wave-by-wave:
   - **Wave 0:** Dispatch `W0-CONTRACTS` alone. When it reports `W0_CONTRACTS_GO`, run its `verification_command` and `git status` path-ownership check yourself before unlocking Wave 1.
   - **Wave 1:** Dispatch `W1-QUANT`, `W1-PARSER`, `W1-TELEGRAM`, `W1-UI-COMPONENTS`, and `W1-INFRA` in parallel via `invoke_subagent`. Wait until all 5 report back. Verify zero cross-path edits, run all 5 `verification_command`s, apply the `[BLOCKER-ARCH/BUG/UX/TRUST]` rubric (max 2 revision rounds via `send_message`), and record `CAPTAIN_WAVE_1_GO`.
   - **Wave 2:** Dispatch `W2-API-BFF` and `W2-WEB-APP` in parallel. Wait for both, run both `verification_command`s, audit SEBI `15:45 IST` embargo and responsive UX states, confirm `git status` shows zero edits to Wave 0 files, and record `CAPTAIN_WAVE_2_GO`.
   - **Wave 3:** Dispatch `W3-VERIFY`. Run `bash .agents/skills/verify-truepnl/scripts/run_verify.sh` and `python3 .agents/skills/unslop/scripts/check_unslop.py` across all authored `.md` docs. Route any upstream defect back to the exact owning worker (`W2-API-BFF` or `W2-WEB-APP`) rather than letting `W3-VERIFY` patch unowned files.
3. Conclude only when `run_verify.sh` and `check_unslop.py` exit `0` and every wave carries `CAPTAIN_WAVE_GO` in `IMPLEMENTATION_LEDGER.md`.
```

### 6.3 `IMPLEMENTATION_LEDGER.md` template

```markdown
# TrueP&L MVP implementation ledger

| Wave | Task ID | Worker conversation ID | Owned paths verified | Verification command exit | Blockers found & resolved | Gate status |
| :---: | :--- | :--- | :---: | :---: | :--- | :--- |
| `0` | `W0-CONTRACTS` | `pending` | `pending` | `pending` | `none` | `PENDING` |
| `1` | `W1-QUANT` | `pending` | `pending` | `pending` | `none` | `PENDING` |
| `1` | `W1-PARSER` | `pending` | `pending` | `pending` | `none` | `PENDING` |
| `1` | `W1-TELEGRAM` | `pending` | `pending` | `pending` | `none` | `PENDING` |
| `1` | `W1-UI-COMPONENTS` | `pending` | `pending` | `pending` | `none` | `PENDING` |
| `1` | `W1-INFRA` | `pending` | `pending` | `pending` | `none` | `PENDING` |
| `2` | `W2-API-BFF` | `pending` | `pending` | `pending` | `none` | `PENDING` |
| `2` | `W2-WEB-APP` | `pending` | `pending` | `pending` | `none` | `PENDING` |
| `3` | `W3-VERIFY` | `pending` | `pending` | `pending` | `none` | `PENDING` |
```
