#!/usr/bin/env bash
# Idempotent Google Cloud bootstrap for TrueP&L in asia-south1 (Mumbai) under a $5/month budget cap.
set -euo pipefail

PROJECT_ID="${PROJECT_ID:?Set PROJECT_ID before running infra/setup.sh}"
REGION="${REGION:-asia-south1}"
BILLING_ACCOUNT_ID="${BILLING_ACCOUNT_ID:-}"
WORM_BUCKET="${WORM_BUCKET:-${PROJECT_ID}-truepnl-worm}"

# Enforce Mumbai region for Indian retail data residency.
if [[ "${REGION}" != "asia-south1" ]]; then
  echo "ERROR: REGION must be asia-south1, got ${REGION}" >&2
  exit 1
fi

# Set the target Google Cloud project for subsequent CLI commands.
gcloud config set project "${PROJECT_ID}"

# Set the default Cloud Run region to Mumbai (asia-south1).
gcloud config set run/region "${REGION}"

# Enable required serverless, AI, storage, KMS, and billing budget APIs.
gcloud services enable \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  firestore.googleapis.com \
  storage.googleapis.com \
  secretmanager.googleapis.com \
  cloudkms.googleapis.com \
  cloudscheduler.googleapis.com \
  billingbudgets.googleapis.com \
  monitoring.googleapis.com \
  aiplatform.googleapis.com \
  --project="${PROJECT_ID}"

# Create the Docker Artifact Registry repository in asia-south1 if absent.
gcloud artifacts repositories describe truepnl --location="${REGION}" --project="${PROJECT_ID}" >/dev/null 2>&1 || \
  gcloud artifacts repositories create truepnl --repository-format=docker --location="${REGION}" --project="${PROJECT_ID}"

# Provision the Cloud Firestore Native database in asia-south1 if not yet initialized.
gcloud firestore databases describe --database="(default)" --project="${PROJECT_ID}" >/dev/null 2>&1 || \
  gcloud firestore databases create --database="(default)" --location="${REGION}" --type=firestore-native --project="${PROJECT_ID}"

# Create the uniform-access Cloud Storage bucket for nightly RFC 6962 Merkle roots.
gcloud storage buckets describe "gs://${WORM_BUCKET}" --project="${PROJECT_ID}" >/dev/null 2>&1 || \
  gcloud storage buckets create "gs://${WORM_BUCKET}" --location="${REGION}" --uniform-bucket-level-access --project="${PROJECT_ID}"

# Create or update the custom append-only archiveWriter IAM role without update/delete permissions.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if gcloud iam roles describe archiveWriter --project="${PROJECT_ID}" >/dev/null 2>&1; then
  gcloud iam roles update archiveWriter --project="${PROJECT_ID}" --file="${SCRIPT_DIR}/cloudrun/iam-archive-writer-role.yaml"
else
  gcloud iam roles create archiveWriter --project="${PROJECT_ID}" --file="${SCRIPT_DIR}/cloudrun/iam-archive-writer-role.yaml"
fi

# Create dedicated least-privilege runtime service accounts (never using the default compute SA).
for SA in sa-web sa-api sa-ingestor sa-reconciler sa-scheduler; do
  gcloud iam service-accounts describe "${SA}@${PROJECT_ID}.iam.gserviceaccount.com" --project="${PROJECT_ID}" >/dev/null 2>&1 || \
    gcloud iam service-accounts create "${SA}" --display-name="TruePnL ${SA}" --project="${PROJECT_ID}"
done

# Bind read-only Firestore viewer access to sa-web.
gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member="serviceAccount:sa-web@${PROJECT_ID}.iam.gserviceaccount.com" \
  --role="roles/datastore.viewer" >/dev/null

# Bind append-only archiveWriter role and Vertex AI user role to sa-api.
gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member="serviceAccount:sa-api@${PROJECT_ID}.iam.gserviceaccount.com" \
  --role="projects/${PROJECT_ID}/roles/archiveWriter" >/dev/null
gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member="serviceAccount:sa-api@${PROJECT_ID}.iam.gserviceaccount.com" \
  --role="roles/aiplatform.user" >/dev/null

# Create empty Secret Manager secret containers (values populated out-of-band, never in git).
for SECRET_NAME in telegram-bot-webhook-secret telegram-mtproto-api-id telegram-mtproto-api-hash; do
  gcloud secrets describe "${SECRET_NAME}" --project="${PROJECT_ID}" >/dev/null 2>&1 || \
    gcloud secrets create "${SECRET_NAME}" --replication-policy="user-managed" --locations="${REGION}" --project="${PROJECT_ID}"
  gcloud secrets add-iam-policy-binding "${SECRET_NAME}" \
    --member="serviceAccount:sa-api@${PROJECT_ID}.iam.gserviceaccount.com" \
    --role="roles/secretmanager.secretAccessor" \
    --project="${PROJECT_ID}" >/dev/null
done

# Configure a $5 USD monthly budget with 50%, 90%, and 100% threshold alerts when BILLING_ACCOUNT_ID is supplied.
if [[ -n "${BILLING_ACCOUNT_ID}" ]]; then
  EXISTING_BUDGET="$(gcloud billing budgets list --billing-account="${BILLING_ACCOUNT_ID}" --filter="displayName:truepnl-5usd-monthly-cap" --format="value(name)" 2>/dev/null || true)"
  if [[ -z "${EXISTING_BUDGET}" ]]; then
    gcloud billing budgets create \
      --billing-account="${BILLING_ACCOUNT_ID}" \
      --display-name="truepnl-5usd-monthly-cap" \
      --budget-amount=5USD \
      --filter-projects="projects/${PROJECT_ID}" \
      --threshold-rule=percent=0.5 \
      --threshold-rule=percent=0.9 \
      --threshold-rule=percent=1.0
  fi
fi

echo "[OK] TrueP&L bootstrap complete for project=${PROJECT_ID} region=${REGION}"
