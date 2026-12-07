# Zuban AI deployment runbook — Cloud Run package (not deployed)

**Deployment status:** Chunk 9 adds deployment tooling and documentation only. No live GCP project, Artifact Registry repository, Cloud Run service/revision, runtime identity, Secret Manager value, Cloud SQL instance, or production traffic was created or tested. All values below are placeholders. Do not interpret these commands as evidence of a deployment.

## 1. Runtime configuration

| Variable | Required for Cloud Run | Purpose / safe handling |
|---|---:|---|
| `PORT` | Supplied by Cloud Run | Container listens on this port; Docker fallback is `8080`. |
| `ENVIRONMENT` | Yes | Set to `production`. |
| `DATABASE_URL` | Yes for production commerce workflows | Store the complete PostgreSQL URL in Secret Manager. SQLite remains the local default only; Cloud Run's writable filesystem is ephemeral. |
| `MODEL_REGISTRY_PATH` | Yes | Default `data/registry/models.json`; the hardened image copies this file. |
| `WHATSAPP_VERIFY_TOKEN` | When configuring Meta verification | Secret Manager reference only. |
| `WHATSAPP_APP_SECRET` | When accepting signed Meta POSTs | Secret Manager reference only; invalid/missing signatures are rejected when configured. |
| `WEBHOOK_RATE_LIMIT_PER_MINUTE` | No | Process-local limit; default `120`, not a distributed abuse-control mechanism. |
| `CONVERSATION_SESSION_TTL_SECONDS` | No | Process-local session TTL; default `1800`, not shared between instances. |
| `LOG_LEVEL` | No | Default `INFO`. |
| `ASR_PROVIDER` / `TTS_PROVIDER` | No | Defaults are unavailable; no production speech adapter is included. |

`ZUBAN_TEST_ENCRYPTION_KEY` is for local/test AES-GCM fixtures only. Do not configure it in production. The current code does not implement production KMS-backed PII encryption.

## 2. Database lifecycle

### Local SQLite

`DATABASE_URL` continues to default to `sqlite:///./zuban_ai.db`. Schema creation is now explicit rather than occurring inside request dependency resolution:

```bash
python -m zuban_ai.db_init
```

Run this once for a new local database before exercising commerce webhook paths. Tests initialize their isolated databases explicitly. `get_db_session()` only opens and closes sessions; it does not execute DDL.

### Cloud SQL PostgreSQL

The image installs the optional `postgres` dependency extra, which includes `psycopg`. Use a Cloud SQL instance connection name in the form `PROJECT_ID:REGION:INSTANCE_NAME`, attach it to Cloud Run, and store a URL like the following as the `DATABASE_URL` secret version:

```text
postgresql+psycopg://DB_USER:URL_ENCODED_DB_PASSWORD@/DB_NAME?host=/cloudsql/PROJECT_ID:REGION:INSTANCE_NAME
```

URL-encode reserved characters in the database password. Grant the Cloud Run runtime service account `roles/cloudsql.client` and `roles/secretmanager.secretAccessor` on the `DATABASE_URL` secret. The `deploy/gcp/deploy.sh` script attaches the Cloud SQL instance and binds the secret reference.

**Schema boundary:** `python -m zuban_ai.db_init` uses SQLAlchemy `Base.metadata.create_all()` to bootstrap missing tables in a newly provisioned empty database. It is not a migration framework and does not alter existing tables. Run it as a one-off Cloud Run Job with `deploy/gcp/init_db.sh` only after the database and `DATABASE_URL` secret version exist. Before evolving production schemas, introduce and review a migration system such as Alembic; do not use `create_all()` as a substitute for migrations.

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
- `GCP_WIF_PROVIDER` — full provider resource name
- `GCP_DEPLOYER_SERVICE_ACCOUNT`

Grant the deployer only the permissions required to push to the selected Artifact Registry repository, deploy the Cloud Run service, use the runtime service account, and consume project APIs. Evaluate `roles/artifactregistry.writer`, `roles/run.admin`, `roles/iam.serviceAccountUser`, and `roles/serviceusage.serviceUsageConsumer`; scope grants as narrowly as the platform permits. Grant the runtime identity only `roles/secretmanager.secretAccessor` on its required secrets and `roles/cloudsql.client` for Cloud SQL. See `deploy/gcp/IAM.md`.

### 4.4 Create Secret Manager resource names (no values)

```bash
export PROJECT_ID=YOUR_GCP_PROJECT_ID
./deploy/gcp/setup_secrets.sh
```

The script creates only these empty resource names: `DATABASE_URL`, `WHATSAPP_VERIFY_TOKEN`, and `WHATSAPP_APP_SECRET`. It never adds secret versions or accepts values. Add approved values separately through your organization's secure secret-entry process. For example, pass a securely provisioned file through standard input rather than placing a value in a command argument:

```bash
gcloud secrets versions add DATABASE_URL --data-file=- --project "$PROJECT_ID" < /SECURE/PATH/database_url.txt
gcloud secrets versions add WHATSAPP_VERIFY_TOKEN --data-file=- --project "$PROJECT_ID" < /SECURE/PATH/whatsapp_verify_token.txt
gcloud secrets versions add WHATSAPP_APP_SECRET --data-file=- --project "$PROJECT_ID" < /SECURE/PATH/whatsapp_app_secret.txt
```

Protect and remove those temporary files according to policy. Do not put values in GitHub variables, workflow files, shell history, `.env.example`, Docker build arguments, or logs.

The deploy scripts reference `:latest`; deployment cannot succeed until the required secret resources have approved versions. Grant the runtime identity access to each secret:

```bash
for SECRET_NAME in DATABASE_URL WHATSAPP_VERIFY_TOKEN WHATSAPP_APP_SECRET; do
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

This runs `python -m zuban_ai.db_init` as a one-off Cloud Run Job. Use only for a new empty database. It is not an upgrade/migration path.

### 4.7 Deploy a private Cloud Run service

```bash
export PROJECT_ID=YOUR_GCP_PROJECT_ID
export REGION=YOUR_GCP_REGION
export SERVICE_NAME=zuban-ai
export IMAGE_URI=YOUR_ARTIFACT_REGISTRY_IMAGE_URI
export RUNTIME_SERVICE_ACCOUNT=YOUR_RUNTIME_SERVICE_ACCOUNT_EMAIL
export CLOUD_SQL_INSTANCE=YOUR_PROJECT_ID:YOUR_REGION:YOUR_INSTANCE_NAME
./deploy/gcp/deploy.sh
```

The script binds the three Secret Manager references, attaches Cloud SQL, listens on port `8080`, and uses `--no-allow-unauthenticated`. It does not create a database, secrets, IAM identities, or a public invoker binding.

An alternative is the reviewed Knative service template in `deploy/gcp/service.yaml`. With `envsubst` installed and all placeholders exported (including `PROJECT_NUMBER`):

```bash
rendered_service_yaml="$(mktemp)"
trap 'rm -f "$rendered_service_yaml"' EXIT
envsubst < deploy/gcp/service.yaml > "$rendered_service_yaml"
gcloud run services replace "$rendered_service_yaml" \
  --project "$PROJECT_ID" --region "$REGION"
```

### 4.8 Verify the service

```bash
export BASE_URL="$(gcloud run services describe "$SERVICE_NAME" \
  --project "$PROJECT_ID" --region "$REGION" \
  --format='value(status.url)')"
./deploy/gcp/smoke_test.sh
```

For a private service, the smoke script uses `gcloud auth print-identity-token` when available. Alternatively set `CLOUD_RUN_AUTH_TOKEN` in the current shell without printing it. The script checks `/health/live` and requires `/health/ready` to report both `database: true` and `model_registry: true`. Cloud Run startup/liveness probes use `/health/live`; the smoke script performs the separate readiness assertion.

## 5. GitHub Actions OIDC deployment

`.github/workflows/deploy-gcp.yml` is manual-dispatch only and is restricted to `refs/heads/main`. It runs Ruff, pytest, and the >=80% coverage gate before building/pushing and deploying. It uses `google-github-actions/auth` with Workload Identity Federation and `id-token: write`; no service-account key or private key is stored in the workflow. Configure the repository variables listed in section 4.3 only after the GCP identities and WIF provider exist. The workflow expects the Cloud SQL instance and all three Secret Manager secret versions to be provisioned.

The regular `.github/workflows/tests.yml` runs on pushes and pull requests and enforces Ruff plus coverage >=80% independently of deployment.

## 6. Public webhook and dashboard security boundary

The deployment scripts intentionally keep Cloud Run private (`--no-allow-unauthenticated`). The existing `/dashboard`, `/api/eval/latest`, and `/api/eval/reports` routes do not implement application authentication. Meta webhook callbacks also cannot normally present a Google IAM identity token. Therefore, **do not make this entire service public as a shortcut**. Before enabling public webhook access, design and implement a safe ingress/authentication split or application-level protection for the dashboard and report APIs. This security integration is not implemented in Chunk 9.

Other known production limits remain: in-memory sessions and rate limiting are per instance; ASR/TTS providers are unavailable; the current AES-GCM helper is test-only; no centralized monitoring, load testing, autoscaling validation, or production encryption/key rotation is included.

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

## 8. Chunk 9 evidence and boundaries

- Deployment templates and scripts: **added locally**.
- Local test suite: **96 tests pass** in the Chunk 9 working environment.
- Coverage: **81.09%** with the configured 80% minimum.
- Ruff: workflow guardrail added; local verification must be recorded separately if Ruff is unavailable in the environment.
- GCP project, Artifact Registry, Cloud Run service, Secret Manager values, Cloud SQL database: **not created**.
- GitHub push, GitHub OIDC setup, image push, deployment, public traffic, and live smoke test: **not performed**.
