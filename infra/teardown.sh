#!/usr/bin/env bash
# Human-confirmed teardown script for TrueP&L Cloud Run, Scheduler, and Artifact Registry resources.
set -euo pipefail

PROJECT_ID="${PROJECT_ID:?Set PROJECT_ID before running infra/teardown.sh}"
REGION="${REGION:-asia-south1}"

echo "WARNING: This will delete TrueP&L Cloud Scheduler jobs, Cloud Run services/jobs, and container images in ${PROJECT_ID} (${REGION})."
read -r -p "Type DELETE to confirm teardown: " CONFIRM
if [[ "${CONFIRM}" != "DELETE" ]]; then
  echo "Aborted teardown."
  exit 1
fi

# Delete scheduled IST reconciler cron jobs if present.
for CRON in truepnl-recon-0914-ist truepnl-recon-1500-ist truepnl-recon-1515-ist truepnl-recon-1529-ist truepnl-recon-1531-ist truepnl-recon-0005-ist; do
  gcloud scheduler jobs delete "${CRON}" --location="${REGION}" --project="${PROJECT_ID}" --quiet >/dev/null 2>&1 || true
done

# Delete Cloud Run services and jobs in asia-south1.
for SVC in truepnl truepnl-web truepnl-api; do
  gcloud run services delete "${SVC}" --region="${REGION}" --project="${PROJECT_ID}" --quiet >/dev/null 2>&1 || true
done
gcloud run jobs delete truepnl-reconciler --region="${REGION}" --project="${PROJECT_ID}" --quiet >/dev/null 2>&1 || true

# Delete the Artifact Registry Docker repository in asia-south1.
gcloud artifacts repositories delete truepnl --location="${REGION}" --project="${PROJECT_ID}" --quiet >/dev/null 2>&1 || true

echo "[OK] TrueP&L compute and container resources torn down in ${PROJECT_ID} (${REGION})."
