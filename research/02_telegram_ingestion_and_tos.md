# Telegram ingestion, authentication, and Terms of Service architecture

## 1. Interrogation of the user ingestion premise

### 1.1 Premise under test

The initial product concept proposes the following ingestion workflow:

> "Users link their Telegram account, read-only, and select a specific channel from a dropdown. Cloud service fetches text messages only for that selected channel via the Telegram API."

Auditing this premise against official Telegram specifications at `core.telegram.org` reveals three protocol-level contradictions. Each contradiction requires an explicit architectural boundary before implementation.

| Sub-claim under audit | Audit status | Protocol reality and primary source |
| :--- | :--- | :--- |
| Standard Telegram web login lets TrueP&L list a user's channels and read posts | `Contradicted` | Telegram Login Widget and Mini App `WebAppInitData` return identity fields only, with zero OAuth scopes or session tokens (`core.telegram.org/widgets/login`, `core.telegram.org/bots/webapps`). |
| Official Telegram Bot API can read arbitrary third-party tipster channels | `Contradicted` | A bot receives `channel_post` and `edited_channel_post` updates only when a channel owner adds the bot as a channel administrator, and Bot API emits zero deletion webhooks for channels (`core.telegram.org/bots/api`). |
| Telegram offers a protocol-enforced "read-only, single-channel" user token | `Contradicted` | MTProto user sessions register as full secondary devices under `account.getAuthorizations` with zero OAuth scope parameters; read-only and single-channel isolation exist strictly as application-enforced code boundaries (`core.telegram.org/api/auth`). |
| Cloud Run instances can directly log in and share MTProto user sessions | `Contradicted` | In-chat OTP codes trigger `400 PHONE_CODE_EXPIRED`, cloud datacenter ASNs trigger `420 FLOOD_WAIT_X` and session freezes, and two containers opening the same `StringSession` trigger `406 AUTH_KEY_DUPLICATED` (`core.telegram.org/api/errors`, `docs.telethon.dev`). |

### 1.2 Defect 1: Identity-only OAuth versus Bot API admin barriers versus MTProto client sessions

Telegram exposes three distinct developer interfaces, and conflating them breaks system design:

- **Telegram Login Widget (`oauth.telegram.org`).** When a user clicks "Log in with Telegram" on a web page, the browser callback receives at most seven fields: `id`, `first_name`, `last_name`, `username`, `photo_url`, `auth_date`, and `hash`. The backend verifies authenticity by sorting all fields except `hash` alphabetically into newline-delimited `key=value` pairs and checking `HMAC-SHA256(data_check_string, SHA256(bot_token)) == hash`. Telegram returns no bearer token, no refresh token, and no RPC permission to query `messages.getDialogs` or `messages.getHistory`.
- **Telegram Mini Apps (`Telegram.WebApp.initData`).** Mini Apps running inside the Telegram client receive `user`, `chat_instance`, `chat_type`, `auth_date`, and `hash`, verified via `HMAC-SHA256(data_check_string, HMAC-SHA256("WebAppData", bot_token))`. Like the Login Widget, `initData` proves caller identity only and grants zero read access to the user's subscribed channels.
- **Telegram Bot API (`api.telegram.org`).** A bot receives `channel_post` and `edited_channel_post` updates only inside channels where an existing owner explicitly promotes the bot to `ChatMemberAdministrator`. Unaffiliated finfluencers and paid F&O signal operators will not grant administrator access to an independent auditing bot. Even when added as an administrator, the Telegram Bot API `Update` schema omits channel deletion events entirely. The `deleted_business_messages` webhook introduced in Bot API 7.0 applies strictly to 1-to-1 Telegram Business chats, never broadcast channels or supergroups.

**Required design invariant.** Automated non-cooperative channel monitoring requires the Telegram Client API over MTProto, either through platform-managed reader accounts for public channels or through explicit opt-in user sessions for private invite-only channels.

### 1.3 Defect 2: Absence of read-only or single-channel scopes in MTProto

Reading a private channel to which a user subscribes requires creating an MTProto client session with a registered `api_id` and `api_hash` (`core.telegram.org/api/obtaining_api_id`). Authentication completes through either phone OTP (`auth.sendCode` followed by `auth.signIn`, plus `account.getPassword` and `auth.checkPassword` when two-step verification is active) or QR code token exchange (`auth.exportLoginToken` accepted by `auth.acceptLoginToken` on an already logged-in device).

Both authentication methods negotiate a permanent 2048-bit `auth_key` serialized as a `StringSession` in `Telethon` or `GramJS`, or an encrypted database in `TDLib`. Querying `account.getAuthorizations` shows that Telegram records this key as a full logged-in client device via the `Authorization` constructor, visible to the user under `Settings > Devices`.

Inspecting `account.changeAuthorizationSettings` on `core.telegram.org` confirms that Telegram supports only two permission flags per session:

1. `encrypted_requests_disabled` (`flags.0?Bool`), which rejects incoming Secret Chat requests.
2. `call_requests_disabled` (`flags.1?Bool`), which rejects incoming VoIP calls.

Telegram defines no OAuth scope, no read-only session bit, and no channel allowlist at the MTProto protocol layer. An active `StringSession` possesses raw protocol authority to call `messages.getHistory` on `peerUser#59511722` 1-to-1 chats or call `messages.sendMessage` unless the host application blocks those methods.

**Required design invariant.** TrueP&L must never market user-linked MTProto sessions as "Telegram-enforced read-only OAuth." User-facing consent screens must disclose that Telegram links TrueP&L as a secondary device under `Settings > Devices`, and TrueP&L enforces single-channel read-only isolation in auditable ingestion code, hardware-backed KMS encryption, and an instant `auth.logOut#3e72ba19` kill switch.

### 1.4 Defect 3: Cloud datacenter IP bans, `PHONE_CODE_EXPIRED`, `AUTH_KEY_DUPLICATED`, and AI scraping ToS

Running naive per-user MTProto clients on serverless cloud containers triggers four production failure modes:

- **In-chat OTP invalidation (`400 PHONE_CODE_EXPIRED`).** When an app calls `auth.sendCode`, Telegram delivers a 5-digit login code from service chat `777000`. If the user types or forwards that raw 5-digit code inside a Telegram bot or Mini App chat, Telegram's automated anti-phishing scanner detects the code in transit and immediately invalidates `phone_code_hash`, raising `400 PHONE_CODE_EXPIRED` (`docs.telethon.dev`). A stateless HTTP load balancer that routes `auth.sendCode` to Container A and `auth.signIn` to Container B without sharing the exact unregistered `auth_key` and datacenter migration state (`PHONE_MIGRATE_X`) also triggers `400 PHONE_CODE_EXPIRED` or `PHONE_CODE_INVALID`.
- **Cloud datacenter ASN abuse scoring.** Public cloud Autonomous System Numbers such as Google Cloud (`AS15169`, `AS396982`) and AWS (`AS16509`) carry elevated anti-spam risk scores inside Telegram's abuse engine. Initiating fresh user logins or opening dozens of MTProto sockets from shared `asia-south1` or `us-central1` NAT IPs triggers multi-hour `420 FLOOD_WAIT_X` blocks, `unconfirmed` session quarantines via `updateNewAuthorization`, or `401 AUTH_KEY_UNREGISTERED` session terminations. Accounts registered on virtual VoIP numbers face near-immediate suspension (`docs.telethon.dev`).
- **Concurrent container socket collisions (`406 AUTH_KEY_DUPLICATED`).** During Cloud Run autoscaling or rolling deployments, two container instances can briefly run simultaneously. If two processes connect to Telegram concurrently using the same MTProto `auth_key_id` from separate sockets or IPs, Telegram returns `406 AUTH_KEY_DUPLICATED` (`core.telegram.org/api/errors`) and permanently revokes that authorization key, breaking ingestion until the user logs in again.
- **Telegram API Terms of Service Clause 1.5 on AI training.** Section 1.5 of `core.telegram.org/api/terms` incorporates the *Telegram Terms of Service for Content Licensing and AI Scraping*, prohibiting developers from accessing or aggregating Telegram platform data *"to train, fine-tune or otherwise engage in the development, enhancement or deployment of artificial intelligence, machine learning models and similar technologies"* without explicit consent. Section 1.4 forbids performing actions without user consent or tampering with read and online indicators such as ghost modes. Sections 2.1 through 2.3 require a dedicated `api_id`, prominent disclosure of Telegram API usage, and omitting "Telegram" from the product name unless prefixed by "Unofficial".

**Required design invariant.** TrueP&L must prohibit training, fine-tuning, or dataset harvesting on Telegram messages. All LLM parsing must execute as stateless, zero-data-retention structured extraction on Google Cloud Vertex AI, where enterprise data governance disables foundation model training and prompt logging. Extraction runs strictly on channels requested by users for claim verification, preceded by deterministic regex pre-filters.

---

## 2. Competing ingestion architectures

Following the `architect` discipline, this section evaluates two distinct system shapes across data types, API signatures, module boundaries, state ownership, quantitative resource usage, and failure modes.

### 2.1 Shape 1: Direct per-user cloud MTProto vault

In Shape 1, every TrueP&L user links their personal Telegram account via MTProto. The backend encrypts each user's `StringSession`, queries `messages.getDialogs#a0f4cb4f` filtered to `peerChannel#a2a5371e`, lets the user pick a channel, and keeps a dedicated per-user MTProto listener connected for that user's subscription. Shape 1 is rejected after architectural review.

```python
# Shape 1 sketch: coupled per-user session and listener ownership
@dataclass(frozen=True)
class PerUserSessionRecord:
    truepnl_user_id: str
    telegram_user_id: int
    kms_wrapped_session: bytes
    selected_channel_id: int

class PerUserVaultService:
    async def start_qr_login(self, truepnl_user_id: str) -> tuple[str, str]: ...
    async def list_user_channels(self, truepnl_user_id: str) -> list[dict]: ...
    async def bind_user_listener(self, truepnl_user_id: str, channel_id: int) -> None: ...
```

**Why Shape 1 fails engineering review:**

1. **Violates single-owner state.** If 1,000 TrueP&L users audit the same public channel `@BankNiftyKing`, Shape 1 maintains 1,000 open TCP/MTProto streams receiving 1,000 identical copies of every `updateNewChannelMessage`, racing against Firestore to deduplicate the exact same post.
2. **Prohibitive memory and proxy IP scaling.** A lean `Telethon` `StringSession` with `client.session.save_entities = False` consumes `15 MB` to `25 MB` of idle RSS, with a `20 MB` midpoint, and spikes to `40 MB` to `100 MB` during dialog sync. Supporting 5,000 active users requires `5,000 * 20 MB = 100 GB` of continuous non-throttled Cloud Run Worker Pool RAM across at least twenty-five 4-GiB worker instances running 24/7, plus roughly `1,667` dedicated residential egress IPs at a 3-sessions-per-IP isolation ratio.
3. **Onboarding drop-off and vault liability.** Requiring a user who only wants to verify a public Telegram link such as `https://t.me/NiftySignalsPublic` to scan a "Link Desktop Device" QR code triggers Telegram's full-account access warning. That friction collapses top-of-funnel conversion while accumulating thousands of personal session keys in cloud storage.

### 2.2 Shape 2: Three-tier decoupled ingestion architecture and MVP vs Phase 2 cutline

Shape 2 is the selected design for TrueP&L's strictly Telegram-only roadmap. It separates global channel ingestion ownership, which allows at most one active MTProto reader per `channel_id` across TrueP&L, from user read subscriptions stored as many-to-many rows in Firestore. Each operation follows one canonical path matched to the delivery phase, channel visibility, and content-protection flags:

- **MVP Buildathon Sprint cutline (strictly Telegram-only):**
  1. **Selected-Channel Scoped MTProto Bridge (`TIER_C_SCOPED_VIP_MTPROTO`).** Users link via sticky QR `auth.exportLoginToken`, select one subscribed public or private VIP channel from the sanitized `PeerChannel` dropdown, and stream text messages, reply/forward/edit/delete telemetry, 6-hour channel bio snapshots (`channels.getFullChannel`), and in-band media or sticker attachment headers. MVP skips binary `upload.getFile` media downloads and multimodal Vision/Audio LLM calls while computing the exact **Unparsed Media Call Rate** forensic badge.
  2. **`@TruePnLBot` "Forward-a-Tip" Quick Check (`TIER_B_BOT_FORWARD` zero-login onboarding flow).** Users forward any single Telegram trade tip to `@TruePnLBot` and receive a 5-second forensic check against historical NSE exchange data without linking an account.
- **Phase 2 scale cutline (strictly Telegram-only):**
  1. **Managed Reader Pool (`TIER_A_PUBLIC_POOL`) powering `"Check Before You Pay"` public `@handle` lookup.** Ten aged Telegram Premium service accounts monitor up to `8,000` public finfluencer channels in `400 MB` of RAM so prospective buyers can paste a public `@handle` before paying on Cosmofeed (`cosmofeed.com`, `superprofile.bio`), Rigi (`rigi.club`, `rpy.club`), or TagMango (`tagmango.com`) to inspect pre-archived post-embargo 3-line rupee returns and the 5 Forensic Badges.
  2. **Binary media archival (`upload.getFile` into GCS Bucket Lock) and multimodal parsing.** Enables immediate WORM binary storage on `MESSAGE_CREATED` for Vertex AI Gemini image, chart screenshot, PDF, voice-note, and circular video-note extraction.
  3. **Cross-channel dual-batch CE/PE fingerprinting.** Correlates simultaneous opposing option calls across the `8,000`-channel Managed Reader Pool to expose multi-channel survivor scams.

```mermaid
flowchart TD
    U["TrueP&L User"] -->|"MVP: Forward single tip to @TruePnLBot"| BOT["Cloud Run Service: @TruePnLBot Webhook (MVP)"]
    U -->|"MVP: Opt-in QR channel link"| QR["Cloud Run Service: Sticky QR Auth Coordinator (MVP)"]
    U -->|"Phase 2: Paste public @handle before paying"| API["Cloud Run Service: Check-Before-You-Pay Router (Phase 2)"]

    BOT -->|"MessageOriginChannel + NSE lookup"| NORM["5-Second Quick Check & Intraday Mask (MVP)"]
    NORM -->|"Spot-check audit record"| ARCH["Firestore Append-Only Archive: channels/tg_{id}/message_events"]

    QR -->|"auth.exportLoginToken + KMS wrap"| VAULT["Firestore + Cloud KMS: Scoped Channel Vault (MVP)"]
    VAULT -->|"Elect 1 primary watcher per channel"| REG["Firestore: channel_watchers/tg_{id} (shard 0..15)"]

    API -->|"t.me/s/ pre-check + Tier A pool"| REG

    LEASE["Firestore: shard_leases/{0..15} (30s hb, 90s TTL, 10s drain)"] -->|"Fencing token"| POOL["Cloud Run Worker Pool: truepnl-ingestor"]
    REG -->|"Shard assignment"| POOL
    POOL -->|"Hop 1: Direct VPC Egress + Cloud NAT Static IPv4"| PROXY["Hop 2: Static Indian ISP SOCKS5 Proxy Pool"]
    PROXY -->|"Indian ISP ASN"| TG["Telegram MTProto DCs (DC1-DC5)"]
    POOL -->|"Drop PeerUser/PeerChat at socket layer"| FW["Zero-DM Deserializer Firewall"]
    FW -->|"MVP: headers only / Phase 2: upload.getFile"| GCS["GCS Bucket Lock: Raw Media Archive (Phase 2)"]
    FW -->|"Canonical RawTelegramEvent + Bio Hash"| ARCH
    ARCH -->|"Event trigger / PubSub"| PARSER["Worker 4: Gemini Signal Parser & Worker 3 Quant"]
```

#### MVP onboarding flow 1 and VIP bridge: Selected-channel scoped MTProto bridge (`TIER_C_SCOPED_VIP_MTPROTO`)

In the MVP Buildathon Sprint, the Selected-Channel Scoped MTProto Bridge handles any user-selected Telegram channel, whether public or a private invite-link (`t.me/+<invite_hash>`) paid VIP room where `noforwards = true` blocks bot forwarding. On initial binding, the worker fetches recent text messages, full message/reply/forward headers, in-band media and sticker headers (`gcs_uri = None`, zero binary media download in MVP), and the channel bio (`channels.getFullChannel#8736a09`), then maintains a live MTProto update stream. In Phase 2, public `@username` channels offload automatically to the Tier A Managed Reader Pool so user-linked sessions are reserved strictly for private `noforwards` VIP channels.

- **Two-hop egress contract and ISP proxy cost.** Direct VPC Egress with Cloud NAT reserved Static IPv4s in `asia-south1` still carries Google Cloud datacenter ASNs `AS15169` and `AS396982`, which trigger Telegram anti-abuse throttling if connected directly to Telegram DCs. The `truepnl-ingestor` Worker Pool therefore enforces a two-hop egress path shared with Worker 5 across both MVP and Phase 2. Hop 1 routes outbound TCP from Cloud Run through Direct VPC Egress and Cloud NAT Static IPv4s, which act as the IP-allowlisted source credential authenticating to Hop 2, a Static Indian ISP SOCKS5 Proxy Pool on domestic carrier ASNs such as Reliance Jio `AS55836` or Bharti Airtel `AS24560`. Enforcing a density cap of `2` to `3` active MTProto sessions per ISP IP costs roughly `$6/month` for `3` ISP IPs at MVP prototype scale and `$90/month` for `45` ISP IPs at 1,000-channel scale, ensuring Telegram DCs observe only domestic Indian ISP ASNs.

#### MVP onboarding flow 2: `@TruePnLBot` "Forward-a-Tip" 5-second quick check (`TIER_B_BOT_FORWARD`)

Users who want an instant check on a suspicious Telegram call without linking an account forward the message inside Telegram to `@TruePnLBot`. A stateless Cloud Run Service webhook handles `POST /v1/webhooks/telegram-bot`, verifies the `X-Telegram-Bot-Api-Secret-Token` header, and completes a deterministic four-step pipeline within 5 seconds:

1. **Origin provenance extraction (`0.0s` to `0.3s`).** Inspect Bot API 7.0+ `message.forward_origin`. When `forward_origin` is `MessageOriginChannel`, extract server-attested `chat.id` normalized as `"tg_{bare_id}"`, `chat.title`, `chat.username`, `message_id`, and original Unix publication `date` (`verification_tier = "BOT_FORWARD_SPOT_CHECK"`). Because Telegram's server populates `MessageOriginChannel`, the forwarding user cannot forge the channel identity or original post timestamp. If the message was forwarded from a group (`MessageOriginChat`), an individual (`MessageOriginUser`), or a privacy-hidden account (`MessageOriginHiddenUser`), `@TruePnLBot` assigns reduced provenance (`BOT_FORWARD_UNATTESTED_ORIGIN`) and displays a warning that channel authorship is unverified. If a VIP channel sets `Chat.has_protected_content = true` (`noforwards = true`), Telegram blocks client-side forwarding and `@TruePnLBot` guides the user to the QR-linked MVP bridge.
2. **Structured call and scam parsing (`0.3s` to `2.0s`).** Worker 4 extracts instrument, strike, expiry, claimed entry price, target, stop-loss, and scam indicators such as guaranteed-profit claims, personal UPI handles, or spoofed SEBI registration strings.
3. **Timestamp-pinned market-data forensic check (`2.0s` to `4.2s`).** Worker 3 queries NSE historical 1-minute/tick data at the exact `forward_origin.date` timestamp and computes three metrics:
   - **Exchange LTP at post time (`Fake-Price Mismatch`).** Flags calls where the claimed entry price was never traded or already stale when posted.
   - **`t + 60s` Realistic Follower fill.** Computes the actual execution price a retail subscriber achieved 60 seconds after `forward_origin.date`.
   - **`15:15 IST` or expiry "Took Tip & Forgot" net rupee outcome.** Computes net post-cost rupee P&L, deducting brokerage, STT, NSE transaction charges, SEBI turnover fees, stamp duty, and GST, assuming the retail trader entered 1 lot and held to `15:15 IST` intraday square-off or contract expiry.
4. **SEBI `CIR/2024/56` live-tick restriction and `15:45 IST` embargo reply (`4.2s` to `5.0s`).** Echoing raw real-time NSE LTP tick prices on a still-open intraday call during live market hours (`09:15` to `15:30 IST`) violates SEBI Market Data Circular `SEBI/HO/MRD/MRD-PoD-3/P/CIR/2024/56` on third-party real-time price sharing as well as non-advisory rules. For active intraday calls between `09:15` and `15:30 IST`, `@TruePnLBot` suppresses all raw live LTP, fill, and target prices and returns derived categorical hazard flags only: `FAKE_RUNNING_PRICE` mismatch boolean, `STOCK_OPTION_PHYSICAL_DELIVERY_TRAP`, `MISSING_EXPIRY_DATE`, `HERO_ZERO_LOTTERY`, `SEBI_IMPERSONATION_MISMATCH`, and non-`@valid` UPI payment warnings under `SEBI/HO/DEPA-II/DEPA-II_SRG/P/CIR/2025/86`. Full 3-line rupee numbers unlock automatically at `15:45 IST` after market close, while `BOT_FORWARD_SPOT_CHECK` items remain excluded from channel-wide leaderboards to prevent cherry-picking bias.

#### Phase 2 scale engine: Managed Reader Pool (`TIER_A_PUBLIC_POOL`) for "Check Before You Pay" public lookup

In Phase 2, TrueP&L deploys the **Managed Reader Pool** so retail traders evaluating a paid VIP funnel on Cosmofeed (`cosmofeed.com`, `superprofile.bio`), Rigi (`rigi.club`, `rpy.club`), or TagMango (`tagmango.com`) can paste the finfluencer's public funnel handle (`https://t.me/<username>`) with zero Telegram login and inspect pre-archived post-embargo 3-line rupee returns, the **5 Forensic Badges**, multimodal screenshot/voice audits (`upload.getFile` into GCS Bucket Lock), and **Cross-Channel Dual-Batch CE/PE Fingerprinting** across `8,000` public channels.

- **Role of `t.me/s/<username>` versus MTProto managed reader pool.** When a user queries a new public `@username`, the API sends an HTTP GET request to `https://t.me/s/<username>` to confirm the handle resolves to a public broadcast channel and render a preview card before allocating an MTProto join slot. However, `t.me/s/` is rejected as the primary audit stream because of five hard protocol limitations:

| Capability | `https://t.me/s/<username>` web preview | MTProto managed reader pool (`Telethon`) |
| :--- | :--- | :--- |
| Real-time edit and delete detection | None; polling every 5 min misses sub-minute delete scams, while rapid polling hits `HTTP 429` | Sub-second push via `updateEditChannelMessage` and `updateDeleteChannelMessages` |
| Historical backfill depth | Hard pagination wall (`?before=`) after ~100 to 200 recent posts | Full channel history traversal via `messages.getHistory` |
| Supergroups and restricted previews | Returns `0` posts on supergroups (`megagroup`), `noforwards` channels, and disabled previews | Full support across public `broadcast` channels and `megagroup` discussion rooms |
| Media persistence | Short-lived signed CDN URLs that expire within hours | Direct binary download via `upload.getFile` into WORM Cloud Storage in Phase 2 |
| Gap-free completeness proof | No `pts` sequence counter; silent drops undetectable | Deterministic per-channel `pts` state machine via `updates.getChannelDifference` |

- **Managed reader pool capacity math.** Telegram enforces a `400 CHANNELS_TOO_MUCH` subscription ceiling of `500` channels or supergroups per standard account and `1,000` per Telegram Premium account via `channels_limit_default = 500` and `channels_limit_premium = 1000`. Operating aged, dedicated Telegram Premium reader accounts at an `800`-channel soft cap leaves `20%` headroom below the hard limit. Under this cap, 10 reader accounts monitor 8,000 unique public channels globally. At `40 MB` active RSS per loaded reader account, all 10 accounts consume `400 MB` of RAM inside a single 1-GiB Cloud Run Worker Pool container paired with 1 passive standby container. That footprint yields a 250x memory reduction relative to Shape 1, `400 MB` versus `100 GB`, with zero user credential exposure.

#### Scoped MTProto safety controls (shared across MVP user-selected channels and Phase 2 Tier C VIP channels)

The sticky QR coordinator and Worker Pool stream engine enforce five technical safety controls whenever a user links an MTProto session:

```mermaid
sequenceDiagram
    participant User as "Subscriber (Telegram Mobile App)"
    participant Web as "TrueP&L Web UI"
    participant Auth as "Sticky QR Auth Coordinator"
    participant KMS as "Cloud KMS + Firestore Vault"
    participant Pool as "Cloud Run Worker Pool"
    participant TG as "Telegram MTProto Server"

    Web->>Auth: "POST /v1/tier-c/qr-sessions (sticky instance)"
    Auth->>TG: "auth.exportLoginToken(api_id, api_hash)"
    TG-->>Auth: "auth.loginToken(token, expires=30s)"
    Auth-->>Web: "Render tg://login?token=<base64url>"
    User->>TG: "Scan QR via Settings > Devices > Link Desktop Device"
    TG-->>Auth: "updateLoginToken -> auth.exportLoginToken -> auth.loginTokenSuccess"
    Auth->>TG: "account.changeAuthorizationSettings(encrypted_disabled=True, calls_disabled=True)"
    Auth->>TG: "messages.getDialogs() -> keep PeerChannel only, drop PeerUser/PeerChat"
    Auth-->>Web: "Return sanitized channel dropdown"
    Web->>Auth: "POST /v1/tier-c/bind {channel_id: tg_1987654321}"
    Auth->>KMS: "AES-256-GCM encrypt StringSession, wrap DEK with Cloud KMS KEK"
    Auth->>Pool: "Assign primary watcher in channel_watchers/tg_1987654321 (shard 0..15)"
    Pool->>TG: "Hold shard_leases/{shard_id} (10s drain) -> stream allowed_channel_ids only"
```

1. **QR-only authentication (`auth.exportLoginToken`).** Tier C bans `auth.sendCode` text and in-app OTP entry completely. A sticky coordinator container bound to the two-hop Indian ISP proxy path calls `auth.exportLoginToken`, renders `tg://login?token=<base64url>` with a 30-second refresh loop, handles `auth.loginTokenMigrateTo` datacenter redirects on the same warm socket, and supports SRP `auth.checkPassword` when 2FA is enabled. Zero login codes ever traverse chat interfaces, eliminating `400 PHONE_CODE_EXPIRED`.
2. **Envelope encryption with Cloud KMS audit trails.** The serialized `StringSession` is encrypted in memory with a per-session 256-bit AES-GCM Data Encryption Key. Only the KMS-wrapped key and ciphertext are stored in Firestore, and every `Decrypt` call emits an immutable Cloud Audit Log `DATA_READ` entry tied to the Worker Pool's dedicated IAM service account.
3. **Socket-layer Zero-DM Firewall.** On client startup, `client.session.save_entities = False` prevents Telethon from caching personal contacts. During channel selection, `messages.getDialogs` strips all `peerUser#59511722` and `peerChat#36c6019a` entries in memory before returning the response. During streaming, a raw update filter executes prior to event dispatch and immediately drops every frame except `updateNewChannelMessage`, `updateEditChannelMessage`, and `updateDeleteChannelMessages` whose normalized `channel_id` matches the user's `allowed_channel_ids` set.
4. **Two-level sharded fencing leases and N-subscriber deduplication.** Naive per-session leases heartbeating every `15s` across `1,000` sessions generate `172.8M` Firestore writes per month, wasting roughly `$155/month` in idle lease churn. TrueP&L instead maps every active watcher in `channel_watchers/{channel_id}` to one of `S = 16` logical shards with `shard_id` in `0..15`, and Worker Pool pods acquire `shard_leases/{shard_id}` via Firestore transactions using a `30s` heartbeat, `90s` TTL, and monotonic `fencing_token`. Consolidating `1,000` watchers into `16` shards yields a `62.5x` shard factor and cuts lease traffic to `~1.40M` writes per month at `30s` intervals. Shard handoff enforces a mandatory `10s` socket-drain cooldown so `SIGTERM` closes prior TCP sockets cleanly on Telegram's DC before takeover, preventing `406 AUTH_KEY_DUPLICATED`. When 50 TrueP&L subscribers connect to the same private VIP `channel_id`, `channel_watchers/{channel_id}` elects one active primary session via `designated_session_id` to ingest the stream while the other 49 sessions remain disconnected and dormant in KMS as failover standbys. Access to private channel analytics remains restricted to verified members of `channel_id`.
5. **Instant `auth.logOut` kill switch.** Revoking access from the TrueP&L dashboard marks the session revoked in `channel_watchers/{channel_id}` so the pod holding `shard_leases/{shard_id}` executes `auth.logOut#3e72ba19`, removing the device from the user's Telegram client immediately, shreds the KMS-wrapped session record, and promotes a standby watcher if another subscriber still audits that VIP channel.

### 2.3 Architecture and MTProto library comparison

| Dimension | Shape 1: Direct per-user vault | Shape 2: Three-tier decoupled architecture |
| :--- | :--- | :--- |
| State ownership per `channel_id` | Violated; `N` users open `N` duplicate streams | Single owner; `1` active stream per `channel_id` globally |
| Onboarding friction for public channels | High; mandatory "Link Desktop Device" QR scan | Zero; paste `t.me/<username>` with no Telegram login |
| Worker Pool RAM at 5,000 users and 8,000 public channels | `100 GB` across `5,000` user sessions | `400 MB` for Tier A across `10` Premium readers, plus unique Tier C VIP streams |
| Credential exposure risk | Thousands of active user sessions held online | Zero user sessions for Tier A and Tier B; dormant KMS standbys for shared Tier C channels |
| Cloud Run resource mapping | Monolithic stateful fleet | Stateless Cloud Run Services for API and webhook, Cloud Run Worker Pool for MTProto streams, Cloud Run Jobs for backfill |

For the Cloud Run Worker Pool MTProto runtime, `Telethon` on Python 3.12 `asyncio` wins over `GramJS` and `TDLib`:

| MTProto client library | Idle RAM per session | Native `StringSession` | Raw TL update interception | Verdict for TrueP&L |
| :--- | :--- | :--- | :--- | :--- |
| `Telethon` in Python | `15 MB` to `25 MB` | Yes, with `save_entities=False` | Native raw event and socket filter hooks | Selected. Lowest memory overhead with stateless base64 session serialization and direct `pts` control. |
| `GramJS` in Node.js | `30 MB` to `60 MB` | Yes | Supported, higher V8 entity-map GC churn | Rejected due to 2x memory footprint under large channel dialogs. |
| `TDLib` via C++ FFI | `10 MB` core, `50 MB` to `300 MB` with DB cache | No; requires local SQLite and `td.binlog` files | High-level JSON client abstracts raw `pts` frames | Rejected. Local SQLite and binlog files conflict with ephemeral Cloud Run containers and cache non-target chat metadata on disk. |

---

## 3. Tamper-evident event capture and gap recovery mechanics

### 3.1 MTProto channel update constructors and the deletion asymmetry

Telegram channels and supergroups emit real-time state mutations through three TL constructors (`core.telegram.org/schema`):

```tl
updateNewChannelMessage#62ba04d9 message:Message pts:int pts_count:int = Update;
updateEditChannelMessage#1b3f4df7 message:Message pts:int pts_count:int = Update;
updateDeleteChannelMessages#c32d5b12 channel_id:long messages:Vector<int> pts:int pts_count:int = Update;
```

**Proof that real-time streaming capture is mandatory for tamper evidence:**

1. **Permanent stripping on deletion (`updateDeleteChannelMessages#c32d5b12`).** When a channel admin deletes losing calls, Telegram emits only `channel_id: long`, `messages: Vector<int>` (the integer message IDs), `pts: int`, and `pts_count: int`. Telegram permanently purges the message text, media payload, author signature, reply header, and original timestamp from `channels.getMessages` and `messages.getHistory`. A batch scraper that polls `messages.getHistory` once per hour only sees missing `message_id` integers (which are indistinguishable from deleted `messageService` pin notifications) and can never reconstruct what strike, entry price, or stop-loss was deleted.
2. **Overwrite without history on edit (`updateEditChannelMessage#1b3f4df7`).** When a tipster edits `"BUY NIFTY 24500 CE @ 120 SL 90"` into `"BUY NIFTY 24500 CE @ 120 TARGET 220 HIT"`, `updateEditChannelMessage` delivers only the mutated `Message` object and `edit_date` (`flags.15?int`), discarding the prior string on Telegram's server. Capturing `updateNewChannelMessage` into an append-only archive at creation time (`t_0`) and appending each `updateEditChannelMessage` revision (`t_1, t_2, ...`) is the only mechanism that preserves the pre-edit call and proves retroactive manipulation.

### 3.2 Per-channel `pts` state machine and `updates.getChannelDifference` recovery

Every channel maintains an independent, monotonically increasing integer event counter `pts` ("persistent timestamp"). The Worker Pool persists `local_pts` per `channel_id` in Firestore alongside each committed batch and evaluates every incoming `(pts, pts_count)` pair deterministically:

- **`local_pts + pts_count == pts` (in-order transition).** Zero missed events. Commit the `RawTelegramEvent` to `channels/{channel_id}/message_events/{event_id}` and advance `local_pts = pts`.
- **`local_pts + pts_count > pts` (already-applied replay).** Duplicate frame following reconnect or failover. Acknowledge and discard; deterministic `event_id` keys guarantee idempotency even if re-written.
- **`local_pts + pts_count < pts` (sequence gap detected).** At least one create, edit, or delete occurred while the container was restarting or migrating leases. Pause live dispatch for `channel_id` and invoke:
  ```tl
  updates.getChannelDifference#3173d78 flags:# force:flags.0?true channel:InputChannel filter:ChannelMessagesFilter pts:int limit:int = updates.ChannelDifference;
  ```
  with `filter = channelMessagesFilterEmpty` and `limit = 100`. Iterate while `updates.channelDifference` has `final = False`, writing all `new_messages` (`MESSAGE_CREATED`) and `other_updates` (`MESSAGE_EDITED`, `MESSAGE_DELETED`) into the append-only log before resuming live socket consumption.
- **`updates.channelDifferenceTooLong` fallback.** If a Tier C user revokes or powers down a sole watcher long enough for Telegram's server-side `pts` diff buffer to expire, Telegram returns `updates.channelDifferenceTooLong`. The worker never hides this gap. It writes an explicit `0_AUDIT_GAP_DETECTED_{new_pts}` event recording `previous_pts`, `new_pts`, and `detected_at_unix`, then backfills surviving messages via `messages.getHistory` down to the last archived `message_id`. For previously archived or contiguous `message_id` integers inside that gap window, the worker probes `channels.getMessages`. Any slot returning `messageEmpty#90a6ca84` emits `{msg_id}_MESSAGE_DELETED_0` with `pts = None` and `verification_tier = "GAP_RECOVERED_BACKFILL"`, while unarchived missing IDs inside the gap window are flagged `UNVERIFIED_OFFLINE_GAP` for downstream P&L disclosures.

### 3.3 Forwarded-call staging trap, channel bio telemetry, backfill edits, and MVP media headers

Indian F&O signal channels split trade lifecycles across replies, forwarded staging posts, bio links, stickers, and media attachments. The ingestion worker extracts seven protocol structures before handing off to Worker 4 and Worker 5:

- **`fwd_from` via `messageFwdHeader#4e4df4bb` (closing the dual-channel forward-staging scam).** Adversarial tipsters operate two hidden unindexed channels, posting `BUY NIFTY 24500 CE` in Hidden Channel A at `09:20 IST` and `BUY NIFTY 24500 PE` in Hidden Channel B at `09:20 IST`. At `11:30 IST`, after seeing which option rallied, the admin forwards the winning post into the main public channel so Telegram displays the `09:20 IST` origin timestamp (`fwd_from.date`) alongside the `11:30 IST` channel arrival time (`message.date`). The worker inspects:
  ```tl
  messageFwdHeader#4e4df4bb flags:# imported:flags.7?true saved_out:flags.11?true from_id:flags.0?Peer from_name:flags.5?string date:int channel_post:flags.2?int post_author:flags.3?string saved_from_peer:flags.4?Peer saved_from_msg_id:flags.4?int saved_from_id:flags.8?Peer saved_from_name:flags.9?string saved_date:flags.10?int psa_type:flags.6?string = MessageFwdHeader;
  ```
  and populates `is_forwarded = True`, `forward_date = fwd_from.date`, `forward_from_channel_id = "tg_{channel_id}"` when `from_id` is `PeerChannel`, and `forward_from_msg_id = fwd_from.channel_post`. Inside any audited channel stream (`ingestion_tier != "TIER_B_BOT_FORWARD"`), every post with `is_forwarded == True` is archived in `message_events` as tamper proof and deterministically disqualified from channel P&L credit (`DISQUALIFIED_FORWARDED_CALL`).
- **Channel bio capture via `channels.getFullChannel#8736a09` (`full_chat.about`).** Unregistered tipsters place fabricated `INH0000...` or `INA0000...` SEBI registration numbers, paid creator paywall links (`cosmofeed.com`, Cosmofeed's `superprofile.bio`, `rigi.club`, Rigi's `rpy.club`, `tagmango.com`), broker referral URLs, and personal `@ybl` or `@okaxis` UPI handles rather than SEBI-mandated `.ra@valid` or `.ia@valid` SCSB UPI handles (`SEBI/HO/DEPA-II/DEPA-II_SRG/P/CIR/2025/86`) inside the channel description (`full_chat.about`), then scrub the bio when scrutinized. The worker invokes `channels.getFullChannel#8736a09` on initial channel onboarding and every `6` hours (`21,600s` interval), computing `bio_sha256 = SHA256(about_utf8)`. Whenever `bio_sha256` changes relative to the last stored snapshot, the worker emits `CHANNEL_BIO_UPDATED` into `message_events` (`telegram_msg_id = 0`, `raw_text = full_chat.about`) so Worker 4 scans bio text for SEBI, paywall, and non-`@valid` UPI red flags and Worker 5 seals bio mutations into the per-channel hash chain.
- **`reply_to` via `messageReplyHeader#1b97dd66`.** Extracts `reply_to_msg_id`, `reply_to_top_id` for forum or discussion roots, and `quote_text` for partial text quotes. Follow-up posts such as `"Book full profit"` or `"Exit at cost"` omit the instrument name and resolve to an open paper trade only via `reply_to_msg_id`.
- **`edit_date` via `flags.15?int` and the historical backfill loophole.** On live streams where `verification_tier == "LIVE_STREAM_VERIFIED"`, TrueP&L captures the original unedited `MESSAGE_CREATED` text at `t_0` and compares subsequent `telegram_edit_date` values against NSE tick timestamps to prove hindsight edits. However, when a channel first onboards and runs a 90-day `messages.getHistory` backfill, `server_ingested_at_ms` is today while `telegram_date` is days or weeks old. Every event imported during initial history onboarding receives `verification_tier = "HISTORICAL_BACKFILL_UNWITNESSED"`. Whenever `verification_tier == "HISTORICAL_BACKFILL_UNWITNESSED"` and `telegram_edit_date is not None` and `telegram_edit_date - telegram_date > 15`, TrueP&L cannot know whether the channel admin fixed a harmless typo or flipped `"PE"` to `"CE"` and moved stop-loss hours after market movement. Downstream Worker 4 and Worker 3 must classify any such backfilled message as `BACKFILL_EDITED_UNVERIFIABLE` rather than trusting `telegram_date`.
- **`grouped_id` (`flags.17?long`).** Links multi-photo albums sent via `messages.sendMultiMedia` where the trade text caption is attached to only the first `message_id` in the album while subsequent `message_id` items carry option-chain or P&L screenshots with empty `raw_text`.
- **`noforwards` (`flags.26?true`).** Propagated from either the `channel` entity or individual `message` flag. When `noforwards == True`, TrueP&L computes structured trade extractions and P&L metrics while suppressing public redistribution of raw VIP media assets.
- **Media and sticker evasion telemetry (`MediaType` + `sticker_emoji` in MVP vs `upload.getFile` in Phase 2).** Without downloading binary files in MVP (`gcs_uri = None`), the worker inspects in-band MTProto `message.media` constructors and `DocumentAttribute` headers to classify `"PHOTO"`, `"VOICE"` (`documentAttributeAudio.voice == True`), `"VIDEO_NOTE"` (`documentAttributeVideo.round_message == True` circular video messages), `"STICKER"` (`documentAttributeSticker`, capturing `sticker_emoji = attr.alt` such as `"🚀"` or `"🎯"`), `"AUDIO"`, `"VIDEO"`, `"DOCUMENT"`, `"POLL"`, and `"WEB_PAGE"`. Counting unparsed `PHOTO`, `VOICE`, `VIDEO_NOTE`, `AUDIO`, `VIDEO`, `DOCUMENT`, and NSE market-hours (`09:15` to `15:30 IST`) `STICKER` posts feeds the **Unparsed Media Call Rate** forensic badge so screenshot-only or voice-note channels cannot game the text-only MVP. In Phase 2, `upload.getFile` activates on `MESSAGE_CREATED` to stream raw media binaries immediately into GCS (`gs://truepnl-raw-media/tg_{bare_id}/{msg_id}_{sha256}.{ext}`) with Object Versioning and Bucket Lock before deletions can purge Telegram's CDN.

---

## 4. Canonical raw ingestion boundary schema

### 4.1 Boundary normalization and deterministic idempotency rules

Every ingestion pathway across the Tier A MTProto pool, Tier B `@TruePnLBot` webhook, and Tier C VIP MTProto bridge normalizes raw payloads into a single `RawTelegramEvent` schema at the system boundary:

1. **Canonical `channel_id` normalization as `"tg_{bare_positive_int64}"`.** Telegram Bot API and TDLib represent channel IDs in marked negative form such as `-1001987654321` or `-1000000000456`, computed as `-1_000_000_000_000 - bare_channel_id`. MTProto `PeerChannel.channel_id` uses the positive bare 64-bit integer `1987654321`. At the ingestion boundary, any marked ID below `-1_000_000_000_000` converts via `bare_id = -1_000_000_000_000 - marked_id`, matching `telethon.utils.resolve_id`, and formats with the `"tg_"` namespace prefix as `"tg_1987654321"`. `@TruePnLBot` forwards, MVP user-linked streams, and Phase 2 Managed Reader Pool streams map to the identical Firestore `channels/tg_1987654321` path.
2. **Deterministic `event_id` derivation.** Events persist at `channels/{channel_id}/message_events/{event_id}` using `{telegram_msg_id}_{event_type}_{revision_key}`:
   - For `MESSAGE_CREATED`, `revision_key = 0`, producing keys such as `4812_MESSAGE_CREATED_0`.
   - For `MESSAGE_EDITED`, `revision_key = telegram_edit_date` in Unix seconds, producing keys such as `4812_MESSAGE_EDITED_1735367120`.
   - For `MESSAGE_DELETED`, `revision_key = 0`, producing keys such as `4812_MESSAGE_DELETED_0`. A `telegram_msg_id` inside a channel can never be deleted twice, and when `updates.channelDifferenceTooLong` recovery discovers deleted messages via `channels.getMessages` returning `messageEmpty#90a6ca84`, the exact deletion `pts` is `None`. Pinning `revision_key = 0` on `MESSAGE_DELETED` guarantees 100% idempotency across live `updateDeleteChannelMessages#c32d5b12` streams, `updates.getChannelDifference` replays, and `channelDifferenceTooLong` probes while preserving `pts: Optional[int]` as an event document field.
   - For `AUDIT_GAP_DETECTED`, `telegram_msg_id = 0` and `revision_key = new_pts`, producing keys such as `0_AUDIT_GAP_DETECTED_25400`.
   - For `CHANNEL_BIO_UPDATED`, `telegram_msg_id = 0` and `revision_key = "{six_hour_slot}_{bio_sha256_prefix12}"` where `six_hour_slot = (observed_utc_sec // 21600) * 21600`, producing keys such as `0_CHANNEL_BIO_UPDATED_1735365600_9f86d081884c`. Using the 6-hour poll slot plus content hash guarantees retry idempotency while preserving `A -> B -> A` bio rollback histories across separate windows.
3. **Historical backfill `edit_date` invariant.** Initial 90-day `messages.getHistory` imports set `verification_tier = "HISTORICAL_BACKFILL_UNWITNESSED"`. Any event with `verification_tier == "HISTORICAL_BACKFILL_UNWITNESSED"` where `telegram_edit_date is not None` and `telegram_edit_date - telegram_date > 15` must be marked `BACKFILL_EDITED_UNVERIFIABLE` by Worker 4 and Worker 3 rather than evaluated at `telegram_date`.
4. **Forwarded channel post disqualification invariant.** Inside any audited channel stream (`ingestion_tier != "TIER_B_BOT_FORWARD"`), any post with `is_forwarded == True` (`messageFwdHeader#4e4df4bb` present) is persisted in `message_events` for forensic audit visibility and deterministically disqualified from channel P&L credit (`DISQUALIFIED_FORWARDED_CALL`).

### 4.2 Python 3 boundary types for Worker 4 and Worker 5

```python
from dataclasses import dataclass, field
from typing import Literal, Optional

EventType = Literal[
    "MESSAGE_CREATED",
    "MESSAGE_EDITED",
    "MESSAGE_DELETED",
    "AUDIT_GAP_DETECTED",
    "CHANNEL_BIO_UPDATED",
]

IngestionTier = Literal[
    "TIER_A_PUBLIC_POOL",          # Phase 2: Managed Reader Pool ("Check Before You Pay")
    "TIER_B_BOT_FORWARD",          # MVP + Phase 2: @TruePnLBot "Forward-a-Tip" Quick Check
    "TIER_C_SCOPED_VIP_MTPROTO",   # MVP Selected-Channel Bridge + Phase 2 Private VIP Bridge
]

VerificationTier = Literal[
    "LIVE_STREAM_VERIFIED",
    "GAP_RECOVERED_BACKFILL",
    "HISTORICAL_BACKFILL_UNWITNESSED",
    "BOT_FORWARD_SPOT_CHECK",
    "BOT_FORWARD_UNATTESTED_ORIGIN",
]

MediaType = Literal[
    "NONE",
    "PHOTO",
    "VOICE",
    "VIDEO_NOTE",
    "AUDIO",
    "VIDEO",
    "DOCUMENT",
    "STICKER",
    "POLL",
    "WEB_PAGE",
]


@dataclass(frozen=True)
class ReplyContext:
    reply_to_msg_id: int
    reply_to_top_id: Optional[int] = None
    quote_text: Optional[str] = None


@dataclass(frozen=True)
class MediaAttachment:
    media_type: MediaType
    gcs_uri: Optional[str] = None          # None in MVP; gs://truepnl-raw-media/tg_{bare_id}/... in Phase 2
    mime_type: Optional[str] = None
    file_size_bytes: Optional[int] = None
    media_sha256: Optional[str] = None
    sticker_emoji: Optional[str] = None    # Populated from documentAttributeSticker.alt, e.g. "🚀", "🎯"


@dataclass(frozen=True)
class TextEntitySpan:
    entity_type: str                       # bold, code, text_url, cashtag, url
    offset: int
    length: int
    resolved_url: Optional[str] = None


@dataclass(frozen=True)
class RawTelegramEvent:
    event_id: str                          # "{telegram_msg_id}_{event_type}_{revision_key}"
    schema_version: Literal[1]
    channel_id: str                        # Canonical "tg_{bare_positive_int64}", e.g. "tg_1987654321"
    channel_username: Optional[str]        # Lowercase public handle without '@', None if private
    telegram_msg_id: int                   # 0 when event_type in ("AUDIT_GAP_DETECTED", "CHANNEL_BIO_UPDATED")
    event_type: EventType
    ingestion_tier: IngestionTier
    verification_tier: VerificationTier
    pts: Optional[int]                     # MTProto channel pts; None on TIER_B, bio snapshot, or messageEmpty
    pts_count: Optional[int]
    telegram_date: Optional[int]           # Unix UTC seconds; channel arrival time on forwards; None on delete
    telegram_edit_date: Optional[int]      # Unix UTC seconds; if > telegram_date + 15 on backfill -> unverifiable
    server_ingested_at_ms: int             # Monotonic UTC epoch ms recorded at Cloud Run ingress
    is_forwarded: bool = False             # True if messageFwdHeader#4e4df4bb present -> DISQUALIFIED_FORWARDED_CALL
    forward_date: Optional[int] = None     # Original Unix UTC seconds from fwd_from.date
    forward_from_channel_id: Optional[str] = None  # Normalized "tg_{bare_id}" if fwd_from.from_id is PeerChannel
    forward_from_msg_id: Optional[int] = None      # Original channel_post ID from fwd_from.channel_post
    raw_text: Optional[str] = None         # Message text, or full_chat.about on CHANNEL_BIO_UPDATED; None on delete
    entities: tuple[TextEntitySpan, ...] = field(default_factory=tuple)
    reply_to: Optional[ReplyContext] = None
    grouped_id: Optional[str] = None       # 64-bit album ID serialized as string for JS safety
    noforwards: bool = False
    post_author: Optional[str] = None
    media: MediaAttachment = field(default_factory=lambda: MediaAttachment(media_type="NONE"))
    content_sha256: str = ""               # Deterministic hash computed by Worker 5 archive layer
    prev_event_hash: Optional[str] = None  # Per-channel hash-chain pointer owned by Worker 5
```

### 4.3 TypeScript interface for web and service consumers

```typescript
export type EventType =
  | "MESSAGE_CREATED"
  | "MESSAGE_EDITED"
  | "MESSAGE_DELETED"
  | "AUDIT_GAP_DETECTED"
  | "CHANNEL_BIO_UPDATED";

export type IngestionTier =
  | "TIER_A_PUBLIC_POOL"
  | "TIER_B_BOT_FORWARD"
  | "TIER_C_SCOPED_VIP_MTPROTO";

export type VerificationTier =
  | "LIVE_STREAM_VERIFIED"
  | "GAP_RECOVERED_BACKFILL"
  | "HISTORICAL_BACKFILL_UNWITNESSED"
  | "BOT_FORWARD_SPOT_CHECK"
  | "BOT_FORWARD_UNATTESTED_ORIGIN";

export type MediaType =
  | "NONE"
  | "PHOTO"
  | "VOICE"
  | "VIDEO_NOTE"
  | "AUDIO"
  | "VIDEO"
  | "DOCUMENT"
  | "STICKER"
  | "POLL"
  | "WEB_PAGE";

export interface ReplyContext {
  readonly reply_to_msg_id: number;
  readonly reply_to_top_id: number | null;
  readonly quote_text: string | null;
}

export interface MediaAttachment {
  readonly media_type: MediaType;
  readonly gcs_uri: string | null;
  readonly mime_type: string | null;
  readonly file_size_bytes: number | null;
  readonly media_sha256: string | null;
  readonly sticker_emoji: string | null;
}

export interface TextEntitySpan {
  readonly entity_type: string;
  readonly offset: number;
  readonly length: number;
  readonly resolved_url: string | null;
}

export interface RawTelegramEvent {
  readonly event_id: string;
  readonly schema_version: 1;
  readonly channel_id: `tg_${string}`;
  readonly channel_username: string | null;
  readonly telegram_msg_id: number;
  readonly event_type: EventType;
  readonly ingestion_tier: IngestionTier;
  readonly verification_tier: VerificationTier;
  readonly pts: number | null;
  readonly pts_count: number | null;
  readonly telegram_date: number | null;
  readonly telegram_edit_date: number | null;
  readonly server_ingested_at_ms: number;
  readonly is_forwarded: boolean;
  readonly forward_date: number | null;
  readonly forward_from_channel_id: `tg_${string}` | null;
  readonly forward_from_msg_id: number | null;
  readonly raw_text: string | null;
  readonly entities: readonly TextEntitySpan[];
  readonly reply_to: ReplyContext | null;
  readonly grouped_id: string | null;
  readonly noforwards: boolean;
  readonly post_author: string | null;
  readonly media: MediaAttachment;
  readonly content_sha256: string;
  readonly prev_event_hash: string | null;
}
```

---

## 5. Telegram Terms of Service and ban risk mitigation matrix

| Risk category and primary source | Failure trigger | Concrete TrueP&L engineering control |
| :--- | :--- | :--- |
| **API ToS Clause 1.5: AI Scraping & Model Training** (`core.telegram.org/api/terms`) | Aggregating Telegram messages to train, fine-tune, or build LLM training datasets | Zero model training or fine-tuning on Telegram content; Vertex AI Gemini API configured with enterprise zero-data-retention / no-training policies; regex pre-filter discards non-trade chatter before inference. |
| **API ToS Clause 1.4: Privacy & Ghost Mode** (`core.telegram.org/api/terms`) | Performing actions without user consent or manipulating read/online indicators | Zero outbound write RPCs (`messages.sendMessage`, reactions, profile edits); Tier C requires explicit user channel binding, disables Secret Chats/calls via `account.changeAuthorizationSettings`, and provides a 1-click `auth.logOut` button. |
| **API ToS Clauses 2.1 through 2.3: Branding and `api_id`** (`core.telegram.org/api/terms`) | Spoofing official Telegram app `api_id` or naming the app "Telegram ..." | Register TrueP&L's own official `api_id` and `api_hash`, pass honest `app_version` and `device_model` strings such as `TruePnL Audit Worker`, disclose Telegram API usage in onboarding, and omit "Telegram" from product branding. |
| **`406 AUTH_KEY_DUPLICATED`** (`core.telegram.org/api/errors`) | Two Cloud Run Worker Pool containers connecting with the same `StringSession` simultaneously | Two-level sharded ownership: `channel_watchers/{channel_id}` mapped to `S = 16` logical `shard_leases/{shard_id}` with `30s` heartbeat, `90s` TTL, monotonic `fencing_token`, and `~1.40M` writes/mo versus `172.8M/mo` per-session, plus a mandatory `10s` socket-drain cooldown after `SIGTERM` prior to takeover reconnect. |
| **`400 PHONE_CODE_EXPIRED`** (`core.telegram.org/api/auth`, `docs.telethon.dev`) | User typing/forwarding 5-digit OTP inside a Telegram chat, or stateless container hop losing `phone_code_hash` | Prohibit `auth.sendCode` OTP login in Tier C; mandate `auth.exportLoginToken` QR code login pinned to a sticky auth coordinator container. |
| **Datacenter IP Bans & `420 FLOOD_WAIT_X`** (`docs.telethon.dev`) | Connecting MTProto sessions from raw GCP/AWS ASNs or bursting `channels.joinChannel` calls | Two-hop egress contract: `truepnl-ingestor` routes via Direct VPC Egress and Cloud NAT Static IPv4s in `asia-south1` acting as IP-allowlisted source credentials to a Static Indian ISP SOCKS5 Proxy Pool at `2` to `3` active sessions per ISP IP, `~$6/mo` for `3` IPs at prototype scale and `~$90/mo` for `45` IPs at 1,000-channel scale; use physical SIM aged accounts and cap joins at `<= 1` per `180s` per reader, sleeping `e.seconds + 10s` on `FloodWaitError`. |
| **`400 CHANNELS_TOO_MUCH`** (`core.telegram.org`) | Joining >500 (free) or >1,000 (Premium) channels on a single Tier A reader account | Cap each Tier A Premium reader account at `800` active channels (`80%` utilization) and auto-shard new public channels across the Managed Reader Pool. |
| **`noforwards` Protected Content Liability** (`core.telegram.org/constructor/message`) | Re-publishing copyrighted charts, PDFs, or text verbatim from paid `noforwards=true` VIP rooms | Store raw VIP events in access-controlled Firestore (`isAuthorizedSubscriber`), expose derived quantitative audit metrics (win rate, drawdown, edit/delete counts), and block public raw text/media syndication when `noforwards == True`. |

---

## 6. Out-of-scope background note: why TrueP&L stays strictly Telegram-only

Both the MVP Buildathon Sprint and Phase 2 scale architecture stay 100% focused on Telegram rather than splitting engineering scope across WhatsApp or secondary chat platforms. Primary-source audits of Meta's official WhatsApp Business Platform (`developers.facebook.com/docs/whatsapp/cloud-api`) prove why WhatsApp group ingestion is structurally non-viable for verifiable finfluencer auditing:

1. **No personal consumer WhatsApp linking.** Onboarding a phone number to the official WhatsApp Cloud API requires registering a dedicated WhatsApp Business Account in Meta Business Manager and migrating that number off the consumer WhatsApp mobile app. Retail traders cannot link personal WhatsApp accounts via OAuth or Cloud API.
2. **8-participant OBA group cap and zero WhatsApp Channels API.** Meta's Cloud API Groups API requires verified Official Business Account status, operates strictly on groups created by that Business, and enforces an 8-participant ceiling, rendering it incapable of reading 1,024-member finfluencer WhatsApp groups or Communities. Broadcast WhatsApp Channels have zero Cloud API webhook or read support, and user-uploaded `.zip` chat exports are plain-text files editable in any text editor prior to upload.
3. **Permanent consumer phone-number bans on unofficial Web bridges.** Reverse-engineered multi-device WebSocket libraries such as `Baileys`, `whatsmeow`, and `whatsapp-web.js` violate WhatsApp's Terms of Service and trigger automated permanent bans on consumer numbers that Indian retail users depend on for banking, UPI, and family communication.

Concentrating MVP and Phase 2 exclusively on Telegram matches where Indian F&O signal operators run public acquisition funnels and paid VIP channels while preserving protocol-grade MTProto tamper evidence (`pts` gap recovery, edit/delete capture, `messageFwdHeader` staging detection, and `channels.getFullChannel` bio auditing).

---

## 7. Primary-source bibliography

1. Telegram Core Documentation, *Telegram Login Widget*, `https://core.telegram.org/widgets/login`, verified fields `id`, `first_name`, `username`, `auth_date`, `hash` and `SHA256(bot_token)` HMAC validation.
2. Telegram Core Documentation, *Validating data received via the Mini App*, `https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app`, verified `HMAC-SHA256("WebAppData", bot_token)` validation and absence of channel scopes.
3. Telegram Core Documentation, *Telegram Bot API 7.0 and later*, `https://core.telegram.org/bots/api`, verified `Update`, `channel_post`, `edited_channel_post`, `MessageOriginChannel`, `has_protected_content`, and absence of channel deletion webhooks.
4. Telegram Core Documentation, *User Authorization and QR Code Login*, `https://core.telegram.org/api/auth` and `https://core.telegram.org/api/qr-login`, verified `auth.sendCode`, `auth.exportLoginToken`, `auth.acceptLoginToken`, and datacenter migration constructors.
5. Telegram Core Documentation, *Active Sessions*, `https://core.telegram.org/constructor/authorization` and `https://core.telegram.org/method/account.changeAuthorizationSettings`, verified `Authorization`, `account.getAuthorizations`, `auth.logOut`, and absence of read-only or per-channel protocol scopes.
6. Telegram Core Documentation, *API Errors*, `https://core.telegram.org/api/errors`, verified `406 AUTH_KEY_DUPLICATED`, `400 PHONE_CODE_EXPIRED`, `400 CHANNELS_TOO_MUCH`, and `420 FLOOD_WAIT_X`.
7. Telegram Core Documentation, *Working with Updates and Channel Difference*, `https://core.telegram.org/api/updates` and `https://core.telegram.org/method/updates.getChannelDifference`, verified `updateNewChannelMessage#62ba04d9`, `updateEditChannelMessage#1b3f4df7`, `updateDeleteChannelMessages#c32d5b12`, `updates.getChannelDifference#3173d78`, and `updates.channelDifferenceTooLong`.
8. Telegram Core Documentation, *Message, Reply, Forward, Full Channel, and Document Attribute Constructors*, `https://core.telegram.org/constructor/message`, `https://core.telegram.org/constructor/messageReplyHeader`, `https://core.telegram.org/constructor/messageFwdHeader`, `https://core.telegram.org/method/channels.getFullChannel`, and `https://core.telegram.org/type/DocumentAttribute`, verified `noforwards`, `grouped_id`, `edit_date`, `messageReplyHeader#1b97dd66`, `messageFwdHeader#4e4df4bb`, `channels.getFullChannel#8736a09` (`full_chat.about`), `documentAttributeSticker.alt`, and `documentAttributeVideo.round_message`.
9. Telegram Official Policy, *Telegram API Terms of Service*, `https://core.telegram.org/api/terms`, verified Clauses 1.1 through 1.5 including the AI and ML training prohibition, plus Clauses 2.1 through 2.3 on `api_id` and branding.
10. Telethon Official Documentation, *Sessions, Peer ID Resolution, and Account Ban FAQ*, `https://docs.telethon.dev`, verified `StringSession`, `telethon.utils.resolve_id`, `save_entities` RAM control, in-chat OTP invalidation, and VoIP or datacenter IP anti-spam behavior.
11. Meta for Developers, *WhatsApp Business Platform Cloud API Overview and Groups API*, `https://developers.facebook.com/docs/whatsapp/cloud-api`, verified WABA migration requirement, 8-participant OBA group cap, and lack of WhatsApp Channels support justifying TrueP&L's strictly Telegram-only scope.
12. Securities and Exchange Board of India, *Norms for Sharing of Real Time Price Data to Third Parties*, Circular `SEBI/HO/MRD/MRD-PoD-3/P/CIR/2024/56` dated May 24, 2024, verified prohibition on live price tick redistribution during `09:15` to `15:30 IST` requiring categorical hazard flags until `15:45 IST`.
13. Securities and Exchange Board of India, *Adoption of Standardised, Validated and Exclusive UPI IDs for Payment Collection by SEBI Registered Intermediaries*, Circular `SEBI/HO/DEPA-II/DEPA-II_SRG/P/CIR/2025/86` dated June 11, 2025, verified mandatory `@valid` SCSB UPI handle structure (`.ra@valid` and `.ia@valid`) versus unregistered personal `@ybl` or `@okaxis` handles.
