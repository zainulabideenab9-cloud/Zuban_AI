from __future__ import annotations

import httpx
import pytest

from zuban_ai.config import Settings
from zuban_ai.outbound import build_template_payload
from zuban_ai.whatsapp_client import WhatsAppAPIError, WhatsAppCloudAPIClient


def settings(**overrides):
    values = {
        "whatsapp_access_token": "unit-test-access-token",
        "whatsapp_phone_number_id": "123456789012345",
        "whatsapp_graph_api_version": "v27.0",
        "whatsapp_api_timeout_seconds": 2,
        "whatsapp_max_retries": 2,
        "whatsapp_retry_base_seconds": 0.25,
    }
    values.update(overrides)
    return Settings(**values)


@pytest.mark.asyncio
async def test_graph_api_success_uses_configured_version_and_bearer_token():
    captured = {}

    def handler(request):
        captured["url"] = str(request.url)
        captured["authorization"] = request.headers["Authorization"]
        captured["payload"] = request.read()
        return httpx.Response(200, json={"messages": [{"id": "wamid.test-1"}]}, request=request)

    client = WhatsAppCloudAPIClient(settings(), transport=httpx.MockTransport(handler))
    message_id = await client.send_message({"messaging_product": "whatsapp", "type": "text"})
    assert message_id == "wamid.test-1"
    assert captured["url"] == "https://graph.facebook.com/v27.0/123456789012345/messages"
    assert captured["authorization"] == "Bearer unit-test-access-token"
    assert b'"messaging_product":"whatsapp"' in captured["payload"]


@pytest.mark.asyncio
async def test_rate_limit_respects_retry_after_and_then_succeeds():
    calls = []
    delays = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": "1.5"}, json={"error": {"code": 4}}, request=request)
        return httpx.Response(200, json={"messages": [{"id": "wamid.retry"}]}, request=request)

    async def sleep(delay):
        delays.append(delay)

    client = WhatsAppCloudAPIClient(
        settings(whatsapp_max_retries=1), transport=httpx.MockTransport(handler), sleep=sleep
    )
    assert await client.send_message({"type": "text"}) == "wamid.retry"
    assert len(calls) == 2
    assert delays == [1.5]


@pytest.mark.asyncio
async def test_server_error_uses_exponential_backoff():
    calls = []
    delays = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(503, json={"error": {"type": "ServerError"}}, request=request)
        return httpx.Response(200, json={"messages": [{"id": "wamid.ok"}]}, request=request)

    async def sleep(delay):
        delays.append(delay)

    client = WhatsAppCloudAPIClient(
        settings(whatsapp_max_retries=1, whatsapp_retry_base_seconds=0.2),
        transport=httpx.MockTransport(handler), sleep=sleep,
    )
    assert await client.send_message({"type": "text"}) == "wamid.ok"
    assert delays == [0.2]


@pytest.mark.asyncio
async def test_permanent_client_error_is_not_retried_and_error_is_sanitized():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(
            400,
            json={"error": {"message": "contains private data", "code": 100,
                            "error_subcode": 33, "type": "OAuthException"}},
            request=request,
        )

    client = WhatsAppCloudAPIClient(
        settings(whatsapp_max_retries=3), transport=httpx.MockTransport(handler)
    )
    with pytest.raises(WhatsAppAPIError) as caught:
        await client.send_message({"type": "invalid"})
    assert len(calls) == 1
    assert caught.value.status_code == 400
    assert caught.value.error_code == 100
    assert caught.value.error_subcode == 33
    assert caught.value.error_type == "OAuthException"
    assert "private data" not in str(caught.value)
    assert "unit-test-access-token" not in str(caught.value)


@pytest.mark.asyncio
async def test_transport_error_is_retried_without_leaking_exception_text():
    calls = []
    delays = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            raise httpx.ConnectError("secret-token-must-not-appear", request=request)
        return httpx.Response(200, json={"messages": [{"id": "wamid.transport"}]}, request=request)

    async def sleep(delay):
        delays.append(delay)

    client = WhatsAppCloudAPIClient(
        settings(whatsapp_max_retries=1), transport=httpx.MockTransport(handler), sleep=sleep
    )
    assert await client.send_message({"type": "text"}) == "wamid.transport"
    assert len(calls) == 2
    assert delays == [0.25]


@pytest.mark.asyncio
async def test_transport_error_exhaustion_returns_sanitized_error():
    def handler(request):
        raise httpx.ConnectError("private url and token", request=request)

    async def sleep(_delay):
        return None

    client = WhatsAppCloudAPIClient(
        settings(whatsapp_max_retries=0), transport=httpx.MockTransport(handler), sleep=sleep
    )
    with pytest.raises(WhatsAppAPIError) as caught:
        await client.send_message({"type": "text"})
    assert caught.value.retryable is True
    assert caught.value.attempts == 1
    assert "private url" not in str(caught.value)


@pytest.mark.asyncio
async def test_invalid_success_json_is_rejected():
    def handler(request):
        return httpx.Response(200, content=b"not-json", request=request)

    client = WhatsAppCloudAPIClient(
        settings(whatsapp_max_retries=0), transport=httpx.MockTransport(handler)
    )
    with pytest.raises(WhatsAppAPIError, match="invalid success response"):
        await client.send_message({"type": "text"})


def test_client_requires_token_and_phone_number_id():
    with pytest.raises(ValueError, match="required"):
        WhatsAppCloudAPIClient(Settings())


def test_hello_world_template_payload():
    payload = build_template_payload("15551234567")
    assert payload["type"] == "template"
    assert payload["template"] == {"name": "hello_world", "language": {"code": "en_US"}}
    with pytest.raises(ValueError):
        build_template_payload(" ")


def test_settings_repr_does_not_expose_meta_secrets():
    configured = settings(
        whatsapp_verify_token="private-verify-value",
        whatsapp_app_secret="private-app-secret",
        whatsapp_access_token="private-access-token",
    )
    rendered = repr(configured)
    assert "private-verify-value" not in rendered
    assert "private-app-secret" not in rendered
    assert "private-access-token" not in rendered
