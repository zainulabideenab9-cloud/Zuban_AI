"""Public demo only. The production webhook app is never imported."""

import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import URL, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool
from starlette.concurrency import run_in_threadpool

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from zuban_ai.agents import run_specialist
from zuban_ai.commerce import seed_demo_data
from zuban_ai.dashboard import router as dashboard
from zuban_ai.models import Base
from zuban_ai.rate_limit import InMemoryRateLimiter
from zuban_ai.router import classify_intent
from zuban_ai.schemas import ParsedWhatsAppEvent

ROOT = Path(__file__).resolve().parent
PAGE = ROOT / "src/zuban_ai/static/demo.html"
REGISTRY = ROOT / "data/registry/models.json"
app = FastAPI(title="Zuban AI demo", openapi_url=None)
app.include_router(dashboard)

# One isolated SQLite file per Python process. Never use DATABASE_URL.
scratch = TemporaryDirectory(prefix="zuban-", dir="/tmp" if os.getenv("VERCEL") else None)
db_file = Path(scratch.name) / "demo.db"
engine = create_engine(URL.create("sqlite", database=str(db_file)), poolclass=NullPool)
Base.metadata.create_all(engine)
with Session(engine) as seed:
    seed_demo_data(seed)

clients = InMemoryRateLimiter(12)
total = InMemoryRateLimiter(120)
examples = {
    "order_status": "DEMO-ORDER-001",
    "refund": "DEMO-ORDER-001",
    "product_question": "DEMO-PROD-001",
    "chitchat": "salam",
}
simulations = {
    "return": "Return ke liye item aur wajah chahiye hoti hai. Demo mein koi request darj nahi hui.",
    "complaint": "Afsos hua ke aap ko masla hua. Demo mein koi complaint darj nahi hui.",
}


@app.get("/")
def home():
    return FileResponse(PAGE, media_type="text/html", headers={"Cache-Control": "no-store"})


@app.get("/health")
def health():
    return {"status": "ok", "service": "zuban-ai"}


@app.get("/health/live")
def live():
    return {"status": "live", "service": "zuban-ai"}


@app.get("/health/ready")
def ready():
    try:
        with Session(engine) as db:
            db_ok = db.scalar(text("SELECT 1 FROM orders WHERE order_id='DEMO-ORDER-001'")) == 1
    except SQLAlchemyError:
        db_ok = False
    checks = {"database": db_ok, "model_registry": REGISTRY.is_file()}
    ok = all(checks.values())
    return JSONResponse(
        {"status": "ready" if ok else "not_ready", "checks": checks}, status_code=200 if ok else 503
    )


class Message(BaseModel, extra="forbid"):
    message: str = Field(min_length=1, max_length=300)


def reply_for(intent):
    # These two agents commit free text in the original application.
    if intent in simulations:
        return simulations[intent]
    event = ParsedWhatsAppEvent(
        message_id="demo",
        sender_id="SYNTHETIC-SENDER-001",
        timestamp=datetime.now(UTC),
        message_type="text",
        text=examples[intent],
    )
    with Session(engine) as db:
        db.execute(text("PRAGMA query_only = ON"))
        result = run_specialist(event, intent, db)
    if result.handoff_required:
        raise HTTPException(503, "Demo lookup unavailable.")
    return result.message


@app.post("/api/demo/chat")
async def chat(request: Request):
    peer = request.client.host if request.client else "unknown"
    if os.getenv("VERCEL") == "1":
        peer = request.headers.get("x-vercel-forwarded-for", peer)
    # Bounded, process-local buckets. Never retain an address or message.
    if not clients.allow(str(hash(peer) % 1024)) or not total.allow("all"):
        raise HTTPException(429, "Try again in a minute.", headers={"Retry-After": "60"})
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise HTTPException(415, "Send application/json.")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 4096:
            raise HTTPException(413, "Body exceeds 4 KiB.")
        body.extend(chunk)
    try:
        message = Message.model_validate_json(body).message.strip()
    except ValidationError:
        raise HTTPException(422, "Send only a message of 1 to 300 characters.") from None
    if not message:
        raise HTTPException(422, "Enter a message.")
    intent = classify_intent(message)
    reply = await run_in_threadpool(reply_for, intent)
    return JSONResponse(
        {"demo": True, "intent": intent, "reply": reply}, headers={"Cache-Control": "no-store"}
    )
