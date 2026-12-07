# Cloud Run deployment checklist

## Before provisioning

- [ ] Review `docs/deployment.md`, `IAM.md`, and the public-access warning.
- [ ] Select a GCP project, region, Cloud Run service name, Artifact Registry
      repository, runtime service account, and deployment service account.
- [ ] Configure GitHub OIDC/WIF with repository/ref restrictions; do not create
      service-account keys.
- [ ] Enable required APIs and create the Artifact Registry repository.
- [ ] Create the runtime identity and grant least-privilege Secret Manager and
      Cloud SQL permissions.
- [ ] Provision Cloud SQL PostgreSQL separately and decide backup, network,
      maintenance, and migration policies.
- [ ] Create Secret Manager resource names and add approved secret versions.
- [ ] Confirm `DATABASE_URL` uses the Cloud SQL Unix socket and a URL-encoded
      database password; keep SQLite for local development only.

## Build and deploy

- [ ] Run Ruff and the complete pytest suite locally; coverage must be >=80%.
- [ ] Build and push an immutable image tag to Artifact Registry.
- [ ] Run the one-off schema bootstrap only against a new, empty database.
- [ ] Deploy the private Cloud Run service using the runtime service account.
- [ ] Verify `/health/live` and `/health/ready` with an authorized identity.
- [ ] Review logs, webhook signature behavior, dashboard exposure, resource
      sizing, concurrency, scaling, timeout, and monitoring before traffic.
- [ ] Resolve public Meta webhook access without exposing the unauthenticated
      dashboard or report APIs.
- [ ] Approve traffic only after security and operational review.

## Rollback and evidence

- [ ] Record the deployed image digest and Cloud Run revision.
- [ ] Keep the previous known-good revision available.
- [ ] If needed, route 100% traffic back to the previous revision using the
      documented rollback command.
- [ ] Do not roll back or modify database schema blindly; take a backup and
      follow an approved recovery plan.
- [ ] Record that this package itself does not prove a live deployment.
