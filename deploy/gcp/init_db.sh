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

for name in PROJECT_ID REGION JOB_NAME IMAGE_URI RUNTIME_SERVICE_ACCOUNT CLOUD_SQL_INSTANCE; do
  require_value "$name"
done

# One-off additive bootstrap: creates missing tables, including the Chunk 10
# WhatsApp inbound deduplication table. It does not alter existing tables and
# is not a replacement for a general migration framework.
gcloud run jobs deploy "$JOB_NAME" \
  --image "$IMAGE_URI" \
  --project "$PROJECT_ID" \
  --region "$REGION" \
  --service-account "$RUNTIME_SERVICE_ACCOUNT" \
  --set-cloudsql-instances "$CLOUD_SQL_INSTANCE" \
  --set-secrets "DATABASE_URL=DATABASE_URL:latest" \
  --command python \
  --args=-m,zuban_ai.db_init \
  --task-timeout 600s \
  --max-retries 0 \
  --quiet

gcloud run jobs execute "$JOB_NAME" --project "$PROJECT_ID" --region "$REGION" --wait
