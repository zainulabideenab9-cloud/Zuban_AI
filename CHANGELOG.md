# Changelog

All notable changes to Zuban AI are documented here.

## [0.5.0] — 2026-12-08

### Added — Chunk 10

- Added Meta Cloud API settings for access token, Phone Number ID, WABA ID, configurable Graph API version, timeout, retries/backoff, unsigned-local-webhook policy, request-size limit, and inbound dedupe lease.
- Hardened GET verification with constant-time token comparison and bounded challenge validation; hardened POST verification with exact raw-body HMAC-SHA256, strict signature format, duplicate-header rejection, body-size limit, and production fail-closed behavior.
- Added async Meta Graph API send client with Bearer authentication, bounded timeout, retry handling for 408/429/5xx and transport errors, `Retry-After` support, and sanitized error metadata.
- Connected incoming text/audio workflows to outbound text, interactive quick-reply, or audio payload delivery when credentials are configured; local development remains offline when credentials are absent.
- Added persistent inbound message claims and deduplication using a new SQLAlchemy table; only a sender hash and Meta message ID are stored, not the raw sender or message text.
- Added safe outbound delivery logging, `hello_world` template payload support, and `scripts/test_whatsapp_live.py` with an offline `--dry-run` mode.
- Added a webhook-only FastAPI entry point and a separate, explicitly guarded public Cloud Run webhook deployment template/script; the dashboard-bearing main service remains private.
- Updated environment examples, Secret Manager references, Cloud Run settings, README, implementation plan, deployment runbook, and exact Meta setup checklist.
- Added mocked Graph API, signature-edge-case, production fail-closed, webhook-send, deduplication, and webhook-only routing tests.

### Verification

- `python -m pytest -q`: **123 tests passed, 0 failed** (96-test Chunks 1–9 baseline retained; 27 Chunk 10 tests added).
- `python -m pytest --cov=zuban_ai --cov-report=term-missing --cov-fail-under=80 -q`: **81.33% total coverage**, above the configured 80% minimum.
- Ruff: **not locally verifiable in this environment**. The Ruff executable/module was absent and package-index network access was unavailable, so `python -m ruff check .` could not run. Ruff remains declared in `.[dev]` and CI; run it in an environment with the dev dependencies installed before merge.
- All Meta API tests use `httpx.MockTransport` or patched local send functions. **No live Meta API calls, credential entry, GitHub push, or Cloud Run deployment were performed.**

### Explicit boundaries

- Meta app, WABA, test/production phone number, System User token, App Secret, Verify Token, and approved test recipient still require the operator's Meta account.
- Live inbound callbacks and outbound delivery require the public HTTPS URL from the separate webhook-only Cloud Run service. That service has not been deployed.
- The webhook performs bounded synchronous outbound sends; a durable Cloud Tasks/Pub/Sub worker is not provisioned. A network timeout can be ambiguous and may result in a duplicate outbound send on retry.
- Existing process-local sessions/rate limiting and unavailable real ASR/TTS adapters remain production limitations.

## [0.4.0] — 2026-12-07

### Added — Chunk 9

- Added a Cloud Run-hardened Dockerfile with non-root runtime, Cloud Run `PORT` support, model-registry data inclusion, and a `.dockerignore` that excludes local-only and secret-bearing files.
- Updated Docker Compose to map host port `8000` to container port `8080`.
- Added explicit database schema bootstrap via `python -m zuban_ai.db_init`; normal `get_db_session()` request handling no longer invokes `create_tables()`.
- Added an optional `postgres` dependency extra for the `psycopg` driver used by Cloud SQL PostgreSQL. SQLite remains the local default.
- Added `deploy/gcp/` Cloud Run template, Artifact Registry build/push, Secret Manager resource setup (no values), one-off DB bootstrap job, deployment and smoke-test scripts, IAM notes, and checklist.
- Added a manual GitHub Actions Cloud Run workflow using OIDC/Workload Identity Federation placeholders only; no service-account key is embedded.
- Updated CI to run Ruff and enforce pytest coverage >=80%.
- Updated deployment, implementation-plan, README, and changelog documentation with placeholder commands, rollback steps, and explicit no-live-deployment boundaries.
- Added deployment configuration and database-lifecycle regression tests.

### Verification

- `python -m pytest -q`: **96 tests passed**.
- `python -m pytest --cov=zuban_ai --cov-report=term-missing --cov-fail-under=80 -q`: **81.09% total coverage**, above the configured 80% minimum.
- Ruff is enforced by both GitHub Actions workflows. The local execution environment used for this archive did not have the Ruff module installed, so local Ruff execution remains unverified; run `python -m pip install -e ".[dev]"` followed by `python -m ruff check .`.
- Docker build, Artifact Registry push, Cloud Run deployment, live smoke test, and Cloud SQL connection were **not performed**.

### Explicit boundaries

- No GCP project/service/database or Secret Manager secret values were created. All deployment identifiers are placeholders.
- `db_init` is a one-off empty-database bootstrap using SQLAlchemy `create_all()`, not a migration framework.
- Cloud Run remains private by default. Public Meta webhook access requires a separately reviewed ingress/authentication design because the dashboard and report APIs do not currently implement application authentication.

## [0.3.0] — 2026-12-07

### Added — Chunk 8

- Added the self-contained local evaluation dashboard at `GET /dashboard` using embedded CSS and vanilla JavaScript; no external CDN, scripts, or chart libraries are loaded.
- Added `GET /api/eval/latest` and `GET /api/eval/reports` for read-only summaries of local JSON reports in the repository `reports/` directory, including an explicit no-report state.
- Added bounded report reading, regular-file and symlink checks, metric/flag validation, safe invalid-report handling, and omission of per-example query/response text from API summaries.
- Added visualizations for overall/per-intent accuracy, rubric averages, benchmark size/intent coverage, human-review metadata, and optional base-vs-candidate comparison deltas.
- Added dashboard/API tests and updated the README and implementation plan with local run steps and evaluation boundaries.

### Evaluation boundaries

- The benchmark remains **Synthetic v1** and is not human-reviewed. The default judge remains deterministic and heuristic; no live LLM judge or real-world accuracy claim is introduced.
- Comparison deltas are shown only when optional comparison metadata is already present in a report; the dashboard does not run a second evaluation or infer missing comparisons.

### Verification

- `python -m pytest -q`: **89 tests passed** (75 existing plus 14 dashboard/report tests).
- `python -m pytest --cov=zuban_ai --cov-report=term-missing -q`: **81.00% total coverage**, above the configured 80% minimum.
- `python -m compileall -q src tests`: passed.
- Ruff is declared in the development extras, but `ruff check .` could not be executed in the build environment because the Ruff executable was not installed and package-index access was unavailable. Run it after installing `.[dev]`.

## [0.2.0] — 2026-12-06

### Added

- **Roman Urdu benchmark v1:** synthetic 100-query dataset across six intents with difficulty labels and expected-behavior notes; marked as requiring human review.
- **Evaluation runner:** rule-based adapter, optional HTTP adapter stub, deterministic fake judge, Correctness/Language Understanding/Tone scoring with justifications, per-intent and aggregate metrics.
- **Reporting:** JSON/CSV eval report export and base-vs-candidate comparison deltas.

### Verification

- Local stage-test: **63 tests passed**; CLI smoke evaluated 100 queries with 72% rule-adapter intent accuracy.

## [0.1.0] — 2026-12-06

Initial foundation release covering Chunks 1–4.

### Added

- **Project scaffold (Chunk 1):** FastAPI application with health endpoint, typed webhook schemas, deterministic Roman Urdu intent router for six intents, evaluation rubric structures, 18-example Roman Urdu seed dataset, Docker/Compose setup, pytest suite, and project documentation (PRD, project definition, functional requirements, implementation plan).
- **WhatsApp webhook security (Chunk 2):** Meta webhook envelope parsing for text, audio, status, and unsupported events; GET verification handshake; HMAC-SHA256 signature validation with raw-body verification; safe acknowledgements for status-only and unsupported payloads; synthetic webhook fixtures and security tests.
- **Commerce workflows (Chunk 3):** SQLAlchemy commerce models and services for customers, products, orders, order items, returns, refunds, and complaints; specialist workflows for order status, refunds, returns, complaints, product questions, and chitchat; Roman Urdu fallback with human-handoff flag for unknown or failed cases; sender-ID hashing and phone-like text redaction in demo persistence paths.
- **Multimodal UX foundation (Chunk 4):** ASR/TTS provider interfaces with fake and unavailable adapters; audio-event routing with type-or-retry fallback; WhatsApp outbound payload builders for text, interactive buttons, and optional audio; conversation sessions with hashed sender IDs, last intent/order reference, turn count, timestamps, and configurable TTL.
- **CI:** GitHub Actions workflow running the pytest suite on push and pull requests.

### Verification

- Local stage-test at Chunk 4: **58 tests passed**.
- Live Meta WhatsApp activation, real ASR/TTS providers, production PostgreSQL/Redis, dashboard, fine-tuning, and GCP deployment remain planned and are not claimed in this release.

## Chunk 6 — Fine-tuning workflow foundation

- Added human-verification-gated conversation curation to instruction-tuning JSONL, including phone-like sequence redaction and SHA-256 sender-ID hashing.
- Added a typed, local JSON model registry with explicitly synthetic demo records.
- Added `JobConfig`, a fake trainer that writes metadata only, and a Hugging Face trainer placeholder that does not train or download weights.
- Added configurable evaluation threshold gating for candidate model approval/rejection and a `zuban_ai.finetuning.cli` command group.
- Real LoRA/QLoRA training, GPU execution, production registry operations, and model deployment remain planned.


## Chunk 7 — production-hardening foundation

### Added

- Opaque `X-Request-ID` propagation and structured JSON request logging with an allowlist of safe metadata; request content, phone numbers, signatures, tokens, and secrets are excluded.
- `/health/live` and `/health/ready`; readiness checks a database session (`SELECT 1`) and local model-registry file presence without third-party network calls.
- PII encryption Protocol and local/test AES-GCM helper that accepts only environment-provided base64 test key material.
- Configurable process-local sliding-window webhook rate limiter (`WEBHOOK_RATE_LIMIT_PER_MINUTE`); signature validation runs before rate limiting.
- Docker and GCP Cloud Run operational runbook; Ruff and pytest-cov configuration.

### Not yet implemented / verified

- Production key management, GCP Secret Manager/KMS integration, key rotation, distributed rate limiting, centralized log shipping, production monitoring, and live GCP deployment.
- The AES-GCM helper is local/test-only; it does not establish production encryption-at-rest or in-transit compliance.
- No CI workflow file is included in the Chunk 7 change archive.

### Verification

- Pending execution of the complete local test suite for this chunk.
