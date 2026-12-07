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

for name in PROJECT_ID REGION SERVICE_NAME IMAGE_URI RUNTIME_SERVICE_ACCOUNT CLOUD_SQL_INSTANCE; do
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
  --set-env-vars "ENVIRONMENT=production,LOG_LEVEL=INFO,MODEL_REGISTRY_PATH=data/registry/models.json,WEBHOOK_RATE_LIMIT_PER_MINUTE=120,CONVERSATION_SESSION_TTL_SECONDS=1800" \
  --set-secrets "DATABASE_URL=DATABASE_URL:latest,WHATSAPP_VERIFY_TOKEN=WHATSAPP_VERIFY_TOKEN:latest,WHATSAPP_APP_SECRET=WHATSAPP_APP_SECRET:latest" \
  --no-allow-unauthenticated \
  --quiet
