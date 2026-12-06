"""PII encryption interface and explicitly local/test AES-GCM implementation."""
from __future__ import annotations

import base64
import os
from dataclasses import dataclass
from typing import Protocol


class EncryptionNotConfigured(RuntimeError):
    """Raised when encryption key material is not configured."""


class PIIEncryptor(Protocol):
    def encrypt(self, plaintext: bytes) -> str: ...
    def decrypt(self, token: str) -> bytes: ...


@dataclass
class LocalTestAesGcm:
    """Local/test-only AES-GCM helper; key is read from an environment variable.

    Production key provisioning is intentionally not implemented. Use a managed
    secret/KMS integration before deploying encryption-dependent workflows.
    """
    key_env: str = "ZUBAN_TEST_ENCRYPTION_KEY"

    def __post_init__(self) -> None:
        if os.getenv("ENVIRONMENT", "development").lower() != "test":
            raise EncryptionNotConfigured(
                "LocalTestAesGcm is restricted to ENVIRONMENT=test; production key management is not implemented"
            )
        raw = os.getenv(self.key_env)
        if not raw:
            raise EncryptionNotConfigured(
                f"{self.key_env} must contain base64-encoded 16, 24, or 32-byte test key material"
            )
        try:
            self._key = base64.b64decode(raw, validate=True)
        except Exception as exc:
            raise EncryptionNotConfigured(f"{self.key_env} must be valid base64") from exc
        if len(self._key) not in (16, 24, 32):
            raise EncryptionNotConfigured("AES-GCM key must decode to 16, 24, or 32 bytes")
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        except ImportError as exc:
            raise EncryptionNotConfigured(
                "AES-GCM requires the optional 'cryptography' dependency"
            ) from exc
        self._aesgcm = AESGCM(self._key)

    def encrypt(self, plaintext: bytes) -> str:
        import os
        nonce = os.urandom(12)
        ciphertext = self._aesgcm.encrypt(nonce, plaintext, None)
        return base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii")

    def decrypt(self, token: str) -> bytes:
        raw = base64.urlsafe_b64decode(token.encode("ascii"))
        if len(raw) < 12 + 16:
            raise ValueError("Invalid AES-GCM token")
        return self._aesgcm.decrypt(raw[:12], raw[12:], None)
