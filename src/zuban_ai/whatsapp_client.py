"""Async Meta WhatsApp Cloud API client with bounded retries and safe errors."""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

from zuban_ai.config import Settings


class WhatsAppAPIError(RuntimeError):
    """Sanitized Meta API failure; never contains tokens or raw response bodies."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        error_code: int | str | None = None,
        error_subcode: int | str | None = None,
        error_type: str | None = None,
        retryable: bool = False,
        attempts: int = 1,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.error_subcode = error_subcode
        self.error_type = error_type
        self.retryable = retryable
        self.attempts = attempts


class WhatsAppCloudAPIClient:
    """Send WhatsApp messages through the versioned Meta Graph API endpoint."""

    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        if not settings.whatsapp_access_token or not settings.whatsapp_phone_number_id:
            raise ValueError("WhatsApp access token and phone number ID are required")
        self._access_token = settings.whatsapp_access_token
        self._phone_number_id = settings.whatsapp_phone_number_id
        self._version = settings.whatsapp_graph_api_version
        self._timeout = settings.whatsapp_api_timeout_seconds
        self._max_retries = settings.whatsapp_max_retries
        self._retry_base = settings.whatsapp_retry_base_seconds
        self._transport = transport
        self._sleep = sleep

    async def send_message(self, payload: dict[str, Any]) -> str | None:
        """POST one payload; retry only transient failures with bounded backoff."""
        url = (
            f"https://graph.facebook.com/{self._version}/"
            f"{self._phone_number_id}/messages"
        )
        headers = {
            "Authorization": f"Bearer {self._access_token}",
            "Content-Type": "application/json",
        }
        for attempt in range(self._max_retries + 1):
            try:
                async with httpx.AsyncClient(
                    timeout=self._timeout,
                    transport=self._transport,
                    follow_redirects=False,
                ) as client:
                    response = await client.post(url, headers=headers, json=payload)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                if attempt < self._max_retries:
                    await self._sleep(self._backoff(attempt))
                    continue
                raise WhatsAppAPIError(
                    f"Meta API transport failure ({type(exc).__name__})",
                    retryable=True,
                    attempts=attempt + 1,
                ) from None

            if 200 <= response.status_code < 300:
                try:
                    data = response.json()
                except ValueError:
                    raise WhatsAppAPIError(
                        "Meta API returned an invalid success response",
                        status_code=response.status_code,
                        attempts=attempt + 1,
                    ) from None
                messages = data.get("messages") if isinstance(data, dict) else None
                if isinstance(messages, list) and messages and isinstance(messages[0], dict):
                    message_id = messages[0].get("id")
                    return str(message_id) if message_id else None
                return None

            error = self._error_fields(response)
            retryable = response.status_code in {408, 429} or response.status_code >= 500
            if retryable and attempt < self._max_retries:
                await self._sleep(self._retry_after(response, attempt))
                continue
            raise WhatsAppAPIError(
                "Meta API rejected the message request",
                status_code=response.status_code,
                error_code=error[0],
                error_subcode=error[1],
                error_type=error[2],
                retryable=retryable,
                attempts=attempt + 1,
            )
        raise WhatsAppAPIError("Meta API retry budget exhausted", retryable=True,
                               attempts=self._max_retries + 1)

    def _backoff(self, attempt: int) -> float:
        return min(self._retry_base * (2**attempt), 30.0)

    def _retry_after(self, response: httpx.Response, attempt: int) -> float:
        value = response.headers.get("Retry-After")
        if value:
            try:
                return min(max(float(value), 0.0), 5.0)
            except ValueError:
                try:
                    retry_at = parsedate_to_datetime(value)
                    if retry_at.tzinfo is None:
                        retry_at = retry_at.replace(tzinfo=timezone.utc)
                    return min(max((retry_at - datetime.now(timezone.utc)).total_seconds(), 0.0), 5.0)
                except (TypeError, ValueError, OverflowError):
                    pass
        return self._backoff(attempt)

    @staticmethod
    def _error_fields(response: httpx.Response) -> tuple[int | str | None, int | str | None, str | None]:
        try:
            data = response.json()
        except ValueError:
            return None, None, None
        error = data.get("error") if isinstance(data, dict) else None
        if not isinstance(error, dict):
            return None, None, None
        code = error.get("code")
        subcode = error.get("error_subcode")
        error_type = error.get("type")
        return (
            code if isinstance(code, (int, str)) else None,
            subcode if isinstance(subcode, (int, str)) else None,
            error_type[:80] if isinstance(error_type, str) else None,
        )
