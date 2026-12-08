# Zuban AI — Implementation Plan

This plan translates the supplied PRD, project definition, and functional/non-functional requirements into incremental, testable chunks. Status refers to this repository after **Chunk 10 local implementation**; no Meta assets, live credentials, public callback, or cloud infrastructure have been provisioned.

## Chunk roadmap

| Chunk | Scope / deliverables | Requirement mapping | Exit evidence |
|---|---|---|---|
| **1 — Scaffold (complete)** | FastAPI app, health route, shape-validating webhook placeholder, typed text/audio schemas, deterministic six-intent router, scoring rubric structures, 18 seed examples, tests, environment-based configuration, Docker and CI scaffold. | Partial support: FR-01, FR-05, FR-08, FR-09; NFR-03, NFR-07, NFR-12. | `python -m pytest -q` passes; app starts locally; no real credentials or external calls. |
| **2 — Webhook integration and security (complete; local logic)** | Parse Meta `whatsapp_business_account` envelopes; GET verification handshake; raw-body HMAC-SHA256 validation with production fail-closed behavior; typed text/audio events; safe status/unsupported acknowledgements; synthetic fixtures and security tests. | Completes local webhook parsing/security slice of FR-01; implements webhook signature-verification logic for NFR-01; contributes to NFR-06. | Valid synthetic envelopes parse; production invalid/missing signatures are rejected; malformed JSON is rejected; tests pass. Live Meta app configuration and production activation remain planned. |
| **3 — Commerce data and specialist workflows (local demo complete)** | SQLAlchemy models for customers, products, orders, order items, returns, refunds, complaints; SQLite local DB via `DATABASE_URL`; typed service results; six deterministic specialist workflows; text webhook routing and safe handoff. | FR-06, FR-07; NFR-09, NFR-10. | Demo DB integration tests prove structured lookups, creation workflows, and safe fallback. Production DB/session infrastructure remains planned. |
| **4 — Multimodal and conversational UX (local foundations complete)** | ASR/TTS Protocols with offline fake/unavailable adapters; audio-event ASR routing with safe low-confidence fallback; pure text/interactive/audio payload builders; quick-reply labels in commerce responses; hashed-sender in-memory session store with configurable TTL and Redis-ready interface. | Partial support: FR-01, FR-02, FR-03, FR-04; NFR-05, NFR-09. | Fake-ASR success/unavailable paths, payload shape, session retention/expiry, and webhook regressions pass offline tests. No real speech provider or media retrieval; outbound text/interactive/audio delivery is added in Chunk 10; no accuracy/latency claim. |
| **5 — Benchmark and evaluation engine (local synthetic v1 complete)** | Add a synthetic 100-query benchmark across six intents; deterministic rule adapter and fake judge; per-query rubric justifications; JSON/CSV exports; per-intent/aggregate metrics; base-vs-candidate delta helper. | FR-08, FR-09, FR-10. | Offline tests verify dataset shape, scoring, comparison deltas, and report exports. Dataset still needs human review; no calibrated LLM judge or dashboard. |
| **6 — Fine-tuning workflow (foundation implemented)** | Human-verified-example curation to JSONL with phone-like redaction and sender-ID hashing; typed local JSON model registry; JobConfig; metadata-only fake trainer; Hugging Face trainer stub; configurable evaluation gate and CLI. | FR-11; supports FR-10 and NFR-02. | Offline tests verify verification filtering, PII handling, JSONL schema, fake manifest, registry round-trip, and gate decisions. No real training, GPU execution, model downloads, or production registry. |
| **7 — Production hardening foundation (local implementation)** | Request trace IDs and safe structured JSON logs; liveness/readiness checks; local/test AES-GCM interface; process-local webhook rate limit; deployment runbook; Ruff/coverage configuration. | NFR-02, NFR-03, NFR-06, NFR-07, NFR-08, NFR-11, NFR-12. | Offline tests cover trace propagation, readiness dependencies, test-key encryption, rate limiting and regressions. Production KMS, distributed limiting, centralized log shipping, load tests, live deployment and autoscaling remain planned. |
| **8 — Local evaluation dashboard (complete)** | Serve a self-contained local HTML dashboard; add latest/list JSON report APIs; safely discover, validate, and summarize local reports; show accuracy, rubric, benchmark, review, and optional comparison metrics; add API/dashboard tests and documentation. | Completes the local visualization slice of FR-10. | Dashboard and API tests pass; empty/malformed report states are explicit; no external assets, report path traversal, or per-example text exposure; coverage remains at least 80%. |
| **9 — GCP Cloud Run deployment package (local tooling complete; no deployment)** | Harden the container for Cloud Run; include the model registry; separate schema bootstrap from request sessions; add Artifact Registry, Secret Manager, Cloud Run, smoke-test and DB-bootstrap scripts; add OIDC/WIF-only manual deployment workflow; enforce Ruff and >=80% coverage; update operational docs. | NFR-03, NFR-07, NFR-08, NFR-11, NFR-12; deployment preparation supporting FR-01/FR-07. | Local tests pass; Docker/GCP templates use placeholders; no service-account key or secret value is present; no live project, service, database, or deployment is created. |
| **10 — Live WhatsApp / Meta integration (code complete; external setup pending)** | Add complete Meta Cloud API configuration, hardened fail-closed production webhook validation, async Graph API client, outbound reply flow, bounded retry/error handling, persistent inbound deduplication, safe logging, live test script, webhook-only public app entry point, guarded Cloud Run public webhook deployment template, and operator setup guide. | FR-01, FR-03, FR-04; NFR-01, NFR-03, NFR-06, NFR-09, NFR-11, NFR-12. | Mocked tests pass; duplicate Meta message IDs are suppressed; production requires signatures; main app remains private; no credentials, live Meta calls, public URL, or cloud deployment are created. |

## Requirement traceability

### Functional requirements

| ID | Requirement summary | Chunk | Current status after Chunk 10 package |
|---|---|---:|---|
| FR-01 | Receive text/audio messages via WhatsApp webhook | 1, 2, 4 | **Integration code implemented** — parses Meta envelope text/audio messages, retains Chunk 1 compatibility, deduplicates inbound message IDs, and sends replies when credentials are configured; live Meta setup/delivery still pending. |
| FR-02 | Transcribe voice notes with ASR | 4 | **Interface/fake only** — audio events call an ASR Protocol; default adapter is unavailable and tests use synthetic fake transcripts. No real ASR provider, media retrieval, or accuracy claim. |
| FR-03 | Generate/deliver TTS audio | 4 | **Payload/send foundation implemented** — optional audio payload is sent when a TTS adapter supplies a Meta media ID; real synthesis/media upload remains unavailable. |
| FR-04 | Display WhatsApp quick-reply/checklist buttons | 4 | **Payload/send foundation implemented** — interactive quick-reply messages are sent when Meta credentials are configured; live account validation remains pending. |
| FR-05 | Classify Roman Urdu into six intents | 1, 3 | **Partial** — deterministic keyword/rule router; no model and no 90% benchmark claim. |
| FR-06 | Route to specialized sub-agents | 3 | **Partial** — six deterministic specialist workflow functions are wired after the router; full LangGraph orchestration remains planned. |
| FR-07 | Query internal e-commerce database | 3 | **Local demo slice implemented** — SQLAlchemy models and services with synthetic SQLite data; production integration remains planned. |
| FR-08 | Execute 100-query Roman Urdu benchmark | 1, 5 | **Synthetic v1 implemented** — 100 queries, six intents and offline runner; human review remains required. |
| FR-09 | Score correctness, language, and tone | 1, 5 | **Deterministic rubric implemented** — Correctness, Language Understanding and Tone scores with justifications; no live LLM judge. |
| FR-10 | Visual base-vs-fine-tuned comparison report | 5, 8 | **Local visualization implemented** — dashboard shows report metrics and optional base-vs-candidate deltas when comparison metadata is present. The existing helper is not an automated model-comparison pipeline; no delta is invented when absent. |
| FR-11 | Admin-triggered LoRA/QLoRA fine-tuning | 6 | **Workflow foundation only** — verified-example curation, local model registry, fake trainer, Hugging Face stub, and evaluation gate exist. Real LoRA/QLoRA training and admin production controls remain planned. |

### Non-functional requirements

| ID | Requirement summary | Chunk | Current status after Chunk 10 package |
|---|---|---:|---|
| NFR-01 | Verify Meta webhook signatures | 2 | **Hardened locally** — constant-time GET verify-token comparison, strict raw-body HMAC-SHA256 validation, duplicate signature-header rejection, and production fail-closed behavior; live Meta callback still pending. |
| NFR-02 | Encrypt PII at rest and in transit | 7 | Planned — sender IDs are hashed and free-text phone-like digit sequences are redacted in new persistence paths; encryption at rest/in transit is not implemented. |
| NFR-03 | Secure secret management; no hardcoded keys | 1, 7, 9 | **Deployment tooling added** — Cloud Run templates reference Secret Manager names for App Secret, Verify Token, and access token; no live secret values, rotation, secret scanning, or production KMS integration exists. |
| NFR-04 | P95 text response latency below 5 seconds | 7 | Planned — no production workload or latency SLO validation. |
| NFR-05 | Audio processing adds no more than 3 seconds | 4, 7 | Planned — provider interfaces/fakes exist, but no real audio pipeline or latency measurement. |
| NFR-06 | Handle concurrent webhook requests asynchronously | 2, 7 | Partial foundation — async FastAPI endpoints; concurrency target is not load-tested or claimed. |
| NFR-07 | Containerize application stack | 1, 7, 9 | **Deployment-ready container foundation** — non-root Cloud Run Dockerfile, `PORT` support, registry file included, Docker context exclusions, and local Compose mapping; database/Redis/full stack remain separate services. |
| NFR-08 | GCP autoscaling | 7, 9 | **Deployment package only** — Cloud Run service template and OIDC deployment workflow exist; no live service, autoscaling configuration/load test, or scaling validation. |
| NFR-09 | Stateless application with DB/Redis session state | 3, 4, 7 | **Partial** — local SQLAlchemy commerce persistence and process-local in-memory TTL sessions behind a SessionStore Protocol; Redis persistence and multi-instance consistency remain planned. |
| NFR-10 | Safe fallback and human handoff | 3, 7 | **Local workflow implemented** — unknown records/errors return predefined Roman Urdu fallback with handoff flag; no live human routing. |
| NFR-11 | Centralized logging and trace IDs | 7 | **Partial** — request IDs and safe structured JSON request logs; centralized log aggregation/monitoring remains planned. |
| NFR-12 | PEP 8, type hints, unit tests, >80% coverage | 1, 7, 8, 9, 10 | **CI guardrails configured** — GitHub Actions runs Ruff and pytest-cov with an 80% failure threshold; Chunk 10 local verification: 123 tests passed and 81.33% coverage. Ruff could not be run locally because the executable was absent and package-index access was unavailable. |

## Design notes and acceptance boundaries

1. **Webhook contract:** Chunk 1's simplified Pydantic contract (`object` plus `messages`) remains accepted for compatibility. Chunk 2 adds parsing of Meta `whatsapp_business_account` envelopes, typed text/audio extraction, status-only acknowledgements, and safe acknowledgement of unsupported message types.
2. **Intent routing:** The initial rules are transparent and deterministic. They provide a baseline for tests, not a measured accuracy result. Ambiguous inputs fall back to `chitchat` in this first version.
3. **Evaluation:** The rubric validates score ranges and calculates a simple arithmetic mean. It does not infer scores, produce justifications, or establish benchmark validity.
4. **Seed data:** `data/eval/roman_urdu_eval_seed.json` contains 18 illustrative examples (three per intent). It is explicitly not the complete 100-query dataset.
5. **Secrets:** Meta credentials are environment settings only; no real credentials, phone numbers, or tokens are included. Production always fails closed if `WHATSAPP_APP_SECRET` is absent and rejects missing/invalid `X-Hub-Signature-256`. Unsigned requests are allowed only for explicitly opted-in local development. `.env` must remain untracked.
6. **No premature production claims:** Chunk 10 implements the Meta Cloud API client and outbound reply flow but does not create Meta assets, enter credentials, deploy a public URL, or prove live delivery. Real ASR/TTS, media retrieval/upload, Redis, LLM calls, fine-tuning, GCP deployment, LLM-as-judge, and production encryption remain roadmap work. The main dashboard app remains private; only the separate webhook-only app is eligible for public Cloud Run invocation.


## Chunk 3 acceptance boundary

Chunk 3 provides local SQLAlchemy models and deterministic demo workflows only. `DATABASE_URL` defaults to SQLite and supports PostgreSQL-compatible SQLAlchemy URLs, but no production PostgreSQL provisioning, migrations, Redis, or customer data integration is included. Demo records use synthetic IDs and sender hashes. Text events receive local specialist response payloads; WhatsApp delivery is not performed. Audio remains an acknowledged typed event with no ASR/TTS. LangGraph orchestration, dashboard, fine-tuning, and GCP remain planned.


## Chunk 4 acceptance boundary

Chunk 4 adds offline interfaces and local UX foundations only. `ASRProvider` and `TTSProvider` are Protocols; `FakeASR`, `FakeTTS`, and `UnavailableASR` make tests deterministic and network-free. Audio events are passed to the ASR interface; empty, unavailable, failed, or below-threshold results receive a Roman Urdu request to type/retry, with no invented transcript and no automatic handoff. A fake transcript can pass through the existing router and commerce agents. Text and interactive quick-reply payload builders are pure functions and do not send messages. The audio payload builder returns a payload only if a TTS implementation supplies a media ID.

Conversation state is held in a thread-safe in-memory implementation behind `SessionStore`. It stores only the hashed sender key, last intent, last order reference supplied in a message, turn count, and timestamps; expiry is controlled by `CONVERSATION_SESSION_TTL_SECONDS`. The Protocol is the seam for a future Redis adapter, but Redis is not included. Live Meta sending/media retrieval, real ASR/TTS adapters, ASR quality/latency benchmarks, Redis production storage, dashboard, fine-tuning, and GCP remain planned.


## Chunk 5 acceptance boundary

Chunk 5 adds `data/eval/roman_urdu_benchmark_v1.json` with exactly 100 synthetic Roman Urdu queries distributed across six intents. It is a v1 engineering dataset, not a human-curated gold benchmark; human review, label adjudication, and representativeness checks remain required. `src/zuban_ai/eval/runner.py` runs adapters through a small Protocol, with the existing local rule router as the default adapter and an optional explicitly configured HTTP adapter. Tests use only local deterministic adapters and a fake heuristic judge. Correctness, Language Understanding, and Tone scores include deterministic justifications; they must not be described as live LLM-as-a-judge or human evaluations. JSON/CSV exports, per-intent and aggregate metrics, and base-minus-candidate comparison deltas are available. No dashboard is included. Human-reviewed benchmark labels, live LLM judge calibration, dashboard visualization, and fine-tuning remain planned.


## Chunk 6 acceptance boundary

Chunk 6 adds an offline fine-tuning workflow foundation, not a training implementation. Curation rejects records unless `human_verified` is exactly `true`, redacts phone-like sequences from text fields, and stores sender IDs only as SHA-256 hashes in the source metadata. Output JSONL records contain `instruction`, `input`, `output`, `intent`, and `source`. The local JSON registry uses typed records and includes only explicitly marked synthetic demo entries. `FakeTrainer` writes a manifest with `training_performed: false` and `weights_created: false`; `HuggingFaceTrainer` is a guarded stub and never downloads a model or starts a job. The evaluation gate updates candidate status using configurable intent-accuracy and rubric-aggregate thresholds and records rejection reasons. Real LoRA/QLoRA training, GPU runs, human-reviewed data operations, production registry storage, and model deployment remain planned.


## Chunk 7 acceptance boundary

Chunk 7 provides local hardening primitives, not a production security certification. Request logging emits only method, path, status, duration, and opaque trace ID; it does not log request/response bodies, headers, phone numbers, sender IDs, tokens, or webhook signatures. `/health/ready` checks a database session with `SELECT 1` and local model-registry file presence. The webhook limiter is process-local and keyed by client IP; it is not coordinated across Cloud Run instances. The AES-GCM implementation is explicitly local/test-only and obtains base64 key material from `ZUBAN_TEST_ENCRYPTION_KEY`; production GCP Secret Manager/KMS integration, rotation, IAM, and managed encryption remain planned. Docker and Cloud Run steps are documentation only. No live GCP deployment, load test, production key setup, centralized log export, or autoscaling validation has been performed.


## Chunk 8 acceptance boundary

Chunk 8 adds `GET /dashboard`, `GET /api/eval/latest`, and `GET /api/eval/reports`. The HTML page is packaged at `src/zuban_ai/static/dashboard.html` and uses embedded CSS plus vanilla JavaScript only. It loads no external CDN, script, or chart library. Existing health, webhook, commerce, database, and in-memory session routes/workflows are not replaced.

The report APIs read only regular `.json` files directly inside the repository-root `reports/` directory. They reject a symlinked reports directory, ignore symlink/non-regular report entries, use no user-supplied file path, enforce a 5 MiB per-file limit, validate the fields used for metrics, and do not return per-example query/response text. `/api/eval/latest` returns `status: no_report` with `report: null` when no JSON report exists; an invalid or unreadable newest report returns a controlled 422. `/api/eval/reports` lists valid summaries newest-first and marks invalid files without exposing their parse errors or contents.

The dashboard visualizes only values already present in a report: overall intent accuracy, per-intent accuracy, Correctness/Language Understanding/Tone averages, benchmark size and intent coverage, dataset/review metadata, and optional base-minus-candidate deltas under a top-level `comparison` object (the shape returned by `compare_reports()`). It does not run an evaluation, infer missing deltas, expose individual benchmark rows, or manufacture data for an empty state.

The included Roman Urdu benchmark remains **Synthetic v1**, generated/assembled for engineering evaluation and not human-curated or validated gold data. The default `fake-deterministic` judge remains a deterministic heuristic, not a live LLM judge or human reviewer. Accuracy is only the deterministic local runner's measured intent-label match rate on the selected benchmark; it is not a real-world chatbot accuracy claim. Human review, label adjudication, representative data validation, a calibrated LLM judge, production dashboard authentication/hosting, and automated base/candidate evaluation orchestration remain outside Chunk 8.


## Chunk 9 acceptance boundary

Chunk 9 provides deployment packaging and operational instructions, not a cloud deployment. The Dockerfile uses a non-root runtime, honors Cloud Run's `PORT`, and copies `data/registry/models.json` so the configured registry check can succeed in the container. The `.dockerignore` excludes environment files, local databases, tests, reports, caches, and key files. Docker Compose maps host port 8000 to container port 8080.

Database schema creation is separated from request handling. `get_db_session()` opens a session without calling `create_tables()`. A one-off `python -m zuban_ai.db_init` command creates missing tables (including the Chunk 10 inbound-deduplication table) with SQLAlchemy `create_all()`; it does not alter existing tables and is not a general migration mechanism. SQLite remains the local default. The optional `postgres` dependency extra provides psycopg for the documented Cloud SQL PostgreSQL socket URL.

The GCP package includes a Cloud Run service template, Artifact Registry build/push, Secret Manager resource-name creation without values, Cloud Run deployment, one-off database bootstrap, smoke testing, IAM guidance, and rollback instructions. GitHub deployment is manual-dispatch only, limited to the main branch, and uses OIDC/Workload Identity Federation placeholders without service-account keys. CI runs Ruff and fails if pytest coverage is below 80%.

No GCP project, Artifact Registry repository, Cloud Run service, Secret Manager version/value, Cloud SQL instance/database, GitHub push, or deployment was created/performed. All project, region, service, identity, repository, and instance identifiers are placeholders. The main Cloud Run service remains private by default; Chunk 10 adds a separate webhook-only public-service design and guarded deployment script, which still requires operator review and deployment. In-memory sessions/rate limiting, production KMS, distributed limiting, production monitoring, load tests, and a general migration framework remain outside this chunk.

## Chunk 10 acceptance boundary

Chunk 10 adds configurable Meta Cloud API credentials/settings, strict GET verification, production fail-closed raw-body HMAC-SHA256 validation, a request-size limit, and duplicate-header rejection. Inbound Meta message IDs are claimed in the additive `whatsapp_inbound_messages` table; sender identifiers are stored only as hashes, and message text is not stored by the dedupe layer. The async Graph API client sends text, interactive quick replies, audio when a valid media ID exists, and the `hello_world` template used by the live test script. Transient 408/429/5xx and transport failures receive bounded retries; permanent client errors are not retried. Error logs contain status/error metadata only and never raw provider bodies or credentials.

The webhook request performs local workflow processing and a bounded synchronous outbound send; a durable Cloud Tasks/Pub/Sub worker is not included. Network timeouts can be ambiguous and a retried outbound send can theoretically duplicate a message. Process-local session/rate-limit state and unavailable production ASR/TTS remain limitations.

A separate `zuban_ai.webhook_app:app` entry point mounts only webhook and health routes. The main `zuban_ai.main:app` continues to host dashboard/evaluation routes and must remain private. A guarded public Cloud Run webhook deployment script/template is included for operator review only. No Meta app/WABA/phone number/token/App Secret/Verify Token, public URL, GCP project/service, GitHub push, or live API call was created/performed.
