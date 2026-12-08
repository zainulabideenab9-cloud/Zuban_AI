#!/usr/bin/env bash
set -euo pipefail

require_value() {
  local name="$1"
  local value="${!name:-}"
  if [[ -z "$value" || "$value" == *YOUR_* ]]; then
    printf 'Missing or placeholder value: %s\n' "$name" >&2
    exit 2
  fi
}

# Public access is intentional only for the isolated webhook-only entry point.
if [[ "${CONFIRM_PUBLIC_WEBHOOK_SERVICE:-}" != "YES" ]]; then
  echo "Set CONFIRM_PUBLIC_WEBHOOK_SERVICE=YES only after reviewing the public webhook architecture." >&2
  exit 2
fi

for name in PROJECT_ID REGION WHATSAPP_WEBHOOK_SERVICE_NAME IMAGE_URI RUNTIME_SERVICE_ACCOUNT \
            CLOUD_SQL_INSTANCE WHATSAPP_PHONE_NUMBER_ID WHATSAPP_BUSINESS_ACCOUNT_ID; do
  require_value "$name"
done

# This service runs zuban_ai.webhook_app:app, which does not mount dashboard or
# evaluation routes. The main zuban_ai.main:app service must remain private.
gcloud run deploy "$WHATSAPP_WEBHOOK_SERVICE_NAME" \
  --image "$IMAGE_URI" \
  --project "$PROJECT_ID" \
  --region "$REGION" \
  --service-account "$RUNTIME_SERVICE_ACCOUNT" \
  --set-cloudsql-instances "$CLOUD_SQL_INSTANCE" \
  --set-secrets "DATABASE_URL=DATABASE_URL:latest,WHATSAPP_VERIFY_TOKEN=WHATSAPP_VERIFY_TOKEN:latest,WHATSAPP_APP_SECRET=WHATSAPP_APP_SECRET:latest,WHATSAPP_ACCESS_TOKEN=WHATSAPP_ACCESS_TOKEN:latest" \
  --set-env-vars "ENVIRONMENT=production,WHATSAPP_ALLOW_UNSIGNED_WEBHOOKS=false,WHATSAPP_PHONE_NUMBER_ID=${WHATSAPP_PHONE_NUMBER_ID},WHATSAPP_BUSINESS_ACCOUNT_ID=${WHATSAPP_BUSINESS_ACCOUNT_ID},WHATSAPP_GRAPH_API_VERSION=v27.0,WHATSAPP_API_TIMEOUT_SECONDS=5,WHATSAPP_MAX_RETRIES=1,WHATSAPP_RETRY_BASE_SECONDS=0.5,WHATSAPP_WEBHOOK_MAX_BODY_BYTES=1048576,WHATSAPP_DEDUPE_LEASE_SECONDS=300,WEBHOOK_RATE_LIMIT_PER_MINUTE=120,MODEL_REGISTRY_PATH=data/registry/models.json" \
  --command uvicorn \
  --args "zuban_ai.webhook_app:app,--host,0.0.0.0,--port,8080" \
  --timeout 20s \
  --max-instances 5 \
  --concurrency 10 \
  --allow-unauthenticated \
  --quiet

printf 'Public webhook service deployed. Main dashboard service must remain private.\n'
