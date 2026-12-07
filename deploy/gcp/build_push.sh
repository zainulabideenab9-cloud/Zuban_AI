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

for name in PROJECT_ID REGION AR_REPOSITORY IMAGE_NAME; do
  require_value "$name"
done

if [[ -z "${TAG:-}" ]]; then
  if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    TAG="$(git rev-parse --short=12 HEAD)"
  else
    printf 'Set TAG when building outside a Git working tree.\n' >&2
    exit 2
  fi
fi

REGISTRY_HOST="${REGION}-docker.pkg.dev"
IMAGE_URI="${REGISTRY_HOST}/${PROJECT_ID}/${AR_REPOSITORY}/${IMAGE_NAME}:${TAG}"

gcloud auth configure-docker "$REGISTRY_HOST" --project "$PROJECT_ID" --quiet
docker build --pull --platform linux/amd64 -t "$IMAGE_URI" .
docker push "$IMAGE_URI"
printf '%s\n' "$IMAGE_URI"
