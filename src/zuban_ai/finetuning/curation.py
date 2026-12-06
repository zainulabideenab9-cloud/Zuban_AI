"""Human-verified example curation into instruction-tuning JSONL.

This module intentionally accepts only explicitly verified examples. It is a
local data-preparation utility, not a consent or privacy-compliance system.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

# Conservative phone-like matcher: 7–15 digits, allowing common separators.
_PHONE_PATTERN = re.compile(r"(?<!\w)(?:\+?\d[\d\s().-]{5,}\d)(?!\w)")


def redact_phone_like(value: str) -> str:
    """Replace phone-like digit sequences without altering ordinary short IDs."""
    def replace(match: re.Match[str]) -> str:
        digits = re.sub(r"\D", "", match.group(0))
        return "[REDACTED_PHONE]" if 7 <= len(digits) <= 15 else match.group(0)
    return _PHONE_PATTERN.sub(replace, value)


def hash_sender_id(sender_id: str) -> str:
    """Return a stable, non-reversible SHA-256 identifier for a sender value."""
    return hashlib.sha256(sender_id.encode("utf-8")).hexdigest()


def curate_examples(examples: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Filter unverified examples and emit safe instruction-tuning records."""
    curated: list[dict[str, Any]] = []
    for index, example in enumerate(examples):
        if example.get("human_verified") is not True:
            continue
        required = ("instruction", "input", "output", "intent")
        missing = [field for field in required if not isinstance(example.get(field), str)]
        if missing:
            raise ValueError(f"Verified example at index {index} missing string fields: {missing}")
        sender_id = str(example.get("sender_id", ""))
        source_value = example.get("source", "synthetic_fixture")
        if isinstance(source_value, dict):
            source = {str(k): redact_phone_like(str(v)) for k, v in source_value.items()}
        else:
            source = {"label": redact_phone_like(str(source_value))}
        if sender_id:
            source["sender_id_hash"] = hash_sender_id(sender_id)
        curated.append({
            "instruction": redact_phone_like(example["instruction"]),
            "input": redact_phone_like(example["input"]),
            "output": redact_phone_like(example["output"]),
            "intent": redact_phone_like(example["intent"]),
            "source": source,
        })
    return curated


def load_and_curate(input_path: str | Path) -> list[dict[str, Any]]:
    data = json.loads(Path(input_path).read_text(encoding="utf-8"))
    examples = data.get("examples") if isinstance(data, dict) else data
    if not isinstance(examples, list):
        raise ValueError("Input must be a JSON list or an object containing an examples list")
    return curate_examples(examples)


def write_jsonl(records: list[dict[str, Any]], output_path: str | Path) -> None:
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
