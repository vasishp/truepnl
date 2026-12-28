---
name: firestore-append-only
description: >-
  Cloud Firestore Native mode data modeling, security rules, idempotency, and tamper-evident
  append-only archive design from firebase/agent-skills and google/skills.
---

# Cloud Firestore append-only archive patterns

## 1. Append-only immutability design
To guarantee channel admins or compromised clients cannot alter historical calls:
- Never overwrite a message document when a Telegram admin edits or deletes a post.
- Model every observed event (`MESSAGE_CREATED`, `MESSAGE_EDITED`, `MESSAGE_DELETED`) as an immutable append-only event document in `channels/{channelId}/message_events/{eventId}` with deterministic idempotency key `{telegramMsgId}_{eventType}_{editTimestampUnix}`.
- Store `server_ingested_at` using `SERVER_TIMESTAMP` alongside `telegram_date` and `telegram_edit_date` to prove the message was captured in real time rather than backfilled after edits.

## 2. Cryptographic tamper-evidence
- Compute a deterministic `content_sha256` over canonical JSON (`channel_id`, `msg_id`, `event_type`, `raw_text`, `telegram_timestamp`, `prev_event_hash`).
- Chain events per channel (`prev_event_hash`) or anchor daily Merkle roots so any retroactive database mutation breaks hash verification.

## 3. Security rules and access control
- Enforce strict server-only writes in `firestore.rules`:
  ```text
  match /channels/{channelId}/message_events/{eventId} {
    allow read: if request.auth != null && isAuthorizedSubscriber(request.auth.uid, channelId);
    allow create, update, delete: if false; // Admin SDK on Cloud Run bypasses client rules; zero client mutation surface
  }
  ```
- Isolate the Cloud Run ingestion service account from any update/delete code paths, and optionally stream Firestore change logs to BigQuery or Cloud Storage Object Versioning / Bucket Lock (WORM) for regulatory-grade immutability.
