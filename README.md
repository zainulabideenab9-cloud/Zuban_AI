# Zuban AI

**Roman Urdu Agentic E-Commerce Suite & Eval Engine**

Zuban AI is a Python-based project combining (1) a Roman Urdu evaluation and fine-tuning workflow with (2) an agentic e-commerce customer-support interface, initially targeting WhatsApp Business. This repository currently contains **Chunks 1–10: a runnable local backend, offline evaluation and fine-tuning foundations, hardened Meta webhooks, demo commerce workflows, a Meta Cloud API client, persistent inbound idempotency, and a reviewed Cloud Run public-webhook split**. Meta and GCP resources are not provisioned; this is not yet a live production chatbot.

## Current status (Chunks 1–10; source package only, no live Meta/GCP setup)

Implemented:
- FastAPI application with `GET /health`.
- `POST /webhook/whatsapp` parses Meta `whatsapp_business_account` envelopes, extracts typed text/audio events, safely acknowledges status-only and unsupported messages, and retains the Chunk 1 simplified payload contract.
- `GET /webhook/whatsapp` implements the Meta verification handshake using `WHATSAPP_VERIFY_TOKEN`.
- Production fail-closed HMAC-SHA256 validation of exact raw request bytes using `X-Hub-Signature-256` and `WHATSAPP_APP_SECRET`; unsigned requests are permitted only in explicitly configured local development.
- Deterministic, rule-based classification for six intents.
- Typed evaluation score structures for Correctness, Language Understanding, and Tone (each 1–5), plus an aggregate.
- A 100-query Roman Urdu benchmark v1 across six intents (`data/eval/roman_urdu_benchmark_v1.json`). It is synthetic engineering test data, explicitly **not human-curated gold data**, and requires human review.
- An offline evaluation runner with a deterministic rule adapter and deterministic fake judge; per-query intent/rubric scores include justification strings.
- JSON and CSV report exports, per-intent and aggregate metrics, and base-vs-candidate delta comparison helpers. The fake judge is a transparent heuristic, not an LLM-as-a-judge.
- A read-only local evaluation dashboard at `GET /dashboard`, with `GET /api/eval/latest` and `GET /api/eval/reports`; it reads bounded JSON report files from the repository `reports/` directory and shows an explicit empty state when none exist. The page uses inline CSS/JavaScript only and has no external CDN or chart dependency.
- A curation utility that accepts only `human_verified: true` examples, redacts phone-like digit sequences, hashes sender IDs, and writes instruction/input/output/intent/source JSONL records.
- A typed JSON model registry with synthetic demo records, a `JobConfig`, metadata-only `FakeTrainer`, and a Hugging Face trainer stub that never starts training.
- A configurable evaluation gate that approves or rejects candidate records using intent-accuracy and rubric-aggregate thresholds, plus curation/train/gate CLI commands.
- SQLAlchemy commerce models for customers, products, orders, order items, returns, refunds, and complaints; SQLite is the local default and `DATABASE_URL` can point to PostgreSQL.
- Typed commerce service results and deterministic specialist workflows for all six intents, with safe Roman Urdu fallback and human-handoff flag.
- Text webhook events pass through intent router → specialist workflow → structured response. Sender identifiers are hashed before persistence; no phone number is stored in plaintext by the new services.
- ASR/TTS provider protocols and deterministic offline fake/unavailable adapters; no real speech provider, media retrieval, or accuracy claim.
- Audio events call the ASR interface; unavailable, failed, empty, or low-confidence transcription returns a Roman Urdu type-or-retry message without inventing a transcript and without automatic human handoff.
- WhatsApp text, interactive quick-reply, audio, and `hello_world` template payload builders; async Meta Graph API client with bounded retry/backoff and sanitized errors. Audio payloads are created only when a TTS adapter returns a media ID.
- A session-store protocol and thread-safe in-memory TTL implementation. Sessions contain only a hashed sender identifier, last intent, last user-provided order reference, turn count, and timestamps; Redis is a future adapter.
- Incoming Meta text/audio events connect to outbound reply delivery when the access token and Phone Number ID are configured. Persistent inbound idempotency stores the Meta message ID and sender hash, not the raw sender or message text. Text responses for commerce intents include the Track Order, Return Item, and Talk to Human quick-reply buttons.
- Unit tests, GitHub Actions Ruff/coverage guardrails, and hardened local/Cloud Run Docker scaffolding.
- Chunk 9/10 deployment package: private main Cloud Run service plus a separate webhook-only app/template and guarded public deployment script; Secret Manager references include the Meta access token.

Not completed yet: Meta app/WABA/phone-number setup, production credentials, public HTTPS callback, live Meta verification or message delivery, real ASR/TTS providers or audio media retrieval, Redis production session storage, LLM calls, LangGraph orchestration, production PostgreSQL/Redis operations, production-grade PII encryption, human review of the synthetic benchmark, calibrated live LLM-as-a-judge, real LoRA/QLoRA training, GPU runs, production registry operations, GCP provisioning/deployment/autoscaling, and production observability. Chunk 10 supplies the code and a reviewed two-service deployment design only.

## Architecture (target direction)

```text
WhatsApp / Web UI
       |
       v
FastAPI webhook/API  ----> validation and request handling
       |
       v
Router (six intents) ----> specialist workflows (local deterministic functions)
       |                         |
       |                         v
       |                 Local SQLAlchemy demo commerce data layer
       |
       +----> Eval engine (seed + rubric scaffold)
                    |
                    v
             Local JSON/CSV reports
                    |
                    v
             Read-only local dashboard
```

The initial router is deliberately deterministic so its behavior can be tested without network access, credentials, or model dependencies. The longer-term PRD architecture names LangGraph/LangChain, Pydantic, PostgreSQL, Redis, model providers/local models, ASR/TTS services, Docker, and GCP services; these are not all dependencies or running services in this chunk.

## Requirements and implementation plan

See [`docs/implementation-plan.md`](docs/implementation-plan.md) for the phased roadmap and an explicit mapping of FR-01–FR-11 and NFR-01–NFR-12 to chunks and current status. For the exact Meta account, token, webhook, and live-test checklist, see [`docs/whatsapp-live-setup.md`](docs/whatsapp-live-setup.md).

## Local setup

Requirements: Python 3.11 or newer.

```bash
# From the repository root
python -m venv .venv

# macOS/Linux
source .venv/bin/activate

# Windows PowerShell
.venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
cp .env.example .env   # Windows PowerShell: Copy-Item .env.example .env
python -m zuban_ai.db_init  # create missing local tables, including inbound deduplication
python -m pytest -q
python -m ruff check .
python -m pytest --cov=zuban_ai --cov-report=term-missing

# Generate a local deterministic evaluation report (creates reports/ if needed)
python -m zuban_ai.eval.runner --dataset data/eval/roman_urdu_benchmark_v1.json --adapter rule --out reports/eval_report.json

# Start the local API and dashboard (private main application)
uvicorn zuban_ai.main:app --reload

# Optional: start only the webhook routes on a separate local port
uvicorn zuban_ai.webhook_app:app --reload --port 8001
```

The API is then available at `http://127.0.0.1:8000`; open the dashboard at `http://127.0.0.1:8000/dashboard`. Interactive API documentation is at `/docs`. The evaluation command is optional: without a JSON report in `reports/`, the dashboard and APIs show an honest no-report state. The `.env` file is optional for the offline scaffold. `DATABASE_URL` defaults to local SQLite (`sqlite:///./zuban_ai.db`); `CONVERSATION_SESSION_TTL_SECONDS` defaults to 1800. Run `python -m zuban_ai.db_init` to create the new inbound-idempotency table before Meta-envelope webhook tests. In local development, unsigned requests are allowed only when `WHATSAPP_ALLOW_UNSIGNED_WEBHOOKS=true`; production always requires `WHATSAPP_APP_SECRET` and a valid signature. Do not expose the main dashboard app publicly.

### Local endpoints

- `GET /health` — compatibility health response.
- `GET /health/live` — process liveness.
- `GET /health/ready` — checks a SQL `SELECT 1` session and configured local model-registry file; no third-party network calls.
- `GET /webhook/whatsapp` — verifies Meta's `subscribe` handshake only when `WHATSAPP_VERIFY_TOKEN` is configured.
- `POST /webhook/whatsapp` — validates raw-body HMAC in production, parses Meta webhook envelopes, suppresses duplicate inbound message IDs using the database, runs local specialist workflows, and sends text/interactive/audio replies through the Graph API client when credentials are configured. The simplified Chunk 1 payload remains supported for local compatibility. The default ASR/TTS adapters remain unavailable.
- `GET /dashboard` — serves the self-contained local evaluation dashboard. Keep the main app private when deploying to Cloud Run.
- `GET /api/eval/latest` — returns the newest valid report summary, or `status: no_report`; malformed/unreadable latest reports return a controlled 422 response.
- `GET /api/eval/reports` — lists report summaries newest-first and marks invalid files without returning their contents. Both APIs read only direct regular `.json` files in the repository `reports/` directory, impose a 5 MiB per-file limit, and omit per-example query/response text.

Example local webhook body:

```json
{
  "object": "whatsapp_webhook",
  "messages": [
    {
      "id": "local-message-id",
      "from": "sample-sender",
      "timestamp": "2026-01-01T12:00:00Z",
      "type": "text",
      "text": {"body": "Mera order kahan hai?"}
    }
  ]
}
```

Use synthetic values only in local tests. This simplified shape remains supported for backward compatibility. Meta envelope fixtures are under `tests/fixtures/`.

## Docker

```bash
docker compose up --build
```

The container listens on port `8080` (Compose maps it to host port `8000`). Initialize the local SQLite schema with `docker compose exec backend python -m zuban_ai.db_init` before commerce webhook use. Stop it with `Ctrl+C`; use `docker compose down` to remove the container. The local Compose database is not durable unless you configure a volume.

## Tests

```bash
python -m pytest -q
python -m ruff check .
python -m pytest --cov=zuban_ai --cov-report=term-missing
```

Optional development checks:

```bash
python -m compileall -q src tests
python -m pip check
```

## Repository layout

```text
.
├── .github/workflows/tests.yml
├── .github/workflows/deploy-gcp.yml
├── deploy/gcp/
│   ├── service.yaml
│   ├── build_push.sh
│   ├── setup_secrets.sh
│   ├── init_db.sh
│   ├── deploy.sh
│   └── smoke_test.sh
├── data/eval/roman_urdu_eval_seed.json
├── docs/implementation-plan.md
├── src/zuban_ai/
│   ├── config.py
│   ├── dashboard.py
│   ├── static/dashboard.html
│   ├── main.py
│   ├── router.py
│   ├── schemas.py
│   ├── models.py
│   ├── database.py
│   ├── commerce.py
│   ├── agents.py
│   └── eval/
│       ├── rubric.py
│       └── runner.py
└── tests/
    ├── existing tests...
    └── test_dashboard.py
```

## Development principles

- Keep secrets out of source control; use environment variables locally and a managed secret store in deployment.
- Keep routing and evaluation logic deterministic and independently testable where possible.
- Treat seed examples as development fixtures, not benchmark evidence.
- Do not describe planned integrations as implemented until they are connected, tested, and documented.

### Chunk 6 — Fine-tuning workflow foundation

Chunk 6 provides offline workflow plumbing only. Curate JSON examples with `human_verified: true` into JSONL; phone-like sequences are redacted and sender IDs are represented by SHA-256 hashes. The local JSON registry contains demo-only synthetic records. `FakeTrainer` writes a manifest explicitly stating that no training or weights creation occurred. `HuggingFaceTrainer` is a guarded placeholder and always reports that real training is not implemented. The evaluation gate applies configurable thresholds to an existing evaluation report. No GPU is used, no model is downloaded, and no real training is performed. Human data governance, real LoRA/QLoRA training, GPU execution, production registry storage, and deployment remain planned.

Example commands (run from the repository root):

```bash
python -m zuban_ai.finetuning.cli curate --input tests/fixtures/finetuning_examples.json --out data/curated/demo_train.jsonl
python -m zuban_ai.finetuning.cli train --config tests/fixtures/fake_job_config.json --trainer fake
python -m zuban_ai.finetuning.cli gate --registry data/registry/models.json --report reports/eval_report.json --min-intent-accuracy 0.80 --min-aggregate-score 4.0
```


### Chunk 8 — Local evaluation dashboard

Chunk 8 adds a read-only FastAPI dashboard at `/dashboard` and JSON endpoints at `/api/eval/latest` and `/api/eval/reports`. The endpoints read only regular `.json` files directly inside the repository-root `reports/` directory. Files are size-limited, final-component symlinks are rejected, report metrics and flags are validated, and API responses do not include per-example query or response text. Missing `reports/` or an empty directory returns an explicit `no_report` state rather than sample metrics.

The dashboard visualizes the report's overall intent accuracy, per-intent accuracy, Correctness/Language Understanding/Tone averages, benchmark size and intent coverage, human-review metadata, and optional `comparison` deltas. Optional comparison metadata follows the shape returned by `zuban_ai.eval.runner.compare_reports()` and is stored under the report's top-level `comparison` key. No comparison is inferred when it is absent. The page uses embedded CSS and vanilla JavaScript; it loads no external scripts, CDN assets, or chart libraries.

The supplied benchmark remains **Synthetic v1** and not human-reviewed. The default `fake-deterministic` judge is a heuristic; this dashboard does not add a live LLM judge, human validation, a real-world accuracy claim, authentication, or production hosting. Generate a report and start the app from the repository root:

```bash
python -m zuban_ai.eval.runner --dataset data/eval/roman_urdu_benchmark_v1.json --adapter rule --out reports/eval_report.json
uvicorn zuban_ai.main:app --reload
```

Open `http://127.0.0.1:8000/dashboard`. The API returns report summaries only; the dashboard does not expose individual benchmark queries or generated responses.


### Chunk 9 — GCP Cloud Run deployment package

Chunk 9 adds a Cloud Run deployment package without provisioning or deploying cloud infrastructure. The Dockerfile runs as a non-root UID, listens on Cloud Run's `PORT` (default `8080`), and includes `data/registry/models.json` for `/health/ready`. `.dockerignore` excludes local databases, environment files, test artifacts, reports, caches, and key files.

Database schema creation is now explicit: `get_db_session()` no longer creates tables during normal requests. Run `python -m zuban_ai.db_init` once for a new local database. The same command is available as a one-off Cloud Run Job bootstrap for a newly provisioned empty Cloud SQL PostgreSQL database; it uses SQLAlchemy `create_all()` and is **not** a schema migration system. SQLite remains the local default. The container installs the optional `postgres` extra for the Cloud SQL `postgresql+psycopg` URL.

`deploy/gcp/` contains a private-by-default Cloud Run service template, Artifact Registry build/push script, Secret Manager resource-name setup (no values), IAM notes, deployment checklist, DB bootstrap job, and `/health/live` plus `/health/ready` smoke test. `.github/workflows/deploy-gcp.yml` is manual-dispatch only, restricted to `main`, and authenticates with GitHub OIDC / Workload Identity Federation; no service-account key is embedded. The regular CI workflow enforces Ruff and coverage >=80%.

**Security boundary:** the deploy scripts keep Cloud Run authenticated. The existing dashboard/report APIs have no application authentication, while Meta webhook callbacks cannot normally present a Google IAM token. A reviewed public-webhook ingress/authentication design is required before exposing the service. In-memory sessions and rate limiting remain per-instance.

**Chunk 9 acceptance boundary:** no live GCP project, Artifact Registry repository, Cloud Run service, secret version/value, Cloud SQL instance/database, GitHub push, or deployment was created/performed. All cloud identifiers in the package are placeholders.
