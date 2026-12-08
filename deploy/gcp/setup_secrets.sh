#!/usr/bin/env bash
set -euo pipefail

if [[ -z "${PROJECT_ID:-}" || "$PROJECT_ID" == *YOUR_* ]]; then
  printf 'Set PROJECT_ID to an existing GCP project ID.\n' >&2
  exit 2
fi

gcloud services enable secretmanager.googleapis.com --project "$PROJECT_ID"

# Create secret containers only. This script never accepts or uploads values.
for secret_name in DATABASE_URL WHATSAPP_VERIFY_TOKEN WHATSAPP_APP_SECRET WHATSAPP_ACCESS_TOKEN; do
  if gcloud secrets describe "$secret_name" --project "$PROJECT_ID" >/dev/null 2>&1; then
    printf 'Secret resource already exists: %s\n' "$secret_name"
  else
    gcloud secrets create "$secret_name" \
      --replication-policy=automatic \
      --project "$PROJECT_ID"
    printf 'Created empty secret resource: %s\n' "$secret_name"
  fi
done

printf '\nNo secret versions or values were created. Add values using an approved secure process.\n'
