# Zuban AI deployment runbook (foundation only)

**Deployment status:** this is a documented runbook, not evidence of a deployment. No live GCP project, Artifact Registry image, Cloud Run service, managed database, secret binding, domain, or production traffic has been configured or tested.

## 1. Runtime configuration

| Variable | Required | Purpose / safe handling |
|---|---:|---|
| `ENVIRONMENT` | Yes in deployment | Set to `production`; controls environment labeling only. |
| `DATABASE_URL` | Yes | SQLAlchemy database URL. Supply through a managed secret or private runtime configuration; do not commit credentials. |
| `MODEL_REGISTRY_PATH` | Yes | Local registry JSON path checked by `/health/ready`; ensure the file is included in the image or mounted. Default: `data/registry/models.json`. |
| `WEBHOOK_RATE_LIMIT_PER_MINUTE` | No | Per-process, per-client-IP webhook limit; default `120`. Each Cloud Run instance has its own limiter. |
| `CONVERSATION_SESSION_TTL_SECONDS` | No | In-memory session TTL; default `1800`. Sessions are not shared between instances. |
| `WHATSAPP_VERIFY_TOKEN` | For Meta webhook setup | Meta GET verification token. Store in Secret Manager; never print it. |
| `WHATSAPP_APP_SECRET` | For signed webhook validation | Meta app secret used to validate raw request signatures. Store in Secret Manager; never print it. |
| `ASR_PROVIDER` / `TTS_PROVIDER` | No | Defaults are unavailable; fake providers are for tests/local development only. |
| `LOG_LEVEL` | No | Application log level; default `INFO`. |

`ZUBAN_TEST_ENCRYPTION_KEY` is for local/test AES-GCM fixtures only. **Do not configure it in production.** The current repository does not yet wire the test encryptor into persistence or implement production key retrieval.

## 2. Local Docker runbook

From the repository root:

```bash
docker compose build
docker compose up
```

Verify in another terminal:

```bash
curl -fsS http://localhost:8000/health/live
curl -fsS http://localhost:8000/health/ready
```

Readiness requires a working configured SQLAlchemy database session and the registry file. Stop with `Ctrl+C`, then:

```bash
docker compose down
```

The included compose configuration is a development scaffold. Review database persistence, non-root execution, resource limits, network policy, and secret injection before production use.

## 3. GCP Cloud Run runbook (not executed)

1. Create/select a GCP project and enable Cloud Run, Artifact Registry, and Secret Manager APIs.
2. Create a dedicated least-privilege service account for the service. Grant only the permissions required to read named secrets and connect to the selected database.
3. Create an Artifact Registry Docker repository in the target region.
4. Build and test the container locally. Confirm `/health/live` and `/health/ready` work in the container. Do not bake `.env`, credentials, or test encryption keys into the image.
5. Push the image to Artifact Registry using the documented GCP build/push process.
6. Store `DATABASE_URL`, `WHATSAPP_VERIFY_TOKEN`, and `WHATSAPP_APP_SECRET` in Secret Manager. Bind secrets to the Cloud Run revision using secret references; do not pass secret values on command lines or include them in deployment logs.
7. Configure non-secret variables such as `ENVIRONMENT=production`, `MODEL_REGISTRY_PATH`, and `WEBHOOK_RATE_LIMIT_PER_MINUTE`.
8. Configure the Cloud Run service with the selected region, minimum/maximum instances, concurrency, CPU/memory, request timeout, ingress, and service account. These values must be selected and load-tested for the actual workload; this repository does not prescribe production sizing.
9. Deploy a new revision with traffic initially limited or disabled where appropriate. Verify `/health/live`, `/health/ready`, webhook signature rejection/acceptance, application logs, and database connectivity using synthetic test events.
10. Gradually shift traffic only after security review, integration tests, monitoring, and operational approval.

### Important limitations before production

- The rate limiter is in-memory and per instance. Use a shared limiter (for example Redis or a managed equivalent) before relying on global abuse protection.
- Conversation sessions are process-local; multi-instance routing can lose conversational continuity.
- Readiness checks the database and local registry file only; it does not verify Meta, ASR/TTS, or other providers.
- JSON request logs are emitted by the app, but centralized log routing, alerting, retention, and dashboards must be configured separately.
- GCP Secret Manager/KMS key provisioning, rotation, encryption policy, and application integration are not implemented.
- This repo does not yet include database migrations or a production database provisioning recipe.

## 4. Secret handling

- Keep `.env` out of Git and use `.env.example` only for empty/non-secret setting names.
- Never commit access tokens, app secrets, webhook signatures, database passwords, phone numbers, or customer message content.
- For Cloud Run, use Secret Manager references and a dedicated service identity. Restrict secret access to the specific service account and rotate credentials according to the organization's policy.
- Do not use `ZUBAN_TEST_ENCRYPTION_KEY` as a production secret. Production GCP Secret Manager/KMS integration is future work.
- Avoid placing secret values in shell history, CI output, Docker build arguments, image layers, or logs.

## 5. Rollback

1. Identify the last known-good Cloud Run revision and image digest.
2. Stop traffic to the faulty revision by routing traffic back to the previous known-good revision.
3. Verify liveness/readiness and a synthetic signed webhook against the restored revision.
4. Review revision logs and error rates without copying sensitive headers or payloads into tickets.
5. If a secret was exposed, rotate/revoke it in Secret Manager and deploy a revision referencing the replacement.
6. Preserve the failed revision and deployment metadata for diagnosis; do not delete database data or roll back schema changes blindly.
7. Document the incident, corrective action, and the criteria for attempting a new rollout.

## 6. Deployment record

- Live GCP deployment: **not performed**
- Cloud Run service/revision: **none**
- Production secrets configured: **none**
- Production encryption/KMS: **not implemented**
- Load/latency test: **not performed**
