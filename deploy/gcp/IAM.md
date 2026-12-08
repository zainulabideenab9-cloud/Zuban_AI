# GCP IAM and service-account notes

Use separate identities for deployment and runtime.

## GitHub deployer identity

- GitHub Actions authenticates through Workload Identity Federation (OIDC).
- Do not create, download, store, or rotate a service-account JSON key for CI.
- Restrict the WIF provider condition to the exact GitHub owner/repository and
  approved deployment ref (or protected GitHub Environment).
- Grant the federated principal `roles/iam.workloadIdentityUser` on the dedicated
  deployer service account.
- The deployer service account needs only the permissions required to push to
  the selected Artifact Registry repository, deploy/update the selected Cloud
  Run service, act as the runtime service account, and use the project APIs.
  Typical roles to evaluate are `roles/artifactregistry.writer`,
  `roles/run.admin`, `roles/iam.serviceAccountUser`, and
  `roles/serviceusage.serviceUsageConsumer`. Scope grants to the repository,
  service, or service account where supported.

## Cloud Run runtime identity

Create a separate user-managed runtime service account. Grant:

- `roles/secretmanager.secretAccessor` on only the required named secrets
  (`DATABASE_URL`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_APP_SECRET`, `WHATSAPP_ACCESS_TOKEN`).
- `roles/cloudsql.client` if Cloud SQL PostgreSQL is attached.

Do not grant Owner, Editor, project-wide Secret Manager administration, or
Artifact Registry write access to the runtime identity. The Cloud Run service
agent handles image retrieval; do not use the application runtime identity as
the image publisher.

## Secret resources

`setup_secrets.sh` creates empty Secret Manager resources only. Add secret
versions separately through an approved secure process. Never put values in
GitHub variables, workflow YAML, `.env.example`, Docker build arguments, shell
history, logs, or this deployment package.

## Public access warning

The main deploy script intentionally uses `--no-allow-unauthenticated` and runs
`zuban_ai.main:app` privately. Meta callbacks cannot normally present a Google
IAM identity token. Chunk 10 adds a separate `zuban_ai.webhook_app:app` entry
point that mounts only `/webhook/whatsapp` and health routes; its dedicated
deployment script enables public invocation only after the explicit
`CONFIRM_PUBLIC_WEBHOOK_SERVICE=YES` guard. Never make the dashboard-bearing
main service public. The public webhook service still requires GET verify-token
checks, POST HMAC signature verification, bounded request size, and rate
limiting.
