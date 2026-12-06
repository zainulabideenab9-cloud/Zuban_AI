# Changelog

All notable changes to Zuban AI are documented here.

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
