"""Small JSON-backed model registry; suitable for local demos only."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal

ModelKind = Literal["base", "candidate", "fine_tuned"]
ModelStatus = Literal["candidate", "approved", "rejected"]


@dataclass
class ModelRecord:
    model_id: str
    kind: ModelKind
    version: str
    dataset_version: str
    eval_report_path: str | None = None
    metrics: dict[str, float] = field(default_factory=dict)
    status: ModelStatus = "candidate"
    demo: bool = False
    rejection_reasons: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ModelRecord":
        return cls(**data)


class ModelRegistry:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def load(self) -> list[ModelRecord]:
        if not self.path.exists():
            return []
        data = json.loads(self.path.read_text(encoding="utf-8"))
        return [ModelRecord.from_dict(item) for item in data.get("models", [])]

    def save(self, records: list[ModelRecord]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"registry_version": "1.0", "models": [asdict(record) for record in records]}
        self.path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    def upsert(self, record: ModelRecord) -> None:
        records = self.load()
        for index, current in enumerate(records):
            if current.model_id == record.model_id:
                records[index] = record
                break
        else:
            records.append(record)
        self.save(records)


DEFAULT_REGISTRY = "data/registry/models.json"
