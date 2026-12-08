"""Public, webhook-only FastAPI application for a separate Cloud Run service.

The dashboard and evaluation APIs are deliberately not mounted here. Deploy
this entry point separately from ``zuban_ai.main:app`` and keep the main service
private so Meta's public callback does not expose administrative routes.
"""
from fastapi import FastAPI

from zuban_ai.config import get_settings
from zuban_ai.main import (
    health_live,
    health_ready,
    request_trace_middleware,
    verify_whatsapp_webhook,
    whatsapp_webhook,
)

app = FastAPI(
    title=f"{get_settings().app_name} WhatsApp Webhook",
    version="0.5.0",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
app.middleware("http")(request_trace_middleware)
app.add_api_route("/health/live", health_live, methods=["GET"], tags=["system"])
app.add_api_route("/health/ready", health_ready, methods=["GET"], tags=["system"])
app.add_api_route("/webhook/whatsapp", verify_whatsapp_webhook, methods=["GET"], tags=["webhook"])
app.add_api_route("/webhook/whatsapp", whatsapp_webhook, methods=["POST"], tags=["webhook"])
