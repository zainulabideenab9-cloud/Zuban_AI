<div align="center">

# Zuban AI

### Roman Urdu customer support that understands how Pakistan actually types.

An agentic e-commerce support suite with a built-in evaluation engine,
built for WhatsApp-first businesses.

[![Live Demo](https://img.shields.io/badge/▶_Live_Demo-zuban--ai--demo.vercel.app-0f766e?style=for-the-badge)](https://zuban-ai-demo.vercel.app/)
[![Health](https://img.shields.io/badge/API_Health-check-2563eb?style=for-the-badge)](https://zuban-ai-demo.vercel.app/health)
[![Dashboard](https://img.shields.io/badge/Eval_Dashboard-open-7c3aed?style=for-the-badge)](https://zuban-ai-demo.vercel.app/dashboard)

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688?logo=fastapi&logoColor=white)
![Tests](https://img.shields.io/badge/tests-123_passing-brightgreen)
![Coverage](https://img.shields.io/badge/coverage-81%25-green)
![Status](https://img.shields.io/badge/status-public_demo-orange)

[Try it](#-try-it-in-10-seconds) ·
[How it works](#-how-it-works) ·
[Eval engine](#-the-evaluation-engine) ·
[Run locally](#-run-it-locally) ·
[Roadmap](#-roadmap)

</div>

---

## ▶ Try it in 10 seconds

Open the **[live demo](https://zuban-ai-demo.vercel.app/)** and type the way a
real customer would. No sign-up, nothing stored.

| Type this | Zuban AI understands | You get back |
|---|---|---|
| `mera order kahan hai` | `order_status` | Order status, courier, tracking, ETA |
| `paisy wapis chahiye` | `refund` | Refund flow, asks for order number and reason |
| `is product ki qeemat kya hai` | `product_question` | Price and stock from the catalog |
| `cheez kharab nikli hai` | `complaint` | Complaint intake with human-handoff flag |
| `ye wapis karna hai` | `return` | Return instructions |
| `assalam o alaikum` | `chitchat` | A polite Roman Urdu greeting |

> The demo runs on seeded sample data with a deterministic intent router.
> It is honest about that on the page itself: no live LLM yet, and the
> WhatsApp production channel is still being set up.

---

## 💡 Why this exists

Most Pakistani online shoppers do not write formal English to a seller.
They write Roman Urdu on WhatsApp: *"bhai parcel kab aye ga"*, *"paisy wapis
kr do"*. Support tools built for English break on that. Zuban AI is built
for that language first, with evaluation treated as a core feature instead
of an afterthought, so every improvement can be measured before it ships.

## 🧭 How it works

```mermaid
flowchart LR
    A["Customer<br/>WhatsApp / Web demo"] --> B["FastAPI<br/>webhook + API"]
    B --> C{"Intent router<br/>6 intents"}
    C --> D["Specialist workflows<br/>order · refund · return<br/>complaint · product · chitchat"]
    D --> E[("Commerce data<br/>SQLAlchemy")]
    D --> F["Roman Urdu reply<br/>+ quick-reply buttons"]
    B --> G["Eval engine<br/>100-query benchmark"]
    G --> H["Reports + dashboard<br/>intent accuracy · rubric scores"]
```

**Design choice worth noting:** the router is deliberately deterministic
today. That makes behaviour testable without network access, credentials,
or model cost, and it gives the eval engine a stable baseline to beat when
an LLM is plugged in behind the same interface.

## 🧩 What is inside

| Piece | What it does |
|---|---|
| **Intent router** | Classifies Roman Urdu into 6 intents with confidence scores |
| **Specialist workflows** | Typed handlers for orders, refunds, returns, complaints, product questions |
| **Commerce layer** | SQLAlchemy models for customers, products, orders, returns, refunds, complaints |
| **WhatsApp channel** | Meta webhook parsing, HMAC signature validation, verification handshake, quick-reply and template payload builders, async Graph API client with retry/backoff |
| **Idempotency** | Duplicate Meta deliveries are deduplicated; sender IDs are hashed, never stored in plaintext |
| **Sessions** | TTL session store keeping only hashed ID, last intent, order reference, turn count |
| **Speech interfaces** | ASR/TTS provider protocols with offline fakes; low-confidence audio asks the user to type instead of inventing a transcript |
| **Eval engine** | Benchmark runner, rubric scoring, JSON/CSV reports, candidate gate |
| **Dashboard** | Read-only evaluation dashboard with an honest empty state when no report exists |

## 📊 The evaluation engine

This is the part most chatbots skip. Zuban AI ships with:

- A **100-query Roman Urdu benchmark** across all six intents
  ([`data/eval/roman_urdu_benchmark_v1.json`](data/eval/roman_urdu_benchmark_v1.json)).
  It is synthetic engineering test data, clearly labelled as not yet
  human-curated gold data.
- **Rubric scoring** for Correctness, Language Understanding, and Tone (1–5),
  with a justification string per query.
- **Base-vs-candidate comparison** and an **evaluation gate** that approves
  or rejects a candidate model using intent-accuracy and rubric thresholds.
- A **curation pipeline** that only accepts human-verified examples, redacts
  phone-like sequences, and hashes sender IDs before writing training JSONL.
- A **model registry** with typed records and a trainer interface, ready for
  LoRA/QLoRA runs when GPU time is available.

<details>
<summary><b>Generate an evaluation report locally</b></summary>

```bash
python -m zuban_ai.eval.runner \
  --dataset data/eval/roman_urdu_benchmark_v1.json \
  --adapter rule \
  --out reports/eval_report.json
```

Then open `http://127.0.0.1:8000/dashboard` to see per-intent and aggregate
metrics. The current judge is a transparent heuristic, not an LLM-as-judge,
and the reports say so.

</details>

## 🟢 Status, honestly

| Area | State |
|---|---|
| Public demo backend | ✅ Live at [zuban-ai-demo.vercel.app](https://zuban-ai-demo.vercel.app/) |
| Intent router + workflows | ✅ Working, 123 tests passing |
| Eval engine + dashboard | ✅ Working offline |
| WhatsApp production | ⏳ Code ready; Meta app, phone number, and webhook verification pending |
| Live LLM replies | ⏳ Planned behind the existing router interface |
| Real ASR/TTS | ⏳ Interfaces ready; provider not connected |
| Fine-tuning | ⏳ Pipeline ready; no GPU training run yet |
| Production database/Redis | ⏳ SQLite locally; PostgreSQL via `DATABASE_URL` |

## 🚀 Run it locally

Requirements: Python 3.11 or newer.

```bash
git clone https://github.com/zainulabideenab9-cloud/Zuban_AI.git
cd Zuban_AI

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\Activate.ps1

python -m pip install -e ".[dev]"
python -m zuban_ai.db_init
python -m pytest -q              # 123 tests
uvicorn zuban_ai.main:app --reload
```

Then open:

- Demo and API: `http://127.0.0.1:8000`
- Eval dashboard: `http://127.0.0.1:8000/dashboard`
- API docs: `http://127.0.0.1:8000/docs`

<details>
<summary><b>Endpoints</b></summary>

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Service health |
| `GET` | `/health/live` | Liveness probe |
| `GET` | `/health/ready` | Readiness probe (database, model registry) |
| `POST` | `/api/demo/chat` | Public demo chat (demo deployment only) |
| `GET` | `/dashboard` | Evaluation dashboard |
| `GET` | `/api/eval/latest` | Latest evaluation report |
| `GET` | `/api/eval/reports` | Available evaluation reports |
| `GET` | `/webhook/whatsapp` | Meta verification handshake |
| `POST` | `/webhook/whatsapp` | Meta message webhook (HMAC-validated) |

The public demo deployment disables the webhook and API docs on purpose.
The production app keeps them behind Meta signature validation.

</details>

<details>
<summary><b>Configuration</b></summary>

Copy `.env.example` to `.env`. Everything works offline with defaults.

| Variable | Default | Notes |
|---|---|---|
| `DATABASE_URL` | local SQLite | Point to PostgreSQL in production |
| `CONVERSATION_SESSION_TTL_SECONDS` | `1800` | Session lifetime |
| `WHATSAPP_VERIFY_TOKEN` | — | Meta webhook verification |
| `WHATSAPP_APP_SECRET` | — | Required in production for HMAC validation |
| `WHATSAPP_ALLOW_UNSIGNED_WEBHOOKS` | `false` | Local development only, never in production |

Never commit real tokens. The demo deployment needs no secrets at all.

</details>

<details>
<summary><b>Project structure</b></summary>

```text
src/zuban_ai/
├── main.py            FastAPI app: health, dashboard, eval APIs
├── webhook_app.py     Webhook-only app for the public callback split
├── router.py          Deterministic Roman Urdu intent classification
├── agents.py          Specialist workflows per intent
├── commerce.py        Typed commerce services
├── models.py          SQLAlchemy models
├── webhook.py         Meta webhook parsing and signature validation
├── whatsapp_client.py Meta Graph API client and payload builders
├── whatsapp_dedup.py  Persistent inbound idempotency
├── sessions.py        TTL session store
├── providers.py       ASR/TTS provider protocols and offline fakes
├── eval/              Benchmark runner, rubric scoring, gate, reports
└── finetuning/        Curation, model registry, trainer interface
data/eval/             Roman Urdu benchmark and seed data
docs/                  PRD, implementation plan, deployment, WhatsApp setup
tests/                 123 tests
main.py                Public demo entrypoint (Vercel)
```

</details>

## 🗺 Roadmap

- [x] Deterministic Roman Urdu router and specialist workflows
- [x] Evaluation engine with benchmark, rubric, gate, and dashboard
- [x] Hardened Meta webhook with signature validation and idempotency
- [x] Public demo deployment
- [ ] WhatsApp test number live end to end
- [ ] LLM replies behind the router, measured against the benchmark
- [ ] Human-reviewed gold benchmark data
- [ ] Real ASR/TTS for voice notes
- [ ] PostgreSQL, Redis sessions, admin authentication
- [ ] LoRA/QLoRA fine-tune gated by the eval engine

## 📚 Docs

- [Product requirements](docs/PRD.md)
- [Implementation plan and requirement mapping](docs/implementation-plan.md)
- [WhatsApp live setup checklist](docs/whatsapp-live-setup.md)
- [Deployment notes](docs/deployment.md)

---

<div align="center">

Built by **[Zain Ul Abideen](https://github.com/zainulabideenab9-cloud)** ·
Data Science, UET Lahore

*Roman Urdu first. Measured before it ships.*

</div>
