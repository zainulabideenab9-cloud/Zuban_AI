"""Pydantic contracts for local and Meta WhatsApp webhook payloads."""
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class TextContent(BaseModel):
    body: str = Field(min_length=1, max_length=10_000)

class AudioContent(BaseModel):
    id: str = Field(min_length=1)
    mime_type: str | None = None

class WebhookMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1)
    sender: str = Field(alias="from", min_length=1)
    timestamp: datetime
    type: Literal["text", "audio"]
    text: TextContent | None = None
    audio: AudioContent | None = None
    def model_post_init(self, __context: object) -> None:
        if self.type == "text" and self.text is None:
            raise ValueError("text content is required for text messages")
        if self.type == "audio" and self.audio is None:
            raise ValueError("audio content is required for audio messages")

class WhatsAppWebhookPayload(BaseModel):
    """Backward-compatible simplified local contract from Chunk 1."""
    model_config = ConfigDict(extra="forbid")
    object: Literal["whatsapp_webhook"]
    messages: list[WebhookMessage] = Field(min_length=1)

class AgentResponse(BaseModel):
    intent: Literal["order_status", "return", "refund", "complaint", "product_question", "chitchat"]
    message: str = Field(min_length=1)
    confidence: float = Field(ge=0.0, le=1.0)

class MetaTextMessage(BaseModel):
    body: str = Field(min_length=1, max_length=10_000)

class MetaAudioMessage(BaseModel):
    id: str = Field(min_length=1)
    mime_type: str | None = Field(default=None, alias="mime_type")

class ParsedWhatsAppEvent(BaseModel):
    """Typed internal event; sender identifiers are held only for processing."""
    message_id: str
    sender_id: str
    timestamp: datetime
    message_type: Literal["text", "audio"]
    text: str | None = None
    audio_id: str | None = None
    audio_mime_type: str | None = None

class MetaContact(BaseModel):
    model_config = ConfigDict(extra="allow")
    wa_id: str | None = None
    profile: dict[str, Any] | None = None

class MetaMetadata(BaseModel):
    model_config = ConfigDict(extra="allow")
    display_phone_number: str | None = None
    phone_number_id: str | None = None

class MetaStatus(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str | None = None
    status: str | None = None
    timestamp: str | None = None
    recipient_id: str | None = None

class MetaWebhookValue(BaseModel):
    model_config = ConfigDict(extra="allow")
    messaging_product: str | None = None
    metadata: MetaMetadata | None = None
    contacts: list[MetaContact] = Field(default_factory=list)
    messages: list[dict[str, Any]] = Field(default_factory=list)
    statuses: list[MetaStatus] = Field(default_factory=list)

class MetaWebhookChange(BaseModel):
    model_config = ConfigDict(extra="allow")
    field: str | None = None
    value: MetaWebhookValue = Field(default_factory=MetaWebhookValue)

class MetaWebhookEntry(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str | None = None
    changes: list[MetaWebhookChange] = Field(default_factory=list)

class MetaWebhookEnvelope(BaseModel):
    """Typed Meta envelope; unknown provider fields remain safely tolerated."""
    model_config = ConfigDict(extra="allow")
    object: str
    entry: list[MetaWebhookEntry] = Field(default_factory=list)


class WorkflowAgentResponse(AgentResponse):
    handoff_required: bool = False
    reference_id: str | None = None
    quick_replies: list[str] = Field(default_factory=list)
    audio_payload: dict[str, Any] | None = None
