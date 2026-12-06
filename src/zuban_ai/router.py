"""Small deterministic Roman Urdu intent router for the initial baseline."""

import re
from typing import Literal

Intent = Literal[
    "order_status",
    "return",
    "refund",
    "complaint",
    "product_question",
    "chitchat",
]

# Order is intentional: more specific refund/return terms precede generic complaint terms.
_RULES: tuple[tuple[Intent, tuple[str, ...]], ...] = (
    ("refund", ("refund", "paisy wapis", "paise wapis", "payment wapis", "raqam wapis")),
    ("return", ("return", "wapas bhej", "wapas bhejna", "wapas kar", "exchange", "tabdeel")),
    ("complaint", ("shikayat", "complaint", "masla", "kharab", "damage", "late", "pareshan", "ghalat item")),
    ("order_status", ("order", "parcel", "tracking", "track", "kahan hai", "kab ayega", "kab aye ga", "dispatch")),
    ("product_question", ("price", "qeemat", "available", "availability", "size", "rang", "color", "colour", "specification", "detail", "details", "kya hai")),
)


def classify_intent(text: str) -> Intent:
    """Classify a Roman Urdu message using keyword rules; unknown text is chitchat."""

    normalized = re.sub(r"[^a-z0-9\s]", " ", text.lower())
    normalized = " ".join(normalized.split())
    for intent, phrases in _RULES:
        if any(re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", normalized) for phrase in phrases):
            return intent
    return "chitchat"
