
# Project Title: Zuban AI — Roman Urdu Agentic E-Commerce Suite & Eval Engine

## 1. Project Definition

**Zuban AI** is a dual-purpose, full-stack AI platform designed to solve the critical gap in Roman Urdu Natural Language Processing for Pakistani e-commerce. It consists of two integrated modules: 

1.  **The Roman Urdu LLM Eval Suite (The Academic Core):** A proprietary benchmarking and fine-tuning engine. It evaluates how well LLMs understand Roman Urdu (e.g., *"mera order kab ayega bhai?"*), scores them on a custom rubric, and fine-tunes open-source models to achieve state-of-the-art performance.
2.  **The Agentic WhatsApp Support Bot (The Production App):** A live, multi-agent WhatsApp chatbot deployed on Google Cloud. It acts as the practical application of the fine-tuned models, handling real customer queries via text and voice, and serving as a continuous data-gathering engine to improve the Eval Suite.

**Why this project?** 
Academically, it fulfills the DataCrumbs LLM Prompt Engineering & Fine-Tuning Evaluation criteria (400 points) by offering a genuinely unique portfolio piece: *"The first Roman Urdu LLM eval suite and agentic deployment."* Commercially, it creates a direct path to monetization, allowing local brands to use the platform to audit and deploy their own culturally aware WhatsApp bots.

---

## 2. Features

**Core Evaluation & Fine-Tuning Engine (Admin/Backend)**
*   **Roman Urdu Benchmark Dataset:** A curated set of 100+ test queries across 6 intents (order status, return, refund, complaint, product question, chitchat).
*   **Multi-Dimensional Scoring Rubric:** Automated grading of LLM outputs based on Correctness, Language Understanding (Roman Urdu syntax/slang), and Tone (empathy/politeness).
*   **Base vs. Fine-Tuned Comparison Dashboard:** Visual analytics showing performance deltas between base open-source models (e.g., Llama-3, Qwen) and the fine-tuned Roman Urdu variants.
*   **Automated Fine-Tuning Pipeline:** LoRA/QLoRA integration to continuously fine-tune models using real-world WhatsApp conversation logs.

**Agentic WhatsApp Interface (User-Facing)**
*   **Multimodal Input/Output:** Accepts both text and voice notes from WhatsApp users. Outputs text responses with an optional "Play Audio" (Text-to-Speech) checklist button.
*   **Multi-Agent Hybrid Architecture:** A central "Router Agent" that analyzes intent and delegates tasks to specialized sub-agents (e.g., *Order Tracking Agent*, *Refund Processing Agent*, *Empathy/Chitchat Agent*).
*   **Context-Aware Memory:** Maintains conversation history so users can say *"woh wala refund"* (that same refund) and the bot understands the context.

**Full-Stack & Data Infrastructure**
*   **Python-Centric Tech Stack:** Built using FastAPI for the backend, LangGraph/LangChain for agent orchestration, and SQLAlchemy for database management.
*   **Unified E-Commerce Data Layer:** Merges sample e-commerce mock data (orders, products, users) with the WhatsApp platform state, allowing agents to fetch real-time (mock) order statuses.
*   **Interactive Admin Web App:** A React/Streamlit frontend for developers to monitor agent logs, view eval scores, and manage WhatsApp webhook configurations.

**Cloud, Security & Deployment**
*   **Containerized GCP Deployment:** Fully dockerized application deployed on Google Cloud Run / Google Kubernetes Engine (GKE) for auto-scaling.
*   **Enterprise-Grade WhatsApp Security:** Implementation of WhatsApp Business API with strict webhook signature verification, end-to-end encryption handling, and secure PII (Personally Identifiable Information) masking in the database.

---

## 3. Requirements

### Functional Requirements (What the system must do)

**User & WhatsApp Interaction:**
*   The system shall receive text and audio messages via the WhatsApp Business API webhook.
*   The system shall transcribe WhatsApp voice notes into Roman Urdu text using an ASR (Automatic Speech Recognition) model.
*   The system shall generate a Text-to-Speech (TTS) audio file for the bot's response and send it back to the user as a voice note or interactive audio button.
*   The system shall display interactive checklist buttons (Quick Replies) in WhatsApp for users to select predefined options (e.g., "Track Order", "Return Item").

**Agentic AI Processing:**
*   The system shall utilize a Router Agent to classify the user's Roman Urdu input into one of the 6 defined intents.
*   The system shall route the query to the appropriate specialized sub-agent (e.g., routing *"mera parcel kahan hai"* to the Order Status Agent).
*   The specialized agents shall query the internal e-commerce database to fetch real-time order, refund, or product data.

**Evaluation & Fine-Tuning:**
*   The system shall execute the 100-query Roman Urdu eval suite against a selected LLM.
*   The system shall automatically score the LLM's responses using the predefined Correctness, Language, and Tone rubric (utilizing an LLM-as-a-judge approach).
*   The system shall generate a comparative report showing Base Model vs. Fine-Tuned Model performance.
*   The system shall allow admins to trigger a fine-tuning job using newly collected, human-verified WhatsApp conversation data.

### Non-Functional Requirements (How the system performs)

**Security & Privacy:**
*   **Webhook Security:** The system must verify all incoming WhatsApp webhook payloads using Meta's app secret signature to prevent spoofing.
*   **Data Encryption:** All PII (phone numbers, names) must be encrypted at rest in the database (AES-256) and in transit (TLS 1.3).
*   **Secret Management:** API keys (WhatsApp, GCP, LLM providers) must be stored securely in a secrets manager (e.g., GCP Secret Manager), not in the codebase.

**Performance & Latency:**
*   **Response Time:** Text responses must be generated and sent back to WhatsApp within 5 seconds. (Implement streaming or async processing for complex multi-agent tasks).
*   **Audio Processing:** Voice note transcription and TTS generation must not add more than 3 seconds of latency to the overall response time.
*   **Concurrency:** The FastAPI backend must handle concurrent WhatsApp webhook requests asynchronously without blocking.

**Scalability & Deployment:**
*   **Containerization:** The entire application (Backend, Agents, Database, Webhooks) must be packaged in Docker containers.
*   **Cloud Auto-scaling:** The GCP deployment must automatically scale up containers during high WhatsApp traffic (e.g., Eid sales) and scale down to zero during idle hours to save costs.
*   **Statelessness:** The application servers must be stateless, relying on the database and Redis (for agent memory/session state) to ensure seamless scaling.

**Reliability & Maintainability:**
*   **Fallback Mechanisms:** If a specialized agent fails or hallucinates, the Router Agent must fallback to a safe, pre-defined Roman Urdu apology message and escalate to a human.
*   **Logging & Monitoring:** The system must implement centralized logging (e.g., GCP Cloud Logging) to track agent decision trees, eval scores, and API errors for debugging.
*   **Code Quality:** The Python codebase must follow PEP 8 standards, utilize type hinting, and include unit tests for the evaluation rubric and agent routing logic.