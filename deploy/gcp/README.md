# Zuban AI — GCP Cloud Run deployment package

This directory contains deployment templates and scripts only. They have not
been run against GCP. All project, region, service, image, identity, instance,
and secret references are placeholders until an operator provisions them.

## Files

- `service.yaml` — private-by-default main application template.
- `service-whatsapp-webhook.yaml` — separate webhook-only Cloud Run template.
- `deploy_whatsapp_webhook.sh` — guarded public deployment for the webhook-only entry point.
- `build_push.sh` — builds the Docker image and pushes it to Artifact Registry.
- `setup_secrets.sh` — creates Secret Manager resource names only; it does not
  add secret versions or values.
- `init_db.sh` — runs the explicit SQLAlchemy additive schema bootstrap as a one-off
  Cloud Run Job; it creates missing tables but does not alter existing tables.
- `deploy.sh` — deploys a private Cloud Run service and attaches Cloud SQL.
- `smoke_test.sh` — checks `/health/live` and `/health/ready`.
- `cloudrun.env.example` and `secrets.example` — placeholder names/settings.
- `IAM.md` — identity and least-privilege guidance.
- `DEPLOY_CHECKLIST.md` — operator checklist.

Read [`../../docs/deployment.md`](../../docs/deployment.md) and
[`../../docs/whatsapp-live-setup.md`](../../docs/whatsapp-live-setup.md) before using any
script. The webhook deployment script requires `CONFIRM_PUBLIC_WEBHOOK_SERVICE=YES`. Do not source the example file until all placeholders have been
reviewed and replaced. Never put secret values in it.

## Manual sequence (after infrastructure approval)

From the repository root, authenticate with an authorized gcloud identity and
set the non-secret variables in your shell:

```bash
export PROJECT_ID=YOUR_GCP_PROJECT_ID
export REGION=YOUR_GCP_REGION
export SERVICE_NAME=zuban-ai
export AR_REPOSITORY=YOUR_ARTIFACT_REGISTRY_REPOSITORY
export IMAGE_NAME=zuban-ai
export RUNTIME_SERVICE_ACCOUNT=YOUR_RUNTIME_SERVICE_ACCOUNT_EMAIL
export CLOUD_SQL_INSTANCE=YOUR_PROJECT_ID:YOUR_REGION:YOUR_INSTANCE_NAME
export WHATSAPP_PHONE_NUMBER_ID=YOUR_WHATSAPP_PHONE_NUMBER_ID
export WHATSAPP_BUSINESS_ACCOUNT_ID=YOUR_WHATSAPP_BUSINESS_ACCOUNT_ID
export PROJECT_NUMBER=YOUR_GCP_PROJECT_NUMBER
export JOB_NAME=zuban-ai-db-init
```

Then follow the runbook in `docs/deployment.md`. The scripts fail if required
placeholder values are left unchanged. No script creates a GCP project,
Cloud SQL instance, runtime identity, or production traffic automatically.
