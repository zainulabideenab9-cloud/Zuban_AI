# Product Requirements Document (PRD)
## Project: Zuban AI — Roman Urdu Agentic E-Commerce Suite & Eval Engine

| Field              | Value                                                |
|--------------------|------------------------------------------------------|
| **Project Name**   | Zuban AI                                             |
| **Version**        | 1.0.0                                                |
| **Author**         | [Your Name]                                          |
| **Date**           | November 28, 2026                                    |
| **Status**         | Draft                                                |
| **Academic Link**  | DataCrumbs — LLM Prompt Engineering & Fine-Tuning (400 pts) |
| **Target Platform**| WhatsApp Business API + Web Dashboard                |
| **Primary Lang**   | Python 3.11+                                         |
| **Cloud Provider** | Google Cloud Platform (GCP)                          |

---

## 1. Executive Summary

**Zuban AI** is a dual-purpose AI platform addressing the critical gap in Roman Urdu NLP for Pakistani e-commerce. It delivers:

1. **Roman Urdu LLM Eval Suite** — A proprietary benchmarking engine that evaluates and fine-tunes LLMs on Roman Urdu customer support queries.
2. **Agentic WhatsApp Bot** — A multi-agent, production-grade chatbot deployed on WhatsApp, serving as both a live product and a continuous data pipeline.

**Value Proposition:**
- 🎓 **Academic:** First-of-its-kind Roman Urdu eval suite — unique portfolio differentiator.
- 💼 **Commercial:** Audit-ready SaaS for local brands to evaluate and deploy culturally-aware bots.
- 🧠 **Technical:** Demonstrates full-stack AI engineering — agents, evals, fine-tuning, cloud deployment.

---

## 2. Problem Statement

Pakistani e-commerce brands deploy WhatsApp support bots at scale, but:
- LLMs score **90%+ on English benchmarks** yet **collapse on Roman Urdu** inputs like *"mera order kab ayega bhai?"*
- No standardized evaluation framework exists for Roman Urdu support quality.
- Brands cannot measure whether their bot actually understands local language, slang, or tone.

**Zuban AI closes this gap** with measurable evals + a production agent that proves the eval works.

---

## 3. Target Users

| Persona              | Need                                                       |
|----------------------|------------------------------------------------------------|
| **E-commerce Brand** | Audit + deploy a Roman Urdu WhatsApp bot for their store.  |
| **AI Researcher**    | Benchmark LLMs on low-resource code-switched languages.    |
| **End Customer**     | Get fast, accurate, culturally-aware support on WhatsApp.  |
| **Developer (You)**  | Ship a 400-point portfolio project with real client path.  |

---

## 4. Tech Stack

| Layer              | Technology                                             |
|--------------------|--------------------------------------------------------|
| **Backend**        | Python 3.11, FastAPI, Uvicorn, SQLAlchemy              |
| **Agent Framework**| LangGraph, LangChain, Pydantic                         |
| **LLM**            | OpenAI API / Local Llama-3 / Qwen (via Ollama)         |
| **Fine-Tuning**    | Hugging Face Transformers, PEFT (LoRA/QLoRA), bitsandbytes |
| **Database**       | PostgreSQL (primary), Redis (agent memory/sessions)    |
| **ASR / TTS**      | OpenAI Whisper, ElevenLabs / OpenAI TTS                |
| **Frontend**       | Streamlit (admin dashboard) or React + Vite            |
| **WhatsApp**       | Meta WhatsApp Cloud API (official)                     |
| **Containerization**| Docker, Docker Compose                                |
| **Cloud**          | GCP Cloud Run, GCP Secret Manager, Cloud SQL, Cloud Logging |
| **CI/CD**          | GitHub Actions                                         |
| **Testing**        | Pytest, pytest-asyncio, Locust (load testing)          |

