"""Provider contracts and offline fakes for speech features.

No adapter in this module performs network access. Production adapters can implement
these protocols behind deployment-specific configuration in a later chunk.
"""
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ASRResult:
    transcript: str | None
    confidence: float


class ASRProvider(Protocol):
    def transcribe(self, media_id: str, mime_type: str | None = None) -> ASRResult: ...


class TTSProvider(Protocol):
    def synthesize(self, text: str) -> str | None:
        """Return a generated media ID, or None when audio is unavailable."""
        ...


class UnavailableASR:
    """Default safe adapter: audio is not transcribed in this chunk."""
    def transcribe(self, media_id: str, mime_type: str | None = None) -> ASRResult:
        return ASRResult(transcript=None, confidence=0.0)


class FakeASR:
    """Deterministic test adapter; only explicitly supplied fixture transcripts exist."""
    def __init__(self, transcripts: dict[str, str] | None = None, confidence: float = 0.99):
        self.transcripts = transcripts or {}
        self.confidence = confidence

    def transcribe(self, media_id: str, mime_type: str | None = None) -> ASRResult:
        transcript = self.transcripts.get(media_id)
        return ASRResult(transcript, self.confidence if transcript else 0.0)


class FakeTTS:
    """Offline placeholder that can optionally return a synthetic media ID."""
    def __init__(self, media_id: str | None = None):
        self.media_id = media_id

    def synthesize(self, text: str) -> str | None:
        return self.media_id


class UnavailableTTS:
    """Default adapter: synthesis is not configured."""
    def synthesize(self, text: str) -> str | None:
        return None
