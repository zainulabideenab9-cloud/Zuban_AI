#!/usr/bin/env bash
set -euo pipefail

if [[ -z "${BASE_URL:-}" ]]; then
  printf 'Set BASE_URL, for example https://SERVICE-URL.\n' >&2
  exit 2
fi
BASE_URL="${BASE_URL%/}"
TOKEN="${CLOUD_RUN_AUTH_TOKEN:-}"
if [[ -z "$TOKEN" ]] && command -v gcloud >/dev/null 2>&1; then
  TOKEN="$(gcloud auth print-identity-token 2>/dev/null || true)"
fi

curl_args=(--fail --silent --show-error --max-time 15)
if [[ -n "$TOKEN" ]]; then
  curl_args+=(--header "Authorization: Bearer ${TOKEN}")
fi

live_json="$(curl "${curl_args[@]}" "${BASE_URL}/health/live")"
printf '%s\n' "$live_json"
python -c 'import json,sys; data=json.load(sys.stdin); sys.exit(0 if data.get("status") == "live" else 1)' <<<"$live_json"

ready_json="$(curl "${curl_args[@]}" "${BASE_URL}/health/ready")"
printf '%s\n' "$ready_json"
python -c 'import json,sys; data=json.load(sys.stdin); checks=data.get("checks", {}); sys.exit(0 if data.get("status") == "ready" and checks.get("database") is True and checks.get("model_registry") is True else 1)' <<<"$ready_json"

printf 'Cloud Run smoke checks passed.\n'
