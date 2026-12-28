---
name: cloud-run-basics
description: >-
  Google Cloud Run architecture and deployment guidelines from google/skills and skills.google catalog.
  Covers Cloud Run Services, Jobs, and Worker Pools, stateful connection constraints, IAM, and secrets.
---

# Google Cloud Run architecture

## 1. Matching workload to Cloud Run resource type
Select the correct Cloud Run deployment mode for each subsystem:
- **Cloud Run Service**: Stateless HTTP web apps, REST/GraphQL APIs, OAuth/auth callbacks, and webhook receivers. Containers must bind to `0.0.0.0` on `$PORT` (default `8080`). Request-scoped CPU is throttled outside active requests unless `--no-cpu-throttling` is set.
- **Cloud Run Jobs**: Bounded batch or scheduled tasks triggered by Cloud Scheduler, such as periodic channel history backfill, daily mark-to-market EOD reconciliation,corporate-action adjustments, and quarterly P&L rollup snapshots.
- **Cloud Run Worker Pools**: Continuous non-HTTP background workers (pulling from Pub/Sub or maintaining persistent outbound client connections such as MTProto listeners where applicable) without requiring a public HTTP ingress port.

## 2. Security, secrets, and IAM
- Store API keys, Telegram `api_id`/`api_hash`, and encrypted user session tokens in **Google Secret Manager** or KMS-encrypted envelopes, never in container env literals or unencrypted Firestore fields.
- Assign dedicated per-workload service accounts following least privilege (`roles/datastore.user`, `roles/secretmanager.secretAccessor`, `roles/run.invoker`).
- Enable required APIs cleanly:
  `gcloud services enable run.googleapis.com cloudbuild.googleapis.com secretmanager.googleapis.com firestore.googleapis.com`
