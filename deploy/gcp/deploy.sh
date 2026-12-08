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

for name in PROJECT_ID REGION SERVICE_NAME IMAGE_URI RUNTIME_SERVICE_ACCOUNT CLOUD_SQL_INSTANCE WHATSAPP_PHONE_NUMBER_ID WHATSAPP_BUSINESS_ACCOUNT_ID; do
  require_value "$name"
done

# Keep the service private by default. Public webhook access requires a separate
# security decision because the current dashboard has no authentication layer.
gcloud run deploy "$SERVICE_NAME" \
  --image "$IMAGE_URI" \
  --project "$PROJECT_ID" \
  --region "$REGION" \
  --platform managed \
  --port 8080 \
  --service-account "$RUNTIME_SERVICE_ACCOUNT" \
  --add-cloudsql-instances "$CLOUD_SQL_INSTANCE" \
  --set-env-vars "ENVIRONMENT=production,LOG_LEVEL=INFO,MODEL_REGISTRY_PATH=data/registry/models.json,WEBHOOK_RATE_LIMIT_PER_MINUTE=120,CONVERSATION_SESSION_TTL_SECONDS=1800,WHATSAPP_ALLOW_UNSIGNED_WEBHOOKS=false,WHATSAPP_PHONE_NUMBER_ID=${WHATSAPP_PHONE_NUMBER_ID:-},WHATSAPP_BUSINESS_ACCOUNT_ID=${WHATSAPP_BUSINESS_ACCOUNT_ID:-},WHATSAPP_GRAPH_API_VERSION=v27.0,WHATSAPP_API_TIMEOUT_SECONDS=5,WHATSAPP_MAX_RETRIES=1,WHATSAPP_RETRY_BASE_SECONDS=0.5,WHATSAPP_WEBHOOK_MAX_BODY_BYTES=1048576,WHATSAPP_DEDUPE_LEASE_SECONDS=300" \
  --set-secrets "DATABASE_URL=DATABASE_URL:latest,WHATSAPP_VERIFY_TOKEN=WHATSAPP_VERIFY_TOKEN:latest,WHATSAPP_APP_SECRET=WHATSAPP_APP_SECRET:latest,WHATSAPP_ACCESS_TOKEN=WHATSAPP_ACCESS_TOKEN:latest" \
  --no-allow-unauthenticated \
  --quiet
