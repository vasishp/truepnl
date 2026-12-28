# Cloud Run topology, append-only Firestore archive, and SEBI legal compliance

TrueP&L audits Indian Telegram trading channels by capturing raw message lifecycles, simulating post-cost paper trades, and detecting retroactive message edits or deletions. Running this system safely in India requires three architectural guarantees. First, compute workloads must isolate stateful Telegram MTProto connections from bursty web traffic while routing sockets through Indian residential ISP egress. Second, the database must enforce append-only immutability backed by external write-once-read-many cryptographic anchors and exact cohort accounting. Third, the product surface must comply with Securities and Exchange Board of India regulations, the Digital Personal Data Protection Act, 2023, and Bharatiya Nyaya Sanhita, 2023 defamation standards.

---

## 1. Cloud Run topology comparison in `asia-south1`

### 1.1 Why a single standard request-billed Cloud Run Service fails

Deploying the web frontend, Telegram `Telethon` MTProto listeners, market WebSocket consumers, and trade-reconciliation loops inside a single default request-billed Google Cloud Run Service fails in production due to two platform invariants:

1. **Request-scoped CPU throttling freezes background sockets.** Under default request-based billing, Cloud Run allocates CPU only while an instance processes an active HTTP request. Within milliseconds after the HTTP response completes, Cloud Run throttles container CPU near zero. Frozen event loops miss Telegram MTProto ping intervals, drop real-time `updateEditChannelMessage` and `updateDeleteChannelMessages` packets, and stall live NSE and BSE WebSocket price ticks.
2. **HTTP autoscaling triggers `AuthKeyDuplicatedError` on MTProto sessions.** Enabling `--no-cpu-throttling` keeps background loops alive, yet Cloud Run Services still scale instance counts horizontally whenever inbound HTTP concurrency rises. If a traffic spike spins up a second container replica that loads the same Telegram `StringSession` concurrently from a different IP or socket, Telegram's MTProto servers immediately raise `406 AUTH_KEY_DUPLICATED` and revoke that session key permanently. Every affected user or reader account must then repeat QR authentication.

### 1.2 Competing GCP architecture shapes

Applying single-owner state principles produces two distinct deployment shapes in `asia-south1`, which is Mumbai and sits in Google Cloud Run's lower-cost Tier 1 pricing band.

#### Shape 1: Single always-on Cloud Run Service for a 48-hour prototype

Shape 1 packages the Next.js server, `Telethon` listener loop, and trade evaluator inside one container deployed as an instance-billed Cloud Run Service pinned to exactly one replica:

```bash
gcloud run deploy truepnl-monolith \
  --image=asia-south1-docker.pkg.dev/truepnl-proto/app/monolith:latest \
  --region=asia-south1 \
  --no-cpu-throttling \
  --min-instances=1 \
  --max-instances=1 \
  --cpu=1 \
  --memory=1Gi
```

* **State ownership:** One process holds all in-memory MTProto sockets and serves HTTP routes.
* **Failure modes:** Every deployment rollout, out-of-memory crash, or container restart causes ingestion downtime unless rollout traffic splitting is disabled, because briefly overlapping old and new revisions duplicate MTProto connections. Web traffic spikes above 80 concurrent requests queue or fail with HTTP `429` because `--max-instances=1` blocks horizontal web scaling.
* **Verdict:** Acceptable strictly for a 48-hour buildathon prototype monitoring up to 10 channels for 50 test users. Unsuitable for production.

#### Shape 2: Split control and data plane in `asia-south1`

Shape 2 separates public HTTP serving, stateful MTProto ingestion, stateless LLM extraction, and scheduled mark-to-market batch jobs across four specialized Cloud Run resource types. Each piece of mutable state has exactly one owner.

```mermaid
flowchart LR
  User["Browser Client"] --> Web["truepnl-web (Cloud Run Service, 0..N)"]
  TG["Telegram MTProto DCs"] <--> SOCKS["Static Indian ISP SOCKS5 Proxy Pool"]
  SOCKS <--> NAT["Cloud NAT Static IPv4 Allowlist (AS15169)"]
  NAT <--> Ingest["truepnl-ingestor (Cloud Run Worker Pool, Sharded)"]
  Ingest --> FS[("Cloud Firestore Native (asia-south1)")]
  Ingest --> PS["Cloud Pub/Sub Topic + DLQ"]
  PS --> Proc["truepnl-processor (Cloud Run Service, Push)"]
  Proc --> FS
  Sched["Cloud Scheduler (IST)"] --> Recon["truepnl-reconciler (Cloud Run Job)"]
  Recon --> FS
  Recon --> WORM[("Cloud Storage Bucket Lock (WORM)")]
  Web --> FS
```

| Workload | Cloud Run resource | Scaling mode | State owned | Outbound network and IAM |
| :--- | :--- | :--- | :--- | :--- |
| `truepnl-web` | Cloud Run Service, request-billed | `0` to `N` instances on HTTP concurrency | Stateless Next.js SSR, REST API, MVP `@TruePnLBot` `"Forward-a-Tip"` webhook, Phase 2 exact-`@handle` lookup, sticky Tier C QR auth coordinator, DPDP consent/unlink | Public HTTPS ingress; `sa-web` service account |
| `truepnl-ingestor` | Cloud Run Worker Pool, instance-billed | Manual or external queue-driven fixed count via `--scaling=4` (`1` in MVP) | Sharded persistent `Telethon` MTProto streams across Tier A reader pool and Tier C elected VIP watchers; owns `channels/{id}/message_events` writes | No HTTP port or URL; two-hop egress via Direct VPC Cloud NAT static IPv4 into Static Indian ISP SOCKS5 proxies; `sa-ingestor` |
| `truepnl-processor` | Cloud Run Service, request-billed | `0` to `N` instances via Cloud Pub/Sub push subscription | Stateless Gemini structured extraction + deterministic 3-line trade FSM transitions; owns `signals` and `trades` writes | Private ingress `--ingress=internal`; dead-letter topic after 5 retries; `sa-processor` |
| `truepnl-reconciler` | Cloud Run Job, instance-billed | Triggered by Cloud Scheduler cron in `Asia/Kolkata` | `09:14 IST` instrument sync, `15:31 IST` EOD 3-line & 5-badge rollups, `00:05 IST` daily Merkle WORM root | Batch execution with task retries; writes to Locked Cloud Storage bucket; `sa-reconciler` |

**Telegram-only RPI phase cutline:**
* **MVP Buildathon Sprint:** Ships `@TruePnLBot` `"Forward-a-Tip"` stateless webhook verification on `truepnl-web` (zero user MTProto login), single-instance `truepnl-ingestor` tracking curated public F&O channels, text-first call extraction paired with `unparsed_media_call_rate_pct` transparency, the Three-Line Reality Comparison (`Claimed`, `Realistic t+60s`, `Took Tip & Forgot 15:15 IST`), the `INR 1,00,000` Rupee Simulator, and the 5-Badge Forensic Red-Flag Scorecard.
* **Phase 2 Telegram Scale:** Expands `truepnl-ingestor` to the 4-instance 16-shard Worker Pool (`Managed Reader Pool` powering `"Check Before You Pay"` exact `@handle` lookups plus `Tier C` QR-linked scoped VIP bridges), adds multimodal voice-note and screenshot parsing, and enables public Git mirroring of daily WORM Merkle roots.

**Why Cloud Run Worker Pools and two-hop ISP egress win for `truepnl-ingestor`:** Google Cloud Run Worker Pools reached General Availability in April 2026 following their June 2025 preview. Unlike Cloud Run Services, Worker Pools expose no HTTP port or load-balanced URL, never autoscale unpredictably on web spikes, and allocate continuous non-throttled CPU at Tier 1 instance-based rates of `$0.000018` per vCPU-second. Because GCP Cloud NAT external IPv4 addresses sit inside Google Cloud datacenter ASNs `AS15169` and `AS396982`, connecting MTProto user or reader sessions directly from Cloud NAT triggers Telegram `420 FLOOD_WAIT_X` blocks and session freezes. `truepnl-ingestor` therefore uses a two-hop egress path: Direct VPC Egress routes container traffic through dedicated Cloud NAT static IPv4s, which act as the IP-allowlisted source credential authenticating to a **Static Indian ISP SOCKS5 Proxy Pool** capped at 2 to 3 active MTProto sessions per residential ISP IP. Those same static GCP IPv4s satisfy static-IP allowlisting rules on exchange and vendor market-data endpoints.

**Single-owner shard lease with fencing tokens and 10-second socket-drain cooldown:** Even inside a 4-instance Worker Pool, rolling updates split instances across old and new revisions. To guarantee at most one active `Telethon` socket per Telegram session across container restarts or garbage-collection stalls, `truepnl-ingestor` partitions sessions into `S = 16` logical shards coordinated through `shard_leases/{shardId}` in Firestore:

1. A worker acquires an expired or unowned shard via a Firestore transaction that increments `fencing_token` monotonically, sets `lease_owner_id`, and sets `expires_at_ms = now + 90000`.
2. Upon any lease transfer, the incoming worker enforces a mandatory **10-second socket-drain cooldown** before opening transferred `StringSession` connections. That 10-second pause matches Cloud Run Worker Pool's 10-second `SIGTERM` shutdown window, giving the outgoing container full time to flush `local_pts` offsets, complete `client.disconnect()`, and drain TCP sockets on Telegram's datacenter so `406 AUTH_KEY_DUPLICATED` cannot fire.
3. Active owners renew `expires_at_ms` every 30 seconds. Every event-append transaction validates `shard_leases/{shardId}.fencing_token == local_fencing_token`, blocking stale writes from zombie containers. Grouping 1,000 channels into 16 shard leases instead of 1,000 per-channel leases cuts Firestore heartbeat writes from 87.6 million per month to 1.40 million per month, saving `$77.58` monthly.

**Canonical 8-step daily IST operational clock (`Asia/Kolkata`):**

| Time (IST) | Executing component | Deterministic action |
| :--- | :--- | :--- |
| `09:14 IST` | `truepnl-reconciler` (`--mode=master-sync`) | Sync NSE and BSE (`NFO`, `BFO`, `EQ`, `MCX`) contract masters, date-versioned lot sizes (`NIFTY=65`, `BANKNIFTY=30`, `SENSEX=20`), and holiday-adjusted Tuesday/Thursday expiry calendars. |
| `09:15 IST` | `truepnl-processor` / Quant Engine | Evaluate opening ticks on carried overnight `BTST` and `POSITIONAL` trades, flagging `BTST_GAP_THROUGH_SL` when market opens past stop-loss. |
| `15:00 IST` | `truepnl-processor` / Trade FSM | Cut off and expire all untriggered intraday conditional orders (`ABOVE`, `BELOW`, `RANGE` still in `PENDING_ENTRY`) as `UNTRIGGERED_EXPIRED`. |
| `15:15 IST` | `truepnl-processor` / Quant Engine | Auto-square-off all open `INTRADAY` positions at `15:15 IST` bar open minus retail slippage and statutory exit taxes (`INTRADAY_1515_AUTO_SQUAREOFF`), anchoring Line 3 (`"Took Tip & Forgot"`). |
| `15:29 IST` | `truepnl-processor` / Quant Engine | Settle expiring weekly/monthly options on Tuesday (NSE) and Thursday (BSE): `INR 0.05` floor on OTM/ATM, cash intrinsic minus `0.15%` Exercise STT on ITM index options, and RMS square-off (`INR 50 + 18% GST`) on ITM stock options. |
| `15:31 IST` | `truepnl-reconciler` (`--mode=eod-rollup`) | Mark open `BTST` and `POSITIONAL` trades to `15:30 IST` settlement, materialize `7d`, `30d`, `90d`, `Q1`..`Q4`, `last_100_trades`, 3-line reality curves, `INR 1,00,000` simulator, and 5-badge forensic rollups, and freeze settled pre-join carry adjustments onto `channel_links`. |
| `15:45 IST` | `firestore.rules` & `truepnl-web` | `request.time >= resource.data.embargo_until` lifts post-market embargo on closed intraday trades while keeping open positional calls embargoed until `15:45 IST` on closure date. |
| `00:05 IST` | `truepnl-reconciler` (`--mode=worm-anchor`) | Compute cross-channel RFC 6962 SHA-256 Merkle root over sorted `(channel_id, latest_seq_no, latest_event_hash)` tips and commit to Cloud Storage Bucket Lock (`5y` WORM) plus public Git log. |

### 1.3 Itemized monthly infrastructure and proxy TCO in `asia-south1`

All figures use verified 2025-2026 Google Cloud `asia-south1` Tier 1 on-demand USD rates after subtracting monthly free-tier quotas, paired with Static Indian ISP SOCKS5 proxy pricing (`$2.00` per dedicated Indian ISP IPv4/month at 2 to 3 MTProto sessions per IP). Calendar months equal `2,629,800` seconds across `22` NSE and BSE trading days. Gemini API token charges (`$4.03`/mo at 10 channels; `$201.61`/mo at 500 channels) and commercial exchange market-data fees belong to Workstreams 4 and 3 respectively and are excluded below to avoid double-counting.

* **Unit pricing baseline in `asia-south1`:**
  * Cloud Run request-billed: `$0.000024`/vCPU-s, `$0.0000025`/GiB-s, `$0.40`/1M requests, with a monthly free tier of `180,000` vCPU-s, `360,000` GiB-s, and `2M` requests.
  * Cloud Run instance-billed, Jobs, and Worker Pools: `$0.000018`/vCPU-s, `$0.000002`/GiB-s, zero request fee, with a monthly free tier of `240,000` vCPU-s and `450,000` GiB-s.
  * Cloud Firestore Native in `asia-south1`: `$0.03` per 100,000 reads, `$0.09` per 100,000 writes, `$0.01` per 100,000 deletes, `$0.15`/GiB-month storage, with a daily free quota of `50,000` reads, `20,000` writes, `20,000` deletes, and `1 GiB` storage.
  * Cloud NAT, Direct VPC Egress, and ISP SOCKS5 Pool: `$0.0014`/hr per active Cloud Run instance capped at `$0.044`/hr, `$0.045`/GiB NAT data processed, `$0.005`/hr per static GCP allowlist IPv4, plus `$2.00`/mo per static Indian ISP SOCKS5 IPv4.
  * Cloud Pub/Sub, KMS, Secret Manager, and Storage: Pub/Sub first `10 GiB`/mo free then `$40`/TiB; KMS and Secret Manager `$0.06` per active version/mo and `$0.03` per 10,000 ops; Storage Standard `asia-south1` `$0.020`/GiB-mo and `$0.005` per 1,000 Class A writes.

| Infrastructure component | Prototype sizing: 10 channels, 50 users | Prototype USD/mo | Production sizing: 1,000 channels, 10,000 users | Production USD/mo |
| :--- | :--- | ---: | :--- | ---: |
| `truepnl-ingestor` Worker Pool | 1 instance at `1 vCPU, 1 GiB` continuous, `2.63M` s minus free tier | `$47.38` | 4 instances at `2 vCPU, 2 GiB` each, `8 vCPU, 8 GiB` continuous | `$415.55` |
| `truepnl-web` Cloud Run Service | `15k` req/mo, `2,250` vCPU-s, covered by free tier | `$0.00` | `7.31M` req/mo, `1.10M` vCPU-s, `1.10M` GiB-s | `$26.05` |
| `truepnl-processor` Cloud Run Service | `9.1k` events/mo, `7,300` vCPU-s, covered by free tier | `$0.00` | `913k` events/mo, `228k` vCPU-s, `114k` GiB-s | `$5.77` |
| `truepnl-reconciler` Cloud Run Job | 3 runs/day x 15s, `1,368` vCPU-s | `$0.03` | 3 runs/day x 120s at `2 vCPU, 2 GiB`, `21.9k` vCPU-s | `$0.44` |
| Cloud Firestore Writes | `~23k` writes/mo at `760`/day, covered by `20k`/day free tier | `$0.00` | `4.24M` writes/mo across events, 16-shard leases, and rollups; `3.63M` billable | `$3.27` |
| Cloud Firestore Reads | `~45k` reads/mo at `1.5k`/day, covered by `50k`/day free tier | `$0.00` | `30.0M` reads/mo via `O(1)` materialized rollups; `28.48M` billable | `$8.54` |
| Cloud Firestore Storage and 7d PITR | `0.05 GiB`, covered by `1 GiB` free tier | `$0.00` | `25 GiB` Year-1 archive plus 7-day PITR retention | `$5.40` |
| Direct VPC Egress + Cloud NAT Allowlist IPv4 | 1 instance NAT `$1.02` + 1 static IPv4 `$3.65` + `2 GiB` `$0.09` | `$4.76` | 4 worker instances NAT `$4.09` + 4 static IPv4s `$14.61` + `60 GiB` `$5.10` | `$23.80` |
| Static Indian ISP SOCKS5 Proxy Pool | 3 Indian ISP IPs at `$2.00`/mo (2 reader + 1 VIP test session) | `$6.00` | 45 Indian ISP IPs at `$2.00`/mo (deduplicated Tier A reader pool + Tier C active VIP streams) | `$90.00` |
| Cloud Pub/Sub and Cloud Scheduler | `< 0.1 GiB` and 3 cron jobs, covered by free tiers | `$0.00` | `7.3 GiB` throughput, DLQ buffer, and 4 cron jobs | `$0.60` |
| Cloud KMS and Secret Manager | 1 software KEK `$0.06` and 4 secrets in free tier | `$0.06` | Envelope KEK plus `150k` wrap/unwrap ops `$0.51` and 10 secret versions `$0.36` | `$0.87` |
| Cloud Storage Bucket Lock WORM | `< 0.1 GiB` daily Merkle JSONs and 31 Class A writes | `$0.01` | `15 GiB` locked Merkle roots and EOD JSONL snapshots | `$0.35` |
| **Total infrastructure + ISP proxy TCO** | **Full month; `< $6.35` during 48-hour buildathon** | **`$58.24`** | **`$0.058` per monthly active user at 10,000 MAU** | **`$580.64`** |

Deploying Shape 1 instead of Shape 2 at Prototype scale saves `$0.03` per month on Cloud Run Job execution (`$58.21`/mo with NAT + ISP proxies), proving that Shape 2's fault isolation and zero-downtime web scaling carry virtually zero cost penalty even at 10 channels. Without the `O(1)` materialized `rollups/equity_curve` document, scanning 1,000 historical trades per production user session would consume `7.31B` Firestore reads per month (`$2,193.00`/mo instead of `$8.54`/mo).

---

## 2. Append-only Firestore schema, security rules, and cryptographic verification

### 2.1 Firestore Native (`asia-south1`) collection and field schema

Every historical observation is modeled as an immutable append-only event. Edits and deletions never overwrite prior documents.

#### 1. `channels/{channelId}`: channel head state and cumulative ledger counters
* `channel_id` (`string`): Canonical normalized format `"tg_{bare_positive_int64}"`, such as `"tg_1987654321"`. Any marked Bot API or TDLib ID below `-1_000_000_000_000` is stripped at ingress via `bare_id = -1_000_000_000_000 - marked_id` so `-1001987654321` and `1987654321` resolve to the identical document key `"tg_1987654321"`.
* `handle` (`string | null`), `title` (`string`), `is_public` (`boolean`), `noforwards_default` (`boolean`).
* `claimed_sebi_reg_no` (`string | null`): Extracted `INH...` or `INA...` identifier if claimed in channel bio.
* `sebi_verification_status` (`string`): `"UNREGISTERED" | "REGISTRY_MATCH" | "SEBI_IMPERSONATION_MISMATCH"`.
* `latest_seq_no` (`int`), `local_pts` (`int | null`), `latest_event_hash` (`string`: 64-char hex SHA-256 initialized to 64 zeros).
* `tamper_edit_count` (`int`), `post_call_delete_count` (`int`), `audit_gap_count` (`int`), `unverified_boast_count` (`int`).
* `base_capital_inr` (`number`): Standardized `100000.0` (`5` normalized slots of `INR 20,000.0`).
* `cum_gross_pnl_inr` (`number`), `cum_costs_inr` (`number`), `cum_net_pnl_inr` (`number`), `cum_trades` (`int`), `cum_wins` (`int`): Channel-wide cumulative liquidation counters across closed and marked-to-market active trades.

#### 2. `channels/{channelId}/message_events/{eventId}`: immutable hash-chained log
* `event_id` (`string`): Deterministic idempotency key `{telegram_msg_id}_{event_type}_{revision_key}`:
  * `MESSAGE_CREATED`: `revision_key = 0` (`1001_MESSAGE_CREATED_0`).
  * `MESSAGE_EDITED`: `revision_key = telegram_edit_date` (`1002_MESSAGE_EDITED_1740027400`).
  * `MESSAGE_DELETED`: `revision_key = 0` (`1002_MESSAGE_DELETED_0`, guaranteeing universal idempotency across retries and reader failovers because a message ID can be deleted at most once per channel).
  * `AUDIT_GAP_DETECTED`: `telegram_msg_id = 0`, `revision_key = new_pts` (`0_AUDIT_GAP_DETECTED_1085`, recording prolonged `channelDifferenceTooLong` gaps explicitly).
  * `CHANNEL_BIO_UPDATED`: `telegram_msg_id = 0`, `event_id = "0_CHANNEL_BIO_UPDATED_{six_hour_slot}_{bio_sha256_prefix12}"` where `six_hour_slot = observed_sec // 21600`, archiving `full_chat.about` inside `raw_text` idempotently across poll retries while capturing any bio change so scrubbed fake `INH0000...` SEBI IDs, personal UPI handles, or paywall links remain hash-chained and WORM-anchored.
* `seq_no` (`int`): Contiguous `1, 2, ...` assigned inside a Firestore transaction with `channels/{channelId}`.
* `telegram_msg_id` (`int`), `event_type` (`string`), `verification_tier` (`"LIVE_STREAM_VERIFIED" | "GAP_RECOVERED_BACKFILL" | "HISTORICAL_BACKFILL_UNWITNESSED" | "BOT_FORWARD_SPOT_CHECK" | "BOT_FORWARD_UNATTESTED_ORIGIN"`).
* `pts` (`int | null`): MTProto per-channel persistent sequence counter.
* `telegram_date` (`int | null`), `telegram_edit_date` (`int | null`), `server_ingested_at` (`timestamp`), `server_ingested_at_ms` (`int`).
* `is_forwarded` (`boolean`), `forward_date` (`int | null`), `forward_from_channel_id` (`string | null`: normalized `tg_{bare_positive_int64}`), `forward_from_msg_id` (`int | null`): Cryptographically proves when an admin forwards a backdated winning call from a hidden CE/PE split group (`DISQUALIFIED_FORWARDED_CALL`).
* `media_type` (`"NONE" | "PHOTO" | "VOICE" | "VIDEO_NOTE" | "AUDIO" | "VIDEO" | "DOCUMENT" | "STICKER" | "POLL" | "WEB_PAGE"`), `sticker_emoji` (`string | null`), `media_sha256` (`string | null`), `media_gcs_uri` (`string | null`): Backs MVP's `unparsed_media_call_rate_pct` metric directly from immutable event records.
* `raw_text` (`string | null`: NFC-normalized UTF-8 text; `null` on `MESSAGE_DELETED`), `reply_to_msg_id` (`int | null`), `grouped_id` (`string | null`: 64-bit album ID as string), `noforwards` (`boolean`).
* `prev_event_hash` (`string`): `event_sha256` of `seq_no - 1`.
* `event_sha256` (`string`): Hex SHA-256 over canonical UTF-8 JSON (`sort_keys=True, separators=(',', ':'), ensure_ascii=False`) covering `channel_id`, `event_id`, `event_type`, `forward_date`, `forward_from_channel_id`, `forward_from_msg_id`, `grouped_id`, `is_forwarded`, `media_sha256`, `media_type`, `noforwards`, `prev_event_hash`, `pts`, `raw_text`, `reply_to_msg_id`, `seq_no`, `server_ingested_at_ms`, `sticker_emoji`, `telegram_date`, `telegram_edit_date`, `telegram_msg_id`, and `verification_tier`.
* `fencing_token` (`int`), `embargo_until` (`timestamp`: set to `15:45 IST` on capture trading day).

#### 3. `channels/{channelId}/signals/{signalId}`: extracted call and FSM state
* `signal_id` (`string`), `source_event_ids` (`array<string>`), `signal_ts` (`timestamp`: authoritative `server_ingested_at` of entry message).
* `segment` (`"NSE_EQ_INTRADAY" | "NSE_EQ_DELIVERY" | "NFO_OPTIDX" | "NFO_OPTSTK" | "NFO_FUT" | "BFO_OPTIDX" | "MCX_OPT" | "MCX_FUT"`), `underlying` (`string`), `instrument_key` (`string`), `contract_expiry` (`string | null`), `option_strike` (`number | null`), `option_right` (`"CE" | "PE" | null`).
* `side` (`"BUY" | "SELL"`), `order_trigger_type` (`"CMP" | "ABOVE" | "BELOW" | "RANGE"`), `claimed_entry_low` (`number`), `claimed_entry_high` (`number`), `stop_loss` (`number | null`), `targets` (`array<number>`), `holding_horizon` (`"INTRADAY" | "BTST" | "POSITIONAL"`).
* `fsm_state` (`"PENDING_ENTRY" | "ACTIVE" | "PARTIALLY_CLOSED" | "CLOSED" | "CANCELLED" | "UNEXECUTABLE_AMBIGUOUS" | "DISPUTED_PARSE"`).
* `tamper_flags` (`array<string>`), `gemini_model_id` (`string`), `confidence` (`number`), `embargo_until` (`timestamp`).

#### 4. `channels/{channelId}/trades/{tradeId}`: simulated execution and post-cost ledger
* `trade_id` (`string`), `signal_id` (`string`), `signal_ts` (`timestamp`), `provenance_event_ids` (`array<string>`).
* `execution_status` (`"CLOSED" | "OPEN_MTM" | "UNTRIGGERED_EXPIRED" | "UNEXECUTABLE_CHASING" | "CANCELLED_BEFORE_FILL" | "QUARANTINED_BACKFILL_EDIT" | "UNEXECUTABLE_MISSING_EXPIRY" | "ILLIQUID_STRIKE_REJECTED"`).
* `lots` (`int`), `quantity` (`int`), `allocated_slot_inr` (`number`: `20000.0`), `deployed_capital_inr` (`number`), `effective_slot_denom_inr` (`number`).
* `verified_entry_fill` (`number | null`), `entry_fill_ts` (`timestamp | null`), `tranche_exits` (`array<map>`), `final_exit_ts` (`timestamp | null`).
* `gross_pnl_inr` (`number`), `cost_breakdown` (`map`: `brokerage_inr`, `stt_inr`, `exchange_txn_inr`, `sebi_turnover_inr`, `gst_inr`, `stamp_duty_inr`, `ancillary_dp_rms_inr`, `slippage_inr`), `total_costs_inr` (`number`), `net_pnl_inr` (`number`), `slot_return_pct` (`number`).
* `daily_mtm_curve` (`array<map>`), `embargo_until` (`timestamp`: set to `15:45 IST` on closure date so live open positions never leak).

#### 5. `channels/{channelId}/rollups/{windowId}`: 3-line reality curves, `INR 1,00,000` rupee simulator, 5-badge scorecard, and `O(K)` cohort isolation
Every fixed window document (`7d`, `30d`, `90d`, `Q1`..`Q4`, `last_100_trades`) and `rollups/equity_curve` packs the complete consumer scorecard into **1 single Firestore document read** (`7,437` bytes = `7.26 KB` for 90 days, well below `12 KB` and `0.71%` of Firestore's `1 MiB` limit):

1. **Three-Line Reality Comparison (`0..D` daily cumulative arrays + lag sensitivity):**
   * `line1_claimed_cum_pnl` (`array<number>`): `t+0` admin-typed entry and exit prices with zero slippage, zero brokerage, and zero taxes.
   * `line2_realistic_60s_cum_net_pnl` (`array<number>`): `t+60s` default retail human execution lag plus half-spread slippage, flat `INR 20` brokerage, and April 2026 `0.15%` option sell STT, accompanied by `lag_sensitivity_net_pnl_inr: { t_plus_30s, t_plus_60s, t_plus_180s }`.
   * `line3_took_and_forgot_1515_cum_net_pnl` (`array<number>`): `"Took Tip & Forgot"` curve entering at `t+60s`, ignoring mid-day chat exit pings, and holding passively to **`15:15 IST`** intraday auto-square-off or **`15:29 IST`** Tuesday/Thursday expiry settlement.
2. **`"What Your INR 1,00,000 Actually Became"` Rupee Simulator (`rupee_simulator_100k`):**
   * `starting_inr` (`100000.0`), `claimed_ending_inr`, `realistic_60s_ending_inr`, `took_and_forgot_ending_inr`.
   * Exact additive rupee drag waterfall: `lag_and_slippage_loss_inr`, `brokerage_and_statutory_tax_burn_inr`, and `missed_chat_exit_and_theta_loss_inr`, reconciling `claimed_ending_inr - lag_and_slippage_loss_inr - brokerage_and_statutory_tax_burn_inr == realistic_60s_ending_inr` and `realistic_60s_ending_inr - missed_chat_exit_and_theta_loss_inr == took_and_forgot_ending_inr` to `INR 0.00`.
3. **Telegram Channel Forensic Red-Flag Scorecard (`forensic_scorecard`) and Options Danger Counts (`options_danger_counts`):**
   * `badge_1_edit_delete_rate_pct` (`number`): `(retroactive_edits + deleted_signals) / total_signals * 100`.
   * `badge_2_fake_price_mismatch` (`map`): `{ fake_price_pct, mean_entry_inflation_inr }`.
   * `badge_3_no_sl_hero_zero_ratio_pct` (`number`): `(missing_sl + hero_zero + averaging_down_no_sl) / total_signals * 100`.
   * `badge_4_brokerage_burn_index` (`map`): `{ tax_and_brokerage_burn_pct_of_100k, calls_per_trading_day, has_affiliate_demat_link }`.
   * `badge_5_scam_and_impersonation_flags` (`map`): `{ apk_count, private_upi_count, vip_paywall_domains, sebi_status: "UNREGISTERED" | "REGISTRY_MATCH" | "SEBI_IMPERSONATION_MISMATCH" }` covering `cosmofeed.com`, `rigi.club`, `tagmango.com`, `superprofile.bio`, and `rpy.club`, plus non-`@valid` personal UPI handles violating SEBI Circular `SEBI/HO/DEPA-II/DEPA-II_SRG/P/CIR/2025/86`.
   * `unparsed_media_call_rate_pct` (`number`): Share of channel posts carrying voice/photo/video/sticker calls without parseable text captions in the text-first MVP.
   * `options_danger_counts` (`map`): `{ stock_option_physical_trap_count, btst_gap_sl_count, otm_expiry_wipeout_count, missing_expiry_quarantine_count, disqualified_forwarded_count, averaging_down_no_sl_count, illiquid_strike_rejected_count }`.
4. **Worker 3 `C_denom(W)`, peak-relative `MaxDrawdownPct(W)`, and 3-line `O(K)` pre-join carry exclusion:**
   * For any window `W = [L, R]`, the embedded segment tree returns `MaxDrawdownINR(W)` and `C_denom(W) = max(100000.0, max_{d in L..R} daily_peak_open_cap[d])` (`INR 156,780.00` on 8-slot spam days) in `O(log D)`, while an in-memory scan of the `[L - 1 .. R]` float slice (`< 10` microseconds) computes exact rebased peak-relative `MaxDrawdownPct(W)`.
   * At link creation `t_join`, `users/{uid}/channel_links/{channelId}` snapshots `join_cum_3line` `(claimed, realistic_60s, forgot_1515)` plus `pre_join_open_3line_by_trade: map<tradeId, [V_claimed, V_real60, V_forgot]>` for only the `K` active non-closed signals with `signal_ts < t_join` (`K in 0..5`). Subtracting `sum_{j in O(t_join)} (V_j(t) - V_j(t_join))` across each of the three tuples guarantees `0.00` pre-join contamination across all three reality curves:
     $$\sum_{m \in S_{\text{user}}} \mathbf{V}_m(t) = \bigl(\mathbf{ChannelCum}(t) - \mathbf{join\_cum\_3line}\bigr) - \sum_{j \in O(t_{\text{join}})} \bigl(\mathbf{V}_j(t) - \mathbf{V}_j(t_{\text{join}})\bigr)$$
   * Once each carry-in trade `j` reaches `CLOSED`, `truepnl-reconciler` freezes its 3-line delta into `settled_carry_3line_inr` on `channel_links/{channelId}`, returning steady-state reads to zero `trades/` lookups.

#### 6. `users/{uid}`, `users/{uid}/channel_links/{channelId}`, and `users/{uid}/secrets/mtproto_session`
* `users/{uid}`: `uid` (`string`), `phone_hash_sha256` (`string | null`), `dpdp_consent_version` (`string`), `dpdp_consented_at` (`timestamp`), `account_status` (`"ACTIVE" | "UNLINKED"`).
* `users/{uid}/channel_links/{channelId}`: `channel_id` (`string`), `joined_at` (`timestamp`), `auth_mode` (`"TIER_A_PUBLIC" | "TIER_C_SCOPED_VIP_MTPROTO"`), `status` (`"ACTIVE" | "REVOKED"`), `join_seq_no` (`int`), `join_cum_net_pnl_inr` (`number`), `join_cum_3line` (`array<number>`), `pre_join_open_mtm_by_trade` (`map<string, number>`), `pre_join_open_3line_by_trade` (`map<string, array<number>>`), `settled_carry_adjustments_inr` (`number`), `settled_carry_3line_inr` (`array<number>`).
* `users/{uid}/secrets/mtproto_session`: `ciphertext_b64` (AES-256-GCM encrypted `StringSession`), `nonce_b64`, `wrapped_dek_b64` (encrypted under Cloud KMS `session-kek`), `kms_key_version` (`string`), `assigned_shard_id` (`string`). Never readable by any client SDK.

### 2.2 Complete `firestore.rules` and least-privilege IAM isolation

```javascript
rules_version = '2';
service cloud.firestore {
  match /databases/{database}/documents {

    function isSignedIn() {
      return request.auth != null;
    }

    function isOwner(uid) {
      return isSignedIn() && request.auth.uid == uid;
    }

    function hasActiveChannelLink(channelId) {
      return isSignedIn()
        && exists(/databases/$(database)/documents/users/$(request.auth.uid)/channel_links/$(channelId))
        && get(/databases/$(database)/documents/users/$(request.auth.uid)/channel_links/$(channelId)).data.status == 'ACTIVE';
    }

    function isPastEmbargo() {
      return 'embargo_until' in resource.data
        && request.time >= resource.data.embargo_until;
    }

    // User profile and channel link metadata: read-only to authenticated owner; all writes via Cloud Run Admin SDK
    match /users/{uid} {
      allow read: if isOwner(uid);
      allow create, update, delete: if false;

      match /channel_links/{channelId} {
        allow read: if isOwner(uid);
        allow create, update, delete: if false;
      }

      // Encrypted MTProto session keys: strictly inaccessible to all browser and mobile clients
      match /secrets/{secretId} {
        allow read, write: if false;
      }
    }

    // Worker pool shard and session lease coordination: strictly server-internal
    match /shard_leases/{shardId} {
      allow read, write: if false;
    }

    // Channel audit metadata and materialized trailing rollups: readable only by linked users, zero client writes
    match /channels/{channelId} {
      allow read: if hasActiveChannelLink(channelId);
      allow create, update, delete: if false;

      match /rollups/{windowId} {
        allow read: if hasActiveChannelLink(channelId);
        allow create, update, delete: if false;
      }

      // Raw events block client reads when noforwards == true to protect VIP copyright, and enforce post-market embargo
      match /message_events/{eventId} {
        allow read: if hasActiveChannelLink(channelId)
          && isPastEmbargo()
          && resource.data.noforwards == false;
        allow create, update, delete: if false;
      }

      match /signals/{signalId} {
        allow read: if hasActiveChannelLink(channelId) && isPastEmbargo();
        allow create, update, delete: if false;
      }

      match /trades/{tradeId} {
        allow read: if hasActiveChannelLink(channelId)
          && resource.data.execution_status == 'CLOSED'
          && isPastEmbargo();
        allow create, update, delete: if false;
      }
    }

    // Default deny on all unmatched paths
    match /{document=**} {
      allow read, write: if false;
    }
  }
}
```

**Rule billing, `noforwards` copyright isolation, and IAM defense-in-depth:** Firestore charges one dependent document read for `get()` evaluation per request, even when denied, and caps rule lookups at 10 per single-document or query request. Because `exists()` and `get()` on the same `channel_links/{channelId}` path hit Firestore's per-request rule cache, each direct client query incurs 1 extra read. Setting `resource.data.noforwards == false` on `message_events` ensures protected VIP media and verbatim prose cannot be scraped by client SDKs while still letting `truepnl-web` serve derived statistics and cryptographic `event_sha256` proofs. Because standard GCP IAM roles for Firestore (`roles/datastore.user`) apply at the database level and include `datastore.entities.delete`, TrueP&L binds custom IAM roles per service account:

* `sa-ingestor`, `sa-processor`, and `sa-reconciler` receive custom role `projects/truepnl-prod/roles/archiveWriter` containing only `datastore.entities.get`, `datastore.entities.list`, `datastore.entities.create`, and `datastore.entities.update`. Hard deletion of any Firestore document is blocked at the GCP IAM control plane for all pipeline workloads.
* `sa-web` receives `roles/datastore.viewer` (`get` and `list` only) for read queries, while DPDP account erasure invokes an isolated internal endpoint running under `sa-dpdp-eraser`, whose audited code path deletes only `users/{uid}` subtrees.

### 2.3 Firestore single-document throughput and transaction contention analysis

Appending an event to `channels/{channelId}/message_events/{eventId}` runs a Firestore transaction that reads `channels/{channelId}`, verifies `eventId` does not yet exist, increments `latest_seq_no`, chains `prev_event_hash`, creates the new event document, and updates `latest_event_hash` on `channels/{channelId}`.

* **Removal of the legacy 1-write-per-second ceiling:** Google Cloud officially removed the historical soft rule of 1 write per second per document from Cloud Firestore documentation following storage-engine concurrency upgrades. Single-document throughput is now bounded by transaction lock contention and secondary index fanout rather than a static 1 Hz timer.
* **Why per-channel chaining has zero cross-channel contention:** Every channel maintains an independent hash chain rooted at its own `channels/{channelId}` document. Even a high-volume F&O Telegram channel posts 20 to 80 messages across a 6.25-hour trading session, averaging `0.001` to `0.004` writes per second on that channel's head document, with peak bursts rarely exceeding 2 messages per second. One thousand channels posting simultaneously hit 1,000 disjoint `channels/{channelId}` documents in parallel with zero shared-lock contention.
* **Eliminating index hot-spotting:** Sequential timestamps (`server_ingested_at`) can create tablet hotspots only when indexed across a global collection group at high write rates. TrueP&L disables collection-group indexes on `message_events` and indexes `(seq_no ASC)` strictly at single-channel collection scope, keeping write latency below 25 ms p99.

### 2.4 External WORM anchor via Cloud Storage Bucket Lock

Firestore Point-in-Time Recovery (7-day window) and custom IAM roles stop application bugs and compromised worker containers, yet a rogue GCP Organization Administrator or Project Owner holds `iam.roles.update` and could theoretically grant themselves delete permissions in Firestore, purge a losing trade, and recompute a channel's local SHA-256 chain.

TrueP&L closes this insider-tamper gap at `00:05 IST` every day inside `truepnl-reconciler`:

1. Read `(channel_id, latest_seq_no, latest_event_hash)` across all active channels sorted lexicographically by `channel_id`.
2. Build an RFC 6962 domain-separated SHA-256 Merkle tree (`0x00` byte prefix on canonical leaf JSON, `0x01` byte prefix on internal `left || right` nodes) so second-preimage tree-splicing attacks fail mathematically.
3. Write the signed manifest (`date_ist`, `merkle_root`, channel count, and per-channel leaf tips) to `gs://truepnl-worm-anchors-prod/daily/YYYY-MM-DD.json` in `asia-south1`, configured with a permanently **Locked Retention Policy** (`gcloud storage buckets update gs://truepnl-worm-anchors-prod --retention-period=5y` followed by `--lock-retention-policy`, matching SEBI Regulation 25(2)'s 5-year record-retention horizon).
4. Once locked, Google Cloud Storage enforces Cohasset-assessed WORM immutability and places an automatic deletion lien on the GCP project. Not even the GCP Organization Administrator can delete the object, shorten the 5-year retention clock, or delete the project. Mirroring the 64-byte daily `merkle_root` to a public Git transparency repository lets any trader or court verify channel history offline with an `O(log C)` inclusion proof.

---

## 3. India legal and regulatory audit

### 3.1 The #1 SEBI legal landmine: live call redistribution, market data rules, finfluencer association, and PaRRVA

TrueP&L's sharpest existential risk is regulatory misclassification by SEBI rather than cloud engineering. Six primary SEBI instruments govern this boundary:

1. **SEBI (Research Analysts) Regulations, 2014, amended by the Third Amendment Regulations effective December 16, 2024:** Regulation 3(1) prohibits any person from acting as a research analyst or publishing/distributing research services without a valid `INH` certificate. The December 2024 amendments expanded "research services" to cover **trading calls**, **stop-loss targets**, **price targets**, and **model portfolios**, and defined "consideration" broadly to cover any direct or indirect economic benefit, including SaaS subscriptions, ad revenue, or referral fees, even if the calls themselves appear free.
2. **SEBI (Investment Advisers) Regulations, 2013, amended by the Second Amendment Regulations effective December 16, 2024:** Regulation 3(1) restricts personalized securities advice to registered `INA` holders.
3. **SEBI Finfluencer and Association Framework:** Governed by Regulation 16A and Regulation 16B of the SEBI Intermediaries Amendment Regulations effective August 29, 2024, Circular `SEBI/HO/MIRSD/MIRSD-PoD-1/P/CIR/2024/143` dated October 22, 2024, and Clarification Circular `SEBI/HO/MIRSD/MIRSD-PoD-1/P/CIR/2025/11` dated January 29, 2025. These provisions bar SEBI-regulated entities and brokers from any monetary, referral, or IT association with unregistered persons giving stock tips or making unverified return claims. The January 29, 2025 circular also closed the investor-education loophole by prohibiting educators from using live stock prices, mandating a **three-month market price lag** whenever specific securities are discussed for educational purposes.
4. **SEBI Real-Time Market Price Data Sharing Circular (`SEBI/HO/MRD/MRD-PoD-3/P/CIR/2024/56` dated May 24, 2024):** Prohibits stock exchanges, clearing corporations, and registered brokers from sharing real-time market price data with unregulated third-party platforms, including virtual trading, paper-trading, or fantasy apps, and mandates at least a `T+1` day lag where market prices are displayed for investor awareness.
5. **SEBI PaRRVA Framework:** Governed by Circular `SEBI/HO/MIRSD/MIRSD-PoD/P/CIR/2025/51` dated April 4, 2025, CareEdge Ratings and NSE PaRRVA Data Centre recognition on December 5, 2025, and Operational Circular `HO/38/14/(4)2026-MIRSD-POD/I/10557/2026` dated April 29, 2026. Establishes **PaRRVA** as the exclusive statutory institution authorized to issue SEBI-recognized risk-and-return verification credentials for registered intermediaries advertising performance.
6. **SEBI Validated `@valid` UPI Handle Circular (`SEBI/HO/DEPA-II/DEPA-II_SRG/P/CIR/2025/86`, effective October 1, 2025):** Mandates structured NPCI-verified `.ra@valid` and `.ia@valid` UPI handles for SEBI-registered Research Analysts and Investment Advisers collecting client fees. Any channel soliciting VIP fees via personal `@okaxis`, `@ybl`, `@paytm`, or unregulated creator-monetization storefronts (`cosmofeed.com`, `rigi.club`, `tagmango.com`, `superprofile.bio`, `rpy.club`) triggers `PRIVATE_UPI_COLLECTION` and `VIP_PAYWALL_TRAP` forensic warnings.

> [!CAUTION]
> **Fatal product trap to avoid:** If TrueP&L ingests `"BUY NIFTY 24500 CE @ 120, SL 95, TGT 160"` at `09:32 IST` and displays that open actionable trade or live NSE option ticks on TrueP&L's dashboard in real time, or publishes a public "Top 10 Highest-Return Telegram Channels" directory, SEBI can prosecute TrueP&L for unauthorized distribution of unregistered trading calls under the amended RA Regulations, unlicensed real-time price feed usage under Circular `CIR/2024/56`, indirect promotion of unregistered tipsters under Regulation 16A, and PaRRVA credential infringement.

### 3.2 Mandatory product and legal guardrails across MVP and Phase 2

TrueP&L operates legally as a **User-Initiated Consumer Analytics & Fraud-Audit Utility** by enforcing five hard product invariants in code and database rules:

1. **Hard real-time trade and market-data embargo (`embargo_until`):** TrueP&L never displays live open calls, active tickers, option strikes, entry levels, stop-losses, targets, or live exchange price ticks during market hours (`09:15 IST` to `15:30 IST`). Individual trade rows and raw message records remain embargoed at both the API layer and `firestore.rules` until post-market closure (`15:45 IST` for closed intraday trades, `15:45 IST` on closure date for positional trades, and `T+1` EOD UDiFF Bhavcopy settlement for public Derived Data rollups under `SEBI/HO/MRD/MRD-PoD-3/P/CIR/2024/56`). During market hours, a user sees only non-price Derived Data: trailing 3-line rupee outcomes, peak-relative max drawdown `%`, statutory tax and brokerage burn, and forensic red-flag badges.
2. **MVP `@TruePnLBot` `"Forward-a-Tip"` non-advisory intraday masking:** When a user forwards a single Telegram post to `@TruePnLBot` (`POST /v1/webhooks/telegram-bot` on `truepnl-web`, zero MTProto login):
   * **Historical or post-`15:45 IST` closed call:** Returns the complete 5-second retrospective audit card showing verified exchange LTP at `forward_date`, `t+60s` Realistic fill, `15:15 IST` or `15:29 IST` `"Took Tip & Forgot"` rupee result, and forensic danger flags.
   * **Active intraday open call (`09:15 IST` to `15:30 IST`):** Enforces SEBI RA and `CIR/2024/56` non-advisory masking by withholding live LTPs, price targets, stop-losses, and buy/sell trade validation. The bot returns strictly structural hazard warnings (`STOCK_OPTION_PHYSICAL_DELIVERY_TRAP`, `MISSING_EXPIRY_DATE`, `HERO_ZERO_LOTTERY`, `SEBI_IMPERSONATION_MISMATCH`, `PRIVATE_UPI_COLLECTION`, or historical channel `Fake-Price Mismatch` percentage).
3. **Phase 2 `"Check Before You Pay"` `@handle` lookup guardrails:** Powered by the `truepnl-ingestor` Managed Reader Pool, public lookup requires an exact `@handle` query (zero "Top Performing Channels" leaderboard or discovery directory), sets `X-Robots-Tag: noindex` HTTP headers, serves post-`15:45 IST` / `T+1` historical archive rollups only, and strips all outbound `cosmofeed.com`, `rigi.club`, `tagmango.com`, `superprofile.bio`, `rpy.club`, broker, and Telegram invite URLs.
4. **Zero affiliate or tipster monetization (`Regulation 16A` compliance):** TrueP&L collects zero referral fees from channel admins and zero demat/brokerage affiliate commissions.
5. **Explicit non-PaRRVA statutory disclaimer and SEBI registry cross-check:** Every audit view, `@TruePnLBot` card, and exported report carries a fixed statutory notice: *"Simulated paper-trade audit of historical messaging claims using standardized NSE and BSE lot sizes, brokerage, STT, and slippage rules. TrueP&L is an independent consumer fraud-detection software utility, NOT a SEBI-registered Research Analyst (INH), Investment Adviser (INA), or SEBI-recognized Past Risk and Return Verification Agency (PaRRVA). Nothing on this platform constitutes investment advice or a recommendation to buy, sell, or follow any channel."* Whenever a channel bio cites an `INH` or `INA` number, TrueP&L cross-checks the string against SEBI's official Recognised Intermediaries registry and displays `"UNREGISTERED"`, `"SEBI_IMPERSONATION_MISMATCH"`, or `"REGISTRY_MATCH"`.

### 3.3 DPDP Act, 2023 and DPDP Rules, 2025 compliance

Under India's **Digital Personal Data Protection Act, 2023**, Act No. 22 of 2023, and MeitY's notified **DPDP Rules, 2025** dated November 13, 2025, Consent Manager provisions take effect on November 13, 2026 and full Data Fiduciary operational enforcement takes effect on May 13, 2027, backed by Schedule penalties up to INR 250 crore for security safeguard failures. TrueP&L acts as a **Data Fiduciary** for user identity records, channel-membership links, and Tier C delegated MTProto session keys:

* **Mumbai data residency in `asia-south1`:** All Firestore databases, Cloud Run worker pools, Secret Manager secrets, Cloud KMS keys, and WORM Cloud Storage buckets reside strictly inside `asia-south1` in Mumbai, satisfying Section 16 cross-border restriction readiness.
* **Section 5 and Section 6 itemized notice and granular consent:** Prior to Tier C Telegram QR linking via `auth.exportLoginToken`, TrueP&L presents a standalone plain-language notice in English and Hindi disclosing that Telegram registers the link as a secondary device under `Settings > Devices`. The notice enumerates exact data collected, namely selected channel IDs and a KMS-wrapped session token, exact purpose, Grievance Officer contact details, and one-click revocation. Security and access audit logs are retained for 1 year per Rule 8 safeguards.
* **Strict purpose limitation in socket-layer Zero-DM Firewall:** `truepnl-ingestor` sets `client.session.save_entities = False` and drops all `PeerUser` 1-to-1 DMs, `PeerChat` basic groups, contact lists, and unlinked channels at the raw MTProto update filter before deserialization.
* **Cloud KMS envelope encryption and cryptographic erasure on unlink under Section 6(4) and Section 8(7):** Each Tier C `StringSession` is encrypted with a unique per-user 256-bit AES-GCM Data Encryption Key `DEK`, and that `DEK` is wrapped by Cloud KMS key `projects/truepnl-prod/locations/asia-south1/keyRings/user-auth/cryptoKeys/session-kek`. When a user clicks **Unlink Telegram**, `truepnl-web` executes an atomic four-step erasure:
  1. Acquire the session lease and dispatch `auth.LogOutRequest()` over MTProto so Telegram invalidates the server-side authorization key immediately.
  2. Delete `users/{uid}/secrets/mtproto_session`, destroying the user's unique wrapped `DEK` so any residual ciphertext inside Firestore's 7-day PITR window becomes cryptographically undecryptable.
  3. Delete `users/{uid}` PII and mark `channel_links` erased, promoting a standby watcher if other subscribers audit that VIP channel.
  4. Retain `channels/{channelId}/message_events` intact: broadcast trading calls contain zero user PII, preserving channel hash-chain continuity for remaining subscribers.

### 3.4 Criminal and civil defamation defense under BNS Section 356

Exposing a Telegram channel whose advertised "+340% monthly profit" drops to "-18.4% net after STT, brokerage, and 11 deleted stop-loss calls" invites legal intimidation and criminal defamation complaints under **Section 356 of the Bharatiya Nyaya Sanhita, 2023**, as well as civil defamation suits. Section 356 replaced IPC Sections 499 and 500 on July 1, 2024 as a non-cognizable, bailable offense punishable by up to 2 years simple imprisonment, fine, or community service.

Because TrueP&L generates analytical P&L figures and tamper metrics rather than acting as a passive message conduit, **Section 79 safe harbor under the Information Technology Act, 2000 is not a complete shield** for TrueP&L's own computed metrics. TrueP&L therefore relies on four affirmative defenses:

1. **BNS Section 356(1) Exception 1 and Civil Justification by Truth:** Truth is a complete defense to civil defamation in India, and truth published for the public good is the primary statutory exception under BNS Section 356(1). Protecting retail investors from falsified return claims directly serves SEBI's investor-protection mandate.
2. **BNS Section 356(1) Exceptions 3, 6, and 10 on public performance and public caution:** Commercial trading channels soliciting subscribers submit their public calls to public judgment. Objective statistical evaluation of those calls in good faith falls squarely within Exceptions 6 and 10.
3. **Factual telemetry language, zero subjective accusations:** The UI never labels a person `"Scammer"`, `"Fraudster"`, or `"Criminal"`. Instead, it states strictly provable mathematical facts: `"14 messages edited after initial post; 6 losing calls deleted; simulated net return -0.52% on INR 1,56,780 peak concurrent capital after INR 14,320 statutory taxes and brokerage under published methodology v1.0"`.
4. **Cryptographic proof drawer and automated right-of-reply (`DISPUTED_PARSE`):** Every simulated trade links directly to its raw `event_sha256` digests, timestamps, and WORM Merkle proof. A channel administrator can submit a structured parser-dispute ticket on any trade, attaching a transparent `"Admin Disputed Parse"` note and queuing deterministic rule review without deleting the underlying archived message events.

---

## 4. Executable hash-chain, Merkle WORM, and cohort-isolation verification

The self-contained Python 3 verification suite at [verify_hash_chain.py](file:///Users/vasishp/Desktop/Buildathon/research/scripts/verify_hash_chain.py) tests seven invariants:
1. Canonical `tg_{bare_positive_int64}` normalization (`-1001987654321` -> `tg_1987654321`), NFC Unicode normalization across Hinglish/Devanagari/rupee strings, expanded canonical JSON hashing (`pts`, `telegram_date`, `telegram_edit_date`, `reply_to_msg_id`, `grouped_id`, `noforwards`, `verification_tier`, `is_forwarded`, `forward_date`, `forward_from_channel_id`, `forward_from_msg_id`, `media_type`, `sticker_emoji`), and idempotency across `MESSAGE_CREATED`, `MESSAGE_EDITED`, `MESSAGE_DELETED`, `AUDIT_GAP_DETECTED`, and `0_CHANNEL_BIO_UPDATED_{six_hour_slot}_{bio_sha256_prefix12}`.
2. RFC 6962 domain-separated cross-channel daily Merkle root generation and `O(log C)` inclusion proof verification across odd channel counts.
3. Adversarial tamper rejection when (a) `raw_text` is silently edited in Firestore, (b) a losing `MESSAGE_CREATED` row is deleted, and (c) a rogue database admin rewrites an entire local channel chain from scratch and tries to pass the WORM-anchored daily Merkle root check.
4. Exact alignment with Worker 3's concurrency-spam denominator `C_denom(W) = max(100000.0, max_{d in W} daily_peak_open_cap[d])` (`INR 156,780.00` on 8-slot spam days) and peak-relative `MaxDrawdownPct(W)` across all `4,095` `[start_day, end_day]` windows from 1 Firestore rollup document (`5,271` bytes), matching the `O(N^2)` brute-force oracle `100.0%`.
5. Exact mid-day `11:42 IST` channel-link isolation freezing pre-join morning closed profits (`+INR 3,100.00`).
6. Exact `O(K)` (`K = 3`) exclusion of pre-join active open trades (`09:30 IST` open Trade A closing at `14:20 IST` for `+INR 5,000`), pre-join `PENDING_ENTRY` orders (`10:50 IST` filling at `12:15 IST` for `+INR 2,200`), and multi-day positional carry-in swings (`+INR 6,400`), proving `since_user_joined` equals `-INR 1,200.00` (`1.20%` peak-relative MDD, `0.00` contamination vs `+INR 9,700.00` naive delta).
7. Tamper-evident chaining and 6-hour-slot poll-retry idempotency of `CHANNEL_BIO_UPDATED` (catching a rogue edit scrubbing a fake `INH000099999` SEBI ID from an earlier bio snapshot), `is_forwarded=True` split-group calls (`forward_from_msg_id=8804`), and `VOICE`/`STICKER` media (`unparsed_media_call_rate_pct = 66.67%`), plus a unified 90-day 3-line reality curve + `INR 1,00,000` Rupee Simulator + 5-Badge Forensic Scorecard document serializing to `7,437` bytes (`< 12 KB`) and matching the 3-line `O(K)` `since_user_joined` oracle `100.0%`.

### Verified execution output

```text
$ python3 /Users/vasishp/Desktop/Buildathon/research/scripts/verify_hash_chain.py
=== TrueP&L Append-Only Hash Chain, Merkle & Cohort Verification Suite ===
[PASS] Test 1: Canonical `tg_1987654321` + NFC + pts/noforwards/gap idempotency (events=5, head=18c427f430ae6b3b...)
[PASS] Test 2: RFC 6962 daily Merkle root & O(log C) proofs verified (channels=5, root=b9baac04bf922251...)
[PASS] Test 3a (Adversarial DB text edit blocked): Content SHA-256 mismatch at seq_no=2: stored a17920e4f13a..., recomputed 26a8f6397428...
[PASS] Test 3b (Adversarial DB row deletion blocked): Sequence gap at position 2: found seq_no=3
[PASS] Test 3c (Rogue admin full chain rewrite defeated by WORM Merkle root): local_chain_valid=True, worm_merkle_valid=False
[PASS] Test 4: Worker 3 `C_denom(W)` + Peak-Relative `MaxDrawdownPct(W)` (4095/4095 windows matched oracle 100.0% from 1 rollup doc)
       Window [31..90] -> C_denom=INR 156780.00, net_pnl=INR -820.00, ret=-0.52%, mdd=INR 12960.00 (7.92% peak-rel), doc_size=5271 bytes
[PASS] Test 5 (Pre-join closed M1 excluded): morning +INR 3100.00 frozen in join_cum_net_pnl_inr
[PASS] Test 6 (Pre-join open/pending/positional carry-in excluded in O(K), K=3): since_user_joined=INR -1200.00, mdd_pct=1.20% (0.00 contamination vs naive +INR 9700.00)
[PASS] Test 7a (Bio/Forward/Voice/Sticker hash chain): bio scrub blocked, fwd_origin=tg_9988776655, unparsed_media=66.67%
[PASS] Test 7b (3-Line ₹1L Simulator + 5-Badge Scorecard < 12 KB): Claimed=INR 153690, Realistic60s=INR 66460, Forgot1515=INR 39290, doc_size=7437 bytes (< 12288 B), 3-line O(K) match=100.0%
=== ALL VERIFICATION CHECKS PASSED (EXIT 0) ===
```

---

## 5. Primary-source verification ledger and cross-workstream contracts

| Claim or technical specification | Primary source | Date | Confidence |
| :--- | :--- | :--- | :--- |
| Cloud Run Worker Pools GA, non-HTTP lifecycle, manual scaling (`gcloud run worker-pools deploy`), 10s `SIGTERM` grace period | [Cloud Run Documentation](https://cloud.google.com/run/docs/overview/what-is-cloud-run) | Apr 2026 | `Verified` |
| `asia-south1` Mumbai Tier 1 Cloud Run pricing (`$0.000024`/vCPU-s request-billed, `$0.000018`/vCPU-s instance-billed, `180k`/`240k` free vCPU-s) | [Cloud Run Pricing](https://cloud.google.com/run/pricing) | 2025-2026 | `Verified` |
| Cloud Firestore `asia-south1` Native pricing (`$0.03`/100k reads, `$0.09`/100k writes, `$0.15`/GiB-mo) and removal of rigid 1 write/sec doc rule | [Cloud Firestore Pricing](https://cloud.google.com/firestore/pricing) | 2025-2026 | `Verified` |
| Firestore Security Rules `get()`/`exists()` 1-read billing, 10-call limit, and database-scoped IAM granularity | [Firestore Security Rules](https://firebase.google.com/docs/firestore/security/get-started) | 2025-2026 | `Verified` |
| Cloud Storage Bucket Lock irreversible WORM retention, project deletion lien, and `$0.020`/GiB-mo `asia-south1` Standard rate | [Cloud Storage Bucket Lock](https://cloud.google.com/storage/docs/bucket-lock) | 2025-2026 | `Verified` |
| Cloud NAT (`$0.0014`/hr/instance up to `$0.044`/hr, `$0.045`/GiB, `$0.005`/hr static IPv4) and Cloud KMS (`$0.06`/key, `$0.03`/10k ops) | [Cloud VPC Pricing](https://cloud.google.com/vpc/pricing), [Cloud KMS Pricing](https://cloud.google.com/kms/pricing) | 2025-2026 | `Verified` |
| SEBI Real-Time Market Price Data Ban for Virtual Trading Platforms (`SEBI/HO/MRD/MRD-PoD-3/P/CIR/2024/56`, `T+1` lag mandate) | [SEBI Circulars Archive](https://www.sebi.gov.in/) | May 24, 2024 | `Verified` |
| SEBI RA Third Amendment and IA Second Amendment expanding "research services" to trading calls, stop-losses, and indirect consideration | [SEBI Regulations Portal](https://www.sebi.gov.in/) | Dec 16, 2024 | `Verified` |
| SEBI Finfluencer and Association Circulars `SEBI/HO/MIRSD/MIRSD-PoD-1/P/CIR/2024/143` and `.../2025/11` (Reg 16A, 3-month price lag for education) | [SEBI Circulars Archive](https://www.sebi.gov.in/) | Oct 22, 2024 & Jan 29, 2025 | `Verified` |
| SEBI PaRRVA Framework Circular `SEBI/HO/MIRSD/MIRSD-PoD/P/CIR/2025/51`, CareEdge + NSE PDC recognition, and April 29, 2026 operational circular | [SEBI Circulars Archive](https://www.sebi.gov.in/) | Apr 4, 2025 & Apr 29, 2026 | `Verified` |
| SEBI Validated `@valid` UPI Handle Circular `SEBI/HO/DEPA-II/DEPA-II_SRG/P/CIR/2025/86` (`.ra@valid` and `.ia@valid` mandate) | [SEBI Circulars Archive](https://www.sebi.gov.in/) | Effective Oct 1, 2025 | `Verified` |
| DPDP Act, 2023 (Sections 5, 6, 8, 12, 16; INR 250 Cr max penalty) and notified DPDP Rules, 2025 (18-month compliance deadline May 13, 2027) | [MeitY DPDP Framework](https://www.meity.gov.in/) | Aug 11, 2023 & Nov 13, 2025 | `Verified` |
| Bharatiya Nyaya Sanhita, 2023 Section 356 criminal defamation exceptions (Exception 1 truth for public good, Exceptions 3, 6, 10) | [India Code BNS 2023](https://www.indiacode.nic.in/) | Jul 1, 2024 | `Verified` |

### Cross-workstream interface contracts

* **Handshake with Worker 2 (`02_telegram_ingestion_and_tos.md`):** `channel_id` normalizes to `"tg_{bare_positive_int64}"` (`"tg_1987654321"`). `truepnl-ingestor` runs on a 4-instance Cloud Run Worker Pool in `asia-south1` routing through Direct VPC Cloud NAT static IPv4 allowlist IPs into Static Indian ISP SOCKS5 proxies (`$6.00`/mo prototype; `$90.00`/mo production), enforcing `shard_leases/{shardId}` with monotonic `fencing_token` and mandatory **10-second socket-drain cooldown** on takeover. `message_events` hashes `pts`, `telegram_date`, `telegram_edit_date`, `reply_to_msg_id`, `grouped_id`, `noforwards`, `is_forwarded`, `forward_date`, `forward_from_channel_id`, `forward_from_msg_id`, `media_type`, `sticker_emoji`, and `verification_tier` (`LIVE_STREAM_VERIFIED`, `GAP_RECOVERED_BACKFILL`, `HISTORICAL_BACKFILL_UNWITNESSED`, `BOT_FORWARD_SPOT_CHECK`, `BOT_FORWARD_UNATTESTED_ORIGIN`) across `MESSAGE_CREATED`, `MESSAGE_EDITED`, `MESSAGE_DELETED`, `AUDIT_GAP_DETECTED`, and `0_CHANNEL_BIO_UPDATED_{six_hour_slot}_{bio_sha256_prefix12}`, and blocks client SDK reads whenever `noforwards == true`.
* **Handshake with Worker 3 (`03_market_data_and_quant_engine.md`):** Aligned on the 8-step IST operational clock (`09:14` master sync, `09:15` `BTST_GAP_THROUGH_SL` open check, `15:00` pending intraday order cutoff, `15:15` intraday MIS square-off, `15:29` Tuesday/Thursday expiry settlement, `15:31` EOD 3-line & 5-badge rollup, `15:45` embargo lift, `00:05` WORM Merkle anchor), `execution_status` literals (`UNEXECUTABLE_MISSING_EXPIRY`, `ILLIQUID_STRIKE_REJECTED`), `ancillary_dp_rms_inr` in `trades/{tradeId}.cost_breakdown`, 3-line reality curves (`Claimed`, `Realistic t+60s`, `Took & Forgot 15:15 IST`), `INR 1,00,000` Rupee Simulator, auto-expanding `C_denom(W)` + peak-relative `MaxDrawdownPct(W)`, and 3-line `O(K)` `pre_join_open_3line_by_trade` cohort isolation (`7,437` bytes per 90d rollup).
* **Handshake with Worker 4 (`04_gemini_parser_and_scam_defense.md`):** `truepnl-processor` consumes Pub/Sub events idempotently, feeds 5-badge forensic counters (`badge_1` through `badge_5` + `unparsed_media_call_rate_pct` + `options_danger_counts`), enforces intraday non-advisory masking on MVP `@TruePnLBot` `"Forward-a-Tip"` responses, stamps `embargo_until` (`15:45 IST` post-market) across `signals` and `trades`, and preserves `DISPUTED_PARSE` right-of-reply annotations without mutating archived events.
