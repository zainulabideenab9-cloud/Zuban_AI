# Zuban AI deployment runbook — Cloud Run package (not deployed)

**Deployment status:** Chunk 9 adds deployment tooling and documentation only. No live GCP project, Artifact Registry repository, Cloud Run service/revision, runtime identity, Secret Manager value, Cloud SQL instance, or production traffic was created or tested. All values below are placeholders. Do not interpret these commands as evidence of a deployment.

## 1. Runtime configuration

| Variable | Required for Cloud Run | Purpose / safe handling |
|---|---:|---|
| `PORT` | Supplied by Cloud Run | Container listens on this port; Docker fallback is `8080`. |
| `ENVIRONMENT` | Yes | Set to `production`. |
| `DATABASE_URL` | Yes for production commerce workflows | Store the complete PostgreSQL URL in Secret Manager. SQLite remains the local default only; Cloud Run's writable filesystem is ephemeral. |
| `MODEL_REGISTRY_PATH` | Yes | Default `data/registry/models.json`; the hardened image copies this file. |
| `WHATSAPP_VERIFY_TOKEN` | Yes for Meta GET verification | Secret Manager reference only; compared in constant time. |
| `WHATSAPP_APP_SECRET` | Yes for production POST webhooks | Secret Manager reference only; production fails closed if absent and rejects missing/invalid raw-body signatures. |
| `WHATSAPP_ACCESS_TOKEN` | Yes for outbound messages | System User token in Secret Manager; never log or commit. |
| `WHATSAPP_PHONE_NUMBER_ID` | Yes for outbound messages | Non-secret Meta Phone Number ID; not the visible phone number. |
| `WHATSAPP_BUSINESS_ACCOUNT_ID` | Recommended | Non-secret WABA identifier for configuration/operations. |
| `WHATSAPP_GRAPH_API_VERSION` | No | Defaults to `v27.0` as of 2026-12-08; check Meta's version changelog before go-live. |
| `WHATSAPP_API_TIMEOUT_SECONDS` | No | Defaults to 5 seconds. |
| `WHATSAPP_MAX_RETRIES` | No | Defaults to one bounded retry for transient errors. |
| `WHATSAPP_RETRY_BASE_SECONDS` | No | Defaults to 0.5 seconds. |
| `WHATSAPP_ALLOW_UNSIGNED_WEBHOOKS` | No | Local development opt-in only; production always requires signatures. |
| `WHATSAPP_WEBHOOK_MAX_BODY_BYTES` | No | Defaults to 1 MiB. |
| `WHATSAPP_DEDUPE_LEASE_SECONDS` | No | Defaults to 300 seconds for stale inbound claims. |
| `WEBHOOK_RATE_LIMIT_PER_MINUTE` | No | Process-local limit; default `120`, not a distributed abuse-control mechanism. |
| `CONVERSATION_SESSION_TTL_SECONDS` | No | Process-local session TTL; default `1800`, not shared between instances. |
| `LOG_LEVEL` | No | Default `INFO`. |
| `ASR_PROVIDER` / `TTS_PROVIDER` | No | Defaults are unavailable; no production speech adapter is included. |

`WHATSAPP_ALLOW_UNSIGNED_WEBHOOKS=true` is for local development only; production mode always fails closed without `WHATSAPP_APP_SECRET` and a valid signature. `ZUBAN_TEST_ENCRYPTION_KEY` is for local/test AES-GCM fixtures only. Do not configure it in production. The current code does not implement production KMS-backed PII encryption.

## 2. Database lifecycle

### Local SQLite

`DATABASE_URL` continues to default to `sqlite:///./zuban_ai.db`. Schema creation is now explicit rather than occurring inside request dependency resolution:

```bash
python -m zuban_ai.db_init
```

Run this before exercising Meta-envelope webhook paths. Chunk 10 adds the `whatsapp_inbound_messages` table; SQLAlchemy `create_all()` creates missing tables without altering existing tables. Tests initialize their isolated databases explicitly. `get_db_session()` only opens and closes sessions; it does not execute DDL.

### Cloud SQL PostgreSQL

The image installs the optional `postgres` dependency extra, which includes `psycopg`. Use a Cloud SQL instance connection name in the form `PROJECT_ID:REGION:INSTANCE_NAME`, attach it to Cloud Run, and store a URL like the following as the `DATABASE_URL` secret version:

```text
postgresql+psycopg://DB_USER:URL_ENCODED_DB_PASSWORD@/DB_NAME?host=/cloudsql/PROJECT_ID:REGION:INSTANCE_NAME
```

URL-encode reserved characters in the database password. Grant the Cloud Run runtime service account `roles/cloudsql.client` and `roles/secretmanager.secretAccessor` on the `DATABASE_URL` secret. The `deploy/gcp/deploy.sh` script attaches the Cloud SQL instance and binds the secret reference.

**Schema boundary:** `python -m zuban_ai.db_init` uses SQLAlchemy `Base.metadata.create_all()` to create missing tables, including the additive Chunk 10 inbound-idempotency table; it does not alter existing tables. Run it as a one-off Cloud Run Job with `deploy/gcp/init_db.sh` only after a database backup/review and after the `DATABASE_URL` secret version exists. It is not a general migration framework. Before altering existing production tables, introduce and review a migration system such as Alembic.

No PostgreSQL database, connection, secret version, or migration was created in Chunk 9.

## 3. Local container checks

From the repository root:

```bash
docker compose build
docker compose up -d
docker compose exec backend python -m zuban_ai.db_init
curl -fsS http://localhost:8000/health/live
curl -fsS http://localhost:8000/health/ready
docker compose down
```

Compose maps host port `8000` to container port `8080`. The local SQLite database lives in the container filesystem unless a volume is configured; it is not durable across container replacement. For durable data, use the separately provisioned Cloud SQL service.

## 4. GCP prerequisites and exact commands (not executed)

Replace every placeholder with approved values. These commands provision billable or security-sensitive resources and must be run only by an authorized operator after review.

### 4.1 Set non-secret variables

```bash
export PROJECT_ID=YOUR_GCP_PROJECT_ID
export PROJECT_NUMBER=YOUR_GCP_PROJECT_NUMBER
export REGION=YOUR_GCP_REGION
export SERVICE_NAME=zuban-ai
export AR_REPOSITORY=YOUR_ARTIFACT_REGISTRY_REPOSITORY
export IMAGE_NAME=zuban-ai
export RUNTIME_SERVICE_ACCOUNT=YOUR_RUNTIME_SERVICE_ACCOUNT_EMAIL
export DEPLOYER_SERVICE_ACCOUNT=YOUR_GITHUB_DEPLOYER_SERVICE_ACCOUNT_EMAIL
export CLOUD_SQL_INSTANCE=YOUR_PROJECT_ID:YOUR_REGION:YOUR_INSTANCE_NAME
export JOB_NAME=zuban-ai-db-init
```

Confirm the selected project explicitly:

```bash
gcloud projects describe "$PROJECT_ID" --format='value(projectId,projectNumber)'
```

### 4.2 Enable APIs and create the Artifact Registry repository

```bash
gcloud services enable \
  run.googleapis.com \
  artifactregistry.googleapis.com \
  secretmanager.googleapis.com \
  iam.googleapis.com \
  iamcredentials.googleapis.com \
  sts.googleapis.com \
  sqladmin.googleapis.com \
  --project "$PROJECT_ID"

gcloud artifacts repositories create "$AR_REPOSITORY" \
  --repository-format=docker \
  --location="$REGION" \
  --project "$PROJECT_ID"
```

If the repository already exists, inspect it rather than creating a duplicate:

```bash
gcloud artifacts repositories describe "$AR_REPOSITORY" \
  --location="$REGION" --project "$PROJECT_ID"
```

### 4.3 Identity and IAM

Create dedicated identities if they do not already exist (choose names and review organization policy first):

```bash
gcloud iam service-accounts create zuban-ai-runtime \
  --display-name="Zuban AI Cloud Run runtime" --project "$PROJECT_ID"

gcloud iam service-accounts create zuban-ai-github-deployer \
  --display-name="Zuban AI GitHub OIDC deployer" --project "$PROJECT_ID"
```

Use the actual resulting service-account emails for `RUNTIME_SERVICE_ACCOUNT` and `DEPLOYER_SERVICE_ACCOUNT`. Do not create service-account keys.

Create a Workload Identity Federation pool/provider restricted to the exact GitHub repository and protected deployment ref. Replace `OWNER/REPO` and `main` with the actual repository owner/name and approved branch:

```bash
export WIF_POOL_ID=YOUR_WIF_POOL_ID
export WIF_PROVIDER_ID=YOUR_WIF_PROVIDER_ID

gcloud iam workload-identity-pools create "$WIF_POOL_ID" \
  --project "$PROJECT_ID" --location=global \
  --display-name="GitHub Actions for Zuban AI"

gcloud iam workload-identity-pools providers create-oidc "$WIF_PROVIDER_ID" \
  --project "$PROJECT_ID" --location=global \
  --workload-identity-pool="$WIF_POOL_ID" \
  --display-name="GitHub Actions OIDC" \
  --issuer-uri="https://token.actions.githubusercontent.com" \
  --attribute-mapping="google.subject=assertion.sub,attribute.repository=assertion.repository,attribute.ref=assertion.ref" \
  --attribute-condition="assertion.repository == 'OWNER/REPO' && assertion.ref == 'refs/heads/main'"

gcloud iam service-accounts add-iam-policy-binding "$DEPLOYER_SERVICE_ACCOUNT" \
  --project "$PROJECT_ID" \
  --role="roles/iam.workloadIdentityUser" \
  --member="principalSet://iam.googleapis.com/projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/${WIF_POOL_ID}/attribute.repository/OWNER/REPO"
```

Grant the deployer service account the minimum reviewed roles. These example grants are project/repository scoped where the corresponding IAM policy supports it; use an organization-approved custom role or narrower resource policy where possible:

```bash
gcloud artifacts repositories add-iam-policy-binding "$AR_REPOSITORY" \
  --location "$REGION" --project "$PROJECT_ID" \
  --member="serviceAccount:${DEPLOYER_SERVICE_ACCOUNT}" \
  --role="roles/artifactregistry.writer"

gcloud projects add-iam-policy-binding "$PROJECT_ID" \
  --member="serviceAccount:${DEPLOYER_SERVICE_ACCOUNT}" \
  --role="roles/run.admin"

gcloud projects add-iam-policy-binding "$PROJECT_ID" \
  --member="serviceAccount:${DEPLOYER_SERVICE_ACCOUNT}" \
  --role="roles/serviceusage.serviceUsageConsumer"

gcloud iam service-accounts add-iam-policy-binding "$RUNTIME_SERVICE_ACCOUNT" \
  --project "$PROJECT_ID" \
  --member="serviceAccount:${DEPLOYER_SERVICE_ACCOUNT}" \
  --role="roles/iam.serviceAccountUser"

gcloud projects add-iam-policy-binding "$PROJECT_ID" \
  --member="serviceAccount:${RUNTIME_SERVICE_ACCOUNT}" \
  --role="roles/cloudsql.client"
```

Grant `roles/cloudsql.client` only when Cloud SQL is used. The runtime secret-accessor bindings are shown below.

The GitHub repository variables required by `.github/workflows/deploy-gcp.yml` are:

- `GCP_PROJECT_ID`
- `GCP_REGION`
- `GCP_SERVICE_NAME`
- `GCP_AR_REPOSITORY`
- `GCP_RUNTIME_SERVICE_ACCOUNT`
- `GCP_CLOUD_SQL_INSTANCE`
- `WHATSAPP_PHONE_NUMBER_ID` (non-secret Meta Phone Number ID)
- `WHATSAPP_BUSINESS_ACCOUNT_ID` (non-secret WABA ID)
- `GCP_WIF_PROVIDER` — full provider resource name
- `GCP_DEPLOYER_SERVICE_ACCOUNT`

Grant the deployer only the permissions required to push to the selected Artifact Registry repository, deploy the Cloud Run service, use the runtime service account, and consume project APIs. Evaluate `roles/artifactregistry.writer`, `roles/run.admin`, `roles/iam.serviceAccountUser`, and `roles/serviceusage.serviceUsageConsumer`; scope grants as narrowly as the platform permits. Grant the runtime identity only `roles/secretmanager.secretAccessor` on its required secrets and `roles/cloudsql.client` for Cloud SQL. See `deploy/gcp/IAM.md`.

### 4.4 Create Secret Manager resource names (no values)

```bash
export PROJECT_ID=YOUR_GCP_PROJECT_ID
./deploy/gcp/setup_secrets.sh
```

The script creates only these empty resource names: `DATABASE_URL`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_APP_SECRET`, and `WHATSAPP_ACCESS_TOKEN`. It never adds secret versions or accepts values. Add approved values separately through your organization's secure secret-entry process. For example, pass a securely provisioned file through standard input rather than placing a value in a command argument:

```bash
gcloud secrets versions add DATABASE_URL --data-file=- --project "$PROJECT_ID" < /SECURE/PATH/database_url.txt
gcloud secrets versions add WHATSAPP_VERIFY_TOKEN --data-file=- --project "$PROJECT_ID" < /SECURE/PATH/whatsapp_verify_token.txt
gcloud secrets versions add WHATSAPP_APP_SECRET --data-file=- --project "$PROJECT_ID" < /SECURE/PATH/whatsapp_app_secret.txt
gcloud secrets versions add WHATSAPP_ACCESS_TOKEN --data-file=- --project "$PROJECT_ID" < /SECURE/PATH/whatsapp_access_token.txt
```

Protect and remove those temporary files according to policy. Do not put values in GitHub variables, workflow files, shell history, `.env.example`, Docker build arguments, or logs.

The deploy scripts reference `:latest`; deployment cannot succeed until the required secret resources have approved versions. Grant the runtime identity access to each secret:

```bash
for SECRET_NAME in DATABASE_URL WHATSAPP_VERIFY_TOKEN WHATSAPP_APP_SECRET WHATSAPP_ACCESS_TOKEN; do
  gcloud secrets add-iam-policy-binding "$SECRET_NAME" \
    --project "$PROJECT_ID" \
    --member="serviceAccount:${RUNTIME_SERVICE_ACCOUNT}" \
    --role="roles/secretmanager.secretAccessor"
done
```

### 4.5 Build and push the image

Authenticate locally with an approved Google identity, then:

```bash
export TAG="$(git rev-parse --short=12 HEAD)"
./deploy/gcp/build_push.sh
export IMAGE_URI="${REGION}-docker.pkg.dev/${PROJECT_ID}/${AR_REPOSITORY}/${IMAGE_NAME}:${TAG}"
printf '%s\n' "$IMAGE_URI"
```

The script builds for `linux/amd64`, uses the repository Dockerfile, and pushes an immutable commit-derived tag to Artifact Registry. The `.dockerignore` excludes `.env` files, local databases, tests, reports, caches, and key files. Review the final image and scan it according to organizational policy.

### 4.6 Bootstrap a newly created Cloud SQL database

Only after Cloud SQL is provisioned, its connection name is correct, the `DATABASE_URL` secret has a valid version, and the runtime identity has Cloud SQL/Secret Manager permissions:

```bash
export PROJECT_ID=YOUR_GCP_PROJECT_ID
export REGION=YOUR_GCP_REGION
export JOB_NAME=zuban-ai-db-init
export IMAGE_URI=YOUR_ARTIFACT_REGISTRY_IMAGE_URI
export RUNTIME_SERVICE_ACCOUNT=YOUR_RUNTIME_SERVICE_ACCOUNT_EMAIL
export CLOUD_SQL_INSTANCE=YOUR_PROJECT_ID:YOUR_REGION:YOUR_INSTANCE_NAME
./deploy/gcp/init_db.sh
```

This runs `python -m zuban_ai.db_init` as a one-off Cloud Run Job. After backup/review, it can create missing tables such as the Chunk 10 inbound-idempotency table without altering existing tables. It is not a general upgrade/migration framework.

### 4.7 Deploy a private Cloud Run service

```bash
export PROJECT_ID=YOUR_GCP_PROJECT_ID
export REGION=YOUR_GCP_REGION
export SERVICE_NAME=zuban-ai
export IMAGE_URI=YOUR_ARTIFACT_REGISTRY_IMAGE_URI
export RUNTIME_SERVICE_ACCOUNT=YOUR_RUNTIME_SERVICE_ACCOUNT_EMAIL
export CLOUD_SQL_INSTANCE=YOUR_PROJECT_ID:YOUR_REGION:YOUR_INSTANCE_NAME
export WHATSAPP_PHONE_NUMBER_ID=YOUR_WHATSAPP_PHONE_NUMBER_ID
export WHATSAPP_BUSINESS_ACCOUNT_ID=YOUR_WHATSAPP_BUSINESS_ACCOUNT_ID
./deploy/gcp/deploy.sh
```

The script binds the four Secret Manager references (database, Verify Token, App Secret, access token), attaches Cloud SQL, configures the Graph API settings, listens on port `8080`, and uses `--no-allow-unauthenticated`. It does not create a database, secrets, IAM identities, or a public invoker binding. The main service remains private and must not be exposed to Meta.

An alternative is the reviewed Knative service template in `deploy/gcp/service.yaml`. With `envsubst` installed and all placeholders exported (including `PROJECT_NUMBER`):

```bash
rendered_service_yaml="$(mktemp)"
trap 'rm -f "$rendered_service_yaml"' EXIT
envsubst < deploy/gcp/service.yaml > "$rendered_service_yaml"
gcloud run services replace "$rendered_service_yaml" \
  --project "$PROJECT_ID" --region "$REGION"
```

### 4.8 Deploy the separate public webhook-only service (operator review required)

Do not use this step until the Meta live-setup checklist and the public ingress design have been approved. The public service runs `zuban_ai.webhook_app:app`; it does not mount the dashboard or evaluation routes. The main service above stays private.

```bash
export PROJECT_ID=YOUR_GCP_PROJECT_ID
export REGION=YOUR_GCP_REGION
export WHATSAPP_WEBHOOK_SERVICE_NAME=zuban-ai-whatsapp-webhook
export IMAGE_URI=YOUR_ARTIFACT_REGISTRY_IMAGE_URI
export RUNTIME_SERVICE_ACCOUNT=YOUR_RUNTIME_SERVICE_ACCOUNT_EMAIL
export CLOUD_SQL_INSTANCE=YOUR_PROJECT_ID:YOUR_REGION:YOUR_INSTANCE_NAME
export WHATSAPP_PHONE_NUMBER_ID=YOUR_WHATSAPP_PHONE_NUMBER_ID
export WHATSAPP_BUSINESS_ACCOUNT_ID=YOUR_WHATSAPP_BUSINESS_ACCOUNT_ID
# Set only after explicit security review of the separate webhook-only service.
export CONFIRM_PUBLIC_WEBHOOK_SERVICE=YES
./deploy/gcp/deploy_whatsapp_webhook.sh
```

The script explicitly applies `--allow-unauthenticated` only to this isolated service and has a confirmation guard. Obtain its HTTPS URL from Cloud Run and configure Meta's callback as `https://SERVICE_URL/webhook/whatsapp`. The callback URL is not available until the service has actually been deployed. Do not run this command as part of the current source-package verification.

### 4.9 Verify the service

```bash
export BASE_URL="$(gcloud run services describe "$SERVICE_NAME" \
  --project "$PROJECT_ID" --region "$REGION" \
  --format='value(status.url)')"
./deploy/gcp/smoke_test.sh
```

For a private service, the smoke script uses `gcloud auth print-identity-token` when available. Alternatively set `CLOUD_RUN_AUTH_TOKEN` in the current shell without printing it. The script checks `/health/live` and requires `/health/ready` to report both `database: true` and `model_registry: true`. Cloud Run startup/liveness probes use `/health/live`; the smoke script performs the separate readiness assertion.

## 5. GitHub Actions OIDC deployment

`.github/workflows/deploy-gcp.yml` is manual-dispatch only and is restricted to `refs/heads/main`. It runs Ruff, pytest, and the >=80% coverage gate before building/pushing and deploying. It uses `google-github-actions/auth` with Workload Identity Federation and `id-token: write`; no service-account key or private key is stored in the workflow. Configure the repository variables listed in section 4.3, including the non-secret `WHATSAPP_PHONE_NUMBER_ID` and `WHATSAPP_BUSINESS_ACCOUNT_ID`, only after the GCP identities and WIF provider exist. The workflow expects the Cloud SQL instance and all four Secret Manager secret versions to be provisioned.

The regular `.github/workflows/tests.yml` runs on pushes and pull requests and enforces Ruff plus coverage >=80% independently of deployment.

## 6. Public webhook and dashboard security boundary

The main service (`zuban_ai.main:app`) contains `/dashboard` and evaluation APIs that do not implement application authentication. It must remain private (`--no-allow-unauthenticated`). Meta webhook callbacks cannot normally present a Google IAM identity token.

Chunk 10 adds a separate `zuban_ai.webhook_app:app` entry point that mounts only `/webhook/whatsapp` and `/health/*`. The recommended topology is two Cloud Run services using the same image but different ASGI entry points:

- **Private main service:** `zuban_ai.main:app`, dashboard/evaluation/admin surface, Cloud Run IAM required.
- **Public webhook service:** `zuban_ai.webhook_app:app`, only Meta webhook and health routes, public HTTPS callback, strict POST HMAC signature verification, GET Verify Token comparison, body-size limit, and rate limit.

A dedicated template (`deploy/gcp/service-whatsapp-webhook.yaml`) and guarded deployment script (`deploy/gcp/deploy_whatsapp_webhook.sh`) are included. The script requires `CONFIRM_PUBLIC_WEBHOOK_SERVICE=YES` and applies public invocation only to the webhook-only service. Review its route list, runtime IAM, Cloud SQL access, Secret Manager access, scaling, monitoring, and Meta callback requirements before setting the guard. Do not deploy the public service until the operator has approved the architecture.

The webhook processes events and performs a bounded synchronous outbound send. The client defaults to a 5-second request timeout and one retry; 408/429/5xx and transport errors are retried with bounded backoff. A durable Cloud Tasks/Pub/Sub queue is not included, so large batches or high sustained volume should be moved to a durable worker before production scale. An ambiguous network timeout can result in a duplicate outbound send on retry.

The inbound `whatsapp_inbound_messages` table provides persistent message-ID deduplication. Run the reviewed additive schema bootstrap before enabling the webhook service. The existing in-memory session store and rate limiter remain per-instance and are not distributed controls.

## 7. Rollback

List revisions and identify the previous known-good revision:

```bash
gcloud run revisions list \
  --service "$SERVICE_NAME" --project "$PROJECT_ID" --region "$REGION"
```

Route all traffic back to the previous revision (replace the placeholder with the exact revision name returned above):

```bash
gcloud run services update-traffic "$SERVICE_NAME" \
  --to-revisions="PREVIOUS_REVISION=100" \
  --project "$PROJECT_ID" --region "$REGION"
```

Verify the restored revision with `deploy/gcp/smoke_test.sh`, inspect logs, and record the image digest/revision. If a secret was exposed, rotate it through the approved Secret Manager process and deploy a new revision. Do not roll back database schema changes blindly; use a backup and a reviewed recovery plan.

## 8. Chunk 10 evidence and boundaries

- Deployment templates and scripts: **added locally**.
- Local test suite: **123 tests pass, 0 fail** (96-test prior baseline retained plus 27 new tests).
- Coverage: **81.33%** with the configured 80% minimum.
- Ruff: declared in `.[dev]` and CI, but local execution was unavailable because Ruff was not installed and package-index access failed.
- Meta app, WABA, phone number, tokens, public callback URL, GCP project, Artifact Registry, Cloud Run services, Secret Manager values, and Cloud SQL database: **not created**.
- No Meta API call, GitHub push, GitHub OIDC setup, image push, deployment, public traffic, or live smoke test was performed.
