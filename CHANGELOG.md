# Changelog

All notable changes to Zuban AI are documented here.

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
