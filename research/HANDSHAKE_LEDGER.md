# TrueP&L research and architecture handshake ledger

## Final signed Round 5 RPI handshake table

| Signatory | Role | Conversation link | Primary deliverable | Executable proof | Final round | Handshake status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Captain | Research Captain and Principal Architect | [Captain](conversation://dae20ee9-1c9e-425e-a908-cb8cec8bfafe) | [00_CAPTAIN_MASTER_SYNTHESIS.md](file:///Users/vasishp/Desktop/Buildathon/research/00_CAPTAIN_MASTER_SYNTHESIS.md) | `check_unslop.py` (`EXIT 0`) | Round 5 | `CAPTAIN_GO` |
| Worker 1 | Fraud, Citations and Competitor Intelligence | [Worker 1](conversation://4edcd806-9e93-467b-9cd0-65996215e0dc) | [01_fraud_stats_and_competitors.md](file:///Users/vasishp/Desktop/Buildathon/research/01_fraud_stats_and_competitors.md) | Primary-source citation ledger | Round 5 | `WORKER_1_GO` |
| Worker 2 | Telegram Ingestion, Auth and ToS Architecture | [Worker 2](conversation://cd2672fd-4e37-48af-9361-6634eefa4dde) | [02_telegram_ingestion_and_tos.md](file:///Users/vasishp/Desktop/Buildathon/research/02_telegram_ingestion_and_tos.md) | Boundary schema check (`EXIT 0`) | Round 5 | `WORKER_2_GO` |
| Worker 3 | Indian Market Data and Paper-Trading Quant Engine | [Worker 3](conversation://fb477614-24d6-4b84-8e50-9d1b31a35411) | [03_market_data_and_quant_engine.md](file:///Users/vasishp/Desktop/Buildathon/research/03_market_data_and_quant_engine.md) | [verify_quant_engine.py](file:///Users/vasishp/Desktop/Buildathon/research/scripts/verify_quant_engine.py) (`12/12 PASS`) | Round 5 | `WORKER_3_GO` |
| Worker 4 | Gemini Trade-Call Parser and Adversarial Scam Defense | [Worker 4](conversation://cba83eb2-5d77-4e11-8da3-80465a6714da) | [04_gemini_parser_and_scam_defense.md](file:///Users/vasishp/Desktop/Buildathon/research/04_gemini_parser_and_scam_defense.md) | [verify_parser_fsm.py](file:///Users/vasishp/Desktop/Buildathon/research/scripts/verify_parser_fsm.py) (`22/22 PASS`) | Round 5 | `WORKER_4_GO` |
| Worker 5 | Cloud Run, Append-Only Firestore and SEBI Compliance | [Worker 5](conversation://be223d22-754f-4ca6-b3b6-f10cbb7e8489) | [05_cloud_firestore_and_sebi_legal.md](file:///Users/vasishp/Desktop/Buildathon/research/05_cloud_firestore_and_sebi_legal.md) | [verify_hash_chain.py](file:///Users/vasishp/Desktop/Buildathon/research/scripts/verify_hash_chain.py) (`7b/7b PASS`) | Round 5 | `WORKER_5_GO` |

**Unanimous RPI team verdict:** `FINAL_RPI_TEAM_HANDSHAKE: GO`

---

## Five-round adversarial audit changelog

### Rounds 1 to 3: Core primary-source verification and initial cross-workstream lock-in

1. **Round 1:** Audited all eight user-supplied cybercrime statistics and URLs, disproved protocol-level Telegram read-only OAuth, documented `400 PHONE_CODE_EXPIRED` and `406 AUTH_KEY_DUPLICATED`, verified April 1, 2026 Finance Act STT (`0.15%` options sell, `0.05%` futures sell) and September 1, 2025 Tuesday NSE / Thursday BSE derivative expiries, designed the Cloud Run Worker Pool + Firestore SHA-256 + GCS Bucket Lock WORM architecture, and built initial Python verification suites.
2. **Round 2:** Captain `interrogate` review caught and fixed pre-join open-trade contamination in `since_user_joined` (`O(K)` carry exclusion + `4,095/4,095` peak-relative `MaxDrawdownPct` windows), reconciled two-hop Cloud NAT -> Indian ISP SOCKS5 proxy egress (`$58.24/mo` prototype, `$580.64/mo` production), enforced Vertex AI Mumbai zero-training compliance for Telegram API ToS Clause 1.5, and standardized canonical `"tg_{bare_positive_int64}"` IDs.
3. **Round 3:** Locked character-for-character enum parity on `"HISTORICAL_BACKFILL_UNWITNESSED"` and `"QUARANTINED_BACKFILL_EDIT"` across `02` through `05`.

### Round 4: Telegram-focused RPI delta audit, options danger cases, and product onboarding expansion

Following user review of `00` through `05`, all five workers audited existing coverage and extended their specifications and Python test suites without discarding verified R1-R3 research:

1. **Strict Telegram-only scope (`01`, `02`, `05`):** Removed Discord and Slack completely and condensed the Meta WhatsApp Cloud API audit (`8`-member OBA group cap, non-consumer WABA migration, zero Channels API, `Baileys` consumer number bans) into an out-of-scope background note explaining why both MVP and Phase 2 remain 100% focused on Telegram.
2. **Three-Line Reality Engine, `15:15 IST` square-off, and `₹1,00,000` Rupee Simulator (`03`, `05`):** Upgraded `verify_quant_engine.py` (`12/12` scenarios) to compute **Line 1 (`Tipster Claimed`, `t+0`, zero costs)**, **Line 2 (`Realistic Follower`, `t+60s` canonical human lag with `30s`/`180s`/`5s` benchmarks, slippage, `INR 20` brokerage, `0.15%` option STT)**, and **Line 3 (`"Took Tip & Forgot"`, `t+60s` entry, ignores chat exit pings, holds passively to `15:15 IST` intraday square-off or `15:29 IST` expiry)**, plus an exact `0.00`-residual `₹1,00,000` rupee drag waterfall packed into a `7,437`-byte (`< 12 KB`) single-read Firestore rollup document.
3. **Six Indian options danger cases & explicit liquidity/expiry guards (`01`, `03`, `04`, `05`):** Primary-source verified NSE Clearing (`NCL`) escalating expiry-week physical delivery margins on ITM single-stock options (`E-4` `10%` -> `E-2` `45%` of `VaR+ELM` -> `E-1` `25%` -> `E-0` `50%-100%` of contract value + `INR 59` `15:15 IST` RMS square-off fee, proven in Scenario 10), `BTST_GAP_THROUGH_SL` (`09:15 IST` gap open fill at `61.50` vs `SL 95`), `AVERAGING_DOWN_NO_SL`, `OTM_EXPIRY_WIPEOUT`, `HERO_ZERO_LOTTERY`, `ILLIQUID_STRIKE_REJECTED` (`vol=0`, `OI < 50*lot`, or `Q > 20%*vol`), and `UNEXECUTABLE_MISSING_EXPIRY` (quarantining option calls omitting an explicit expiry rather than silently guessing nearest Tuesday/Thursday).
4. **Telegram blind spots, MVP text-only cutline, & SEBI `@valid` UPI discovery (`01`, `02`, `04`, `05`):** Added `messageFwdHeader#4e4df4bb` provenance capture (`DISQUALIFIED_FORWARDED_CALL` inside channel streams vs `@TruePnLBot` single-tip checks), `channels.getFullChannel` 6-hour `CHANNEL_BIO_UPDATED` hash-chaining, MVP text-only parsing (`$2.97/mo` for 10 channels) paired with deterministic `unparsed_media_call_rate_pct` (`PHOTO`, `VOICE`, `VIDEO_NOTE`, `DOCUMENT`, and open-trade `STICKER` posts) moving multimodal extraction (`$4.03/mo`) to Phase 2, and full bio+message scanning for `cosmofeed.com`/`superprofile.bio`/`rigi.club`/`rpy.club`/`tagmango.com` paywalls, affiliate Demat churn links, `SEBI_IMPERSONATION_MISMATCH` (`IN[HA]\d{9}`), and personal UPI handles vs SEBI's mandatory `.ra@valid`/`.ia@valid` handles (`SEBI/HO/DEPA-II/DEPA-II_SRG/P/CIR/2025/86`, effective Oct 1, 2025).

### Round 5: Final Captain cross-interrogation and literal parity sign-off

Captain inspection of Round 4 deliverables caught five subtle cross-workstream boundary divergences, all resolved and re-verified in Round 5:

1. **Idempotent `CHANNEL_BIO_UPDATED` key (`Worker 2`, `Worker 4`, `Worker 5`):** Replaced wall-clock `0_CHANNEL_BIO_UPDATED_{observed_sec}` in `05` with deterministic `"0_CHANNEL_BIO_UPDATED_{six_hour_slot}_{bio_sha256_prefix12}"` (`six_hour_slot = observed_sec // 21600`), proving retry deduplication in `verify_hash_chain.py` Test 7a.
2. **Canonical `IngestionTier` & `VerificationTier` 5-literal lock (`Worker 2`, `Worker 3`, `Worker 4`, `Worker 5`):** Replaced `"TIER_A_CHANNEL_STREAM"` in `04` with `"TIER_A_PUBLIC_POOL"` and `"TIER_C_SCOPED_VIP_MTPROTO"`, and added `"BOT_FORWARD_UNATTESTED_ORIGIN"` + `forward_from_msg_id` across `02`, `03`, `04`, and `05`.
3. **SEBI `CIR/2024/56` live-tick restriction on `@TruePnLBot` (`Worker 2`, `Worker 5`):** Locked `4.2s - 5.0s` intraday bot responses (`09:15-15:30 IST`) to return categorical hazard flags rather than echoing raw real-time NSE LTP tick prices, unlocking exact 3-line rupee fills at `15:45 IST`.
4. **Cutline, NCL margin, & `ADD_AVERAGE_LOT` parity (`Worker 1`, `Worker 3`, `Worker 4`, `Worker 5`):** Tagged Managed Reader Pool `@handle` lookup as Phase 2 in `01`, aligned NCL `E-4..E-0` margin copy, mapped `ADD_AVERAGE_DOWN -> ADD_AVERAGE_LOT`, and verified `0` unslop violations across all markdown files.
