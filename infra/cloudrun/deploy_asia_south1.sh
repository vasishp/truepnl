#!/usr/bin/env bash
set -euo pipefail

PROJECT_ID="${PROJECT_ID:?Set PROJECT_ID before running deploy_asia_south1.sh}"
REGION="${REGION:-asia-south1}"
IMAGE_TAG="${IMAGE_TAG:-v1}"
WORM_BUCKET="${WORM_BUCKET:-truepnl-worm-anchors-prod}"
LOCK_WORM_POLICY="${LOCK_WORM_POLICY:-false}"

if [[ "${REGION}" != "asia-south1" ]]; then
  echo "ERROR: DPDP data residency requires REGION=asia-south1, got ${REGION}" >&2
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
AR_REPO="${REGION}-docker.pkg.dev/${PROJECT_ID}/truepnl"

gcloud services enable \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  secretmanager.googleapis.com \
  cloudkms.googleapis.com \
  firestore.googleapis.com \
  cloudscheduler.googleapis.com \
  compute.googleapis.com \
  storage.googleapis.com \
  aiplatform.googleapis.com \
  --project="${PROJECT_ID}"

# Provision Direct VPC subnet, static allowlist IPv4, and Cloud NAT in asia-south1 for two-hop ISP SOCKS5 egress.
gcloud compute networks describe truepnl-vpc --project="${PROJECT_ID}" >/dev/null 2>&1 || \
  gcloud compute networks create truepnl-vpc --subnet-mode=custom --project="${PROJECT_ID}"

gcloud compute networks subnets describe truepnl-mumbai-subnet --region="${REGION}" --project="${PROJECT_ID}" >/dev/null 2>&1 || \
  gcloud compute networks subnets create truepnl-mumbai-subnet \
    --network=truepnl-vpc \
    --region="${REGION}" \
    --range=10.24.0.0/24 \
    --enable-private-ip-google-access \
    --project="${PROJECT_ID}"

gcloud compute addresses describe truepnl-mumbai-nat-ipv4 --region="${REGION}" --project="${PROJECT_ID}" >/dev/null 2>&1 || \
  gcloud compute addresses create truepnl-mumbai-nat-ipv4 --region="${REGION}" --project="${PROJECT_ID}"

gcloud compute routers describe truepnl-mumbai-router --region="${REGION}" --project="${PROJECT_ID}" >/dev/null 2>&1 || \
  gcloud compute routers create truepnl-mumbai-router \
    --network=truepnl-vpc \
    --region="${REGION}" \
    --project="${PROJECT_ID}"

gcloud compute routers nats describe truepnl-mumbai-nat --router=truepnl-mumbai-router --region="${REGION}" --project="${PROJECT_ID}" >/dev/null 2>&1 || \
  gcloud compute routers nats create truepnl-mumbai-nat \
    --router=truepnl-mumbai-router \
    --region="${REGION}" \
    --nat-external-ip-pool=truepnl-mumbai-nat-ipv4 \
    --nat-custom-subnet-ip-ranges=truepnl-mumbai-subnet \
    --project="${PROJECT_ID}"

# Provision Cloud KMS envelope key and 5-year WORM Merkle anchor bucket in asia-south1.
gcloud kms keyrings describe user-auth --location="${REGION}" --project="${PROJECT_ID}" >/dev/null 2>&1 || \
  gcloud kms keyrings create user-auth --location="${REGION}" --project="${PROJECT_ID}"

gcloud kms keys describe session-kek --keyring=user-auth --location="${REGION}" --project="${PROJECT_ID}" >/dev/null 2>&1 || \
  gcloud kms keys create session-kek \
    --keyring=user-auth \
    --location="${REGION}" \
    --purpose=encryption \
    --rotation-period=90d \
    --next-rotation-time="$(date -u -v+90d +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || date -u -d '+90 days' +%Y-%m-%dT%H:%M:%SZ)" \
    --project="${PROJECT_ID}"

gcloud storage buckets describe "gs://${WORM_BUCKET}" --project="${PROJECT_ID}" >/dev/null 2>&1 || \
  gcloud storage buckets create "gs://${WORM_BUCKET}" \
    --location="${REGION}" \
    --uniform-bucket-level-access \
    --project="${PROJECT_ID}"

gcloud storage buckets update "gs://${WORM_BUCKET}" --retention-period=5y --project="${PROJECT_ID}"
if [[ "${LOCK_WORM_POLICY}" == "true" ]]; then
  gcloud storage buckets update "gs://${WORM_BUCKET}" --lock-retention-policy --quiet --project="${PROJECT_ID}"
fi

# Provision custom append-only archiveWriter IAM role and workload service accounts.
if gcloud iam roles describe archiveWriter --project="${PROJECT_ID}" >/dev/null 2>&1; then
  gcloud iam roles update archiveWriter \
    --project="${PROJECT_ID}" \
    --file="${SCRIPT_DIR}/iam-archive-writer-role.yaml"
else
  gcloud iam roles create archiveWriter \
    --project="${PROJECT_ID}" \
    --file="${SCRIPT_DIR}/iam-archive-writer-role.yaml"
fi

for SA in sa-web sa-api sa-ingestor sa-reconciler sa-scheduler; do
  gcloud iam service-accounts describe "${SA}@${PROJECT_ID}.iam.gserviceaccount.com" --project="${PROJECT_ID}" >/dev/null 2>&1 || \
    gcloud iam service-accounts create "${SA}" --display-name="TruePnL ${SA}" --project="${PROJECT_ID}"
done

gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member="serviceAccount:sa-web@${PROJECT_ID}.iam.gserviceaccount.com" \
  --role="roles/datastore.viewer" >/dev/null

for WRITER_SA in sa-api sa-ingestor sa-reconciler; do
  gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
    --member="serviceAccount:${WRITER_SA}@${PROJECT_ID}.iam.gserviceaccount.com" \
    --role="projects/${PROJECT_ID}/roles/archiveWriter" >/dev/null
done

gcloud storage buckets add-iam-policy-binding "gs://${WORM_BUCKET}" \
  --member="serviceAccount:sa-reconciler@${PROJECT_ID}.iam.gserviceaccount.com" \
  --role="roles/storage.objectCreator" >/dev/null

for KMS_SA in sa-api sa-ingestor; do
  gcloud kms keys add-iam-policy-binding session-kek \
    --keyring=user-auth \
    --location="${REGION}" \
    --member="serviceAccount:${KMS_SA}@${PROJECT_ID}.iam.gserviceaccount.com" \
    --role="roles/cloudkms.cryptoKeyEncrypterDecrypter" \
    --project="${PROJECT_ID}" >/dev/null
done

grant_secret_access() {
  local secret_name="$1"
  local sa_name="$2"
  gcloud secrets add-iam-policy-binding "${secret_name}" \
    --member="serviceAccount:${sa_name}@${PROJECT_ID}.iam.gserviceaccount.com" \
    --role="roles/secretmanager.secretAccessor" \
    --project="${PROJECT_ID}" >/dev/null
}

grant_secret_access "telegram-mtproto-api-id" "sa-api"
grant_secret_access "telegram-mtproto-api-hash" "sa-api"
grant_secret_access "telegram-bot-webhook-secret" "sa-api"
grant_secret_access "upstox-market-data-token" "sa-api"
grant_secret_access "icici-breeze-session-token" "sa-api"
grant_secret_access "telegram-mtproto-api-id" "sa-ingestor"
grant_secret_access "telegram-mtproto-api-hash" "sa-ingestor"
grant_secret_access "indian-isp-socks5-proxy-pool" "sa-ingestor"
grant_secret_access "upstox-market-data-token" "sa-reconciler"
grant_secret_access "icici-breeze-session-token" "sa-reconciler"

# Build and push multi-stage non-root container images in asia-south1.
gcloud artifacts repositories describe truepnl --location="${REGION}" --project="${PROJECT_ID}" >/dev/null 2>&1 || \
  gcloud artifacts repositories create truepnl --repository-format=docker --location="${REGION}" --project="${PROJECT_ID}"

docker build -f "${REPO_ROOT}/infra/docker/Dockerfile.web" -t "${AR_REPO}/truepnl-web:${IMAGE_TAG}" "${REPO_ROOT}"
docker build -f "${REPO_ROOT}/infra/docker/Dockerfile.api" -t "${AR_REPO}/truepnl-api:${IMAGE_TAG}" "${REPO_ROOT}"
docker build -f "${REPO_ROOT}/infra/docker/Dockerfile.ingestor" -t "${AR_REPO}/truepnl-ingestor:${IMAGE_TAG}" "${REPO_ROOT}"

docker push "${AR_REPO}/truepnl-web:${IMAGE_TAG}"
docker push "${AR_REPO}/truepnl-api:${IMAGE_TAG}"
docker push "${AR_REPO}/truepnl-ingestor:${IMAGE_TAG}"

# Deploy Cloud Run Services, Worker Pool, and Reconciler Job in asia-south1.
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "${TMP_DIR}"' EXIT

for MANIFEST in truepnl-web.yaml truepnl-api.yaml truepnl-ingestor-pool.yaml truepnl-reconciler-job.yaml; do
  sed -e "s/PROJECT_ID/${PROJECT_ID}/g" -e "s/:v1/:${IMAGE_TAG}/g" \
    "${SCRIPT_DIR}/${MANIFEST}" > "${TMP_DIR}/${MANIFEST}"
done

gcloud run services replace "${TMP_DIR}/truepnl-web.yaml" --region="${REGION}" --project="${PROJECT_ID}"
gcloud run services replace "${TMP_DIR}/truepnl-api.yaml" --region="${REGION}" --project="${PROJECT_ID}"
gcloud run worker-pools replace "${TMP_DIR}/truepnl-ingestor-pool.yaml" --region="${REGION}" --project="${PROJECT_ID}"
gcloud run jobs replace "${TMP_DIR}/truepnl-reconciler-job.yaml" --region="${REGION}" --project="${PROJECT_ID}"

gcloud run jobs add-iam-policy-binding truepnl-reconciler \
  --region="${REGION}" \
  --member="serviceAccount:sa-scheduler@${PROJECT_ID}.iam.gserviceaccount.com" \
  --role="roles/run.invoker" \
  --project="${PROJECT_ID}" >/dev/null

# Configure all 6 Asia/Kolkata IST Cloud Scheduler jobs targeting truepnl-reconciler.
RECON_URI="https://${REGION}-run.googleapis.com/apis/run.googleapis.com/v1/namespaces/${PROJECT_ID}/jobs/truepnl-reconciler:run"

upsert_reconciler_cron() {
  local job_name="$1"
  local schedule_expr="$2"
  local mode_flag="$3"
  local body="{\"overrides\":{\"containerOverrides\":[{\"args\":[\"--mode=${mode_flag}\"]}]}}"

  if gcloud scheduler jobs describe "${job_name}" --location="${REGION}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
    gcloud scheduler jobs update http "${job_name}" \
      --location="${REGION}" \
      --schedule="${schedule_expr}" \
      --time-zone="Asia/Kolkata" \
      --uri="${RECON_URI}" \
      --http-method=POST \
      --message-body="${body}" \
      --oauth-service-account-email="sa-scheduler@${PROJECT_ID}.iam.gserviceaccount.com" \
      --project="${PROJECT_ID}"
  else
    gcloud scheduler jobs create http "${job_name}" \
      --location="${REGION}" \
      --schedule="${schedule_expr}" \
      --time-zone="Asia/Kolkata" \
      --uri="${RECON_URI}" \
      --http-method=POST \
      --message-body="${body}" \
      --oauth-service-account-email="sa-scheduler@${PROJECT_ID}.iam.gserviceaccount.com" \
      --project="${PROJECT_ID}"
  fi
}

# 09:14 IST: contract master and expiry calendar sync
upsert_reconciler_cron "truepnl-recon-0914-ist" "14 9 * * 1-5" "master-sync"
# 15:00 IST: pending conditional order cutoff
upsert_reconciler_cron "truepnl-recon-1500-ist" "0 15 * * 1-5" "pending-cutoff"
# 15:15 IST: intraday MIS auto-square-off anchoring Line 3
upsert_reconciler_cron "truepnl-recon-1515-ist" "15 15 * * 1-5" "intraday-squareoff"
# 15:29 IST: Tuesday NSE and Thursday BSE option expiry settlement
upsert_reconciler_cron "truepnl-recon-1529-ist" "29 15 * * 1-5" "expiry-settlement"
# 15:31 IST: EOD 3-line reality curve and 5-badge forensic rollup
upsert_reconciler_cron "truepnl-recon-1531-ist" "31 15 * * 1-5" "eod-rollup"
# 00:05 IST: cross-channel RFC 6962 WORM Merkle anchor
upsert_reconciler_cron "truepnl-recon-0005-ist" "5 0 * * *" "worm-anchor"
