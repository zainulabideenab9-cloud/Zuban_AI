"""Trainer interfaces. The fake trainer writes metadata only; it trains no model."""
from __future__ import annotations

import importlib.util
import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol


class NotConfigured(RuntimeError):
    """Raised when a real training backend is unavailable or not implemented."""


@dataclass(frozen=True)
class JobConfig:
    base_model: str
    dataset_path: str
    output_dir: str
    lora_rank: int = 8
    epochs: int = 1
    learning_rate: float = 0.0002

    def validate(self) -> None:
        if not self.base_model or not self.dataset_path or not self.output_dir:
            raise ValueError("base_model, dataset_path, and output_dir are required")
        if self.lora_rank < 1 or self.epochs < 1 or self.learning_rate <= 0:
            raise ValueError("lora_rank and epochs must be positive; learning_rate must be > 0")
        if not Path(self.dataset_path).is_file():
            raise FileNotFoundError(self.dataset_path)


class Trainer(Protocol):
    def train(self, config: JobConfig) -> Path: ...


class FakeTrainer:
    """Creates a clearly labelled fake adapter manifest for offline tests."""

    def train(self, config: JobConfig) -> Path:
        config.validate()
        output = Path(config.output_dir)
        output.mkdir(parents=True, exist_ok=True)
        manifest = output / "fake_adapter_manifest.json"
        manifest.write_text(json.dumps({
            "artifact_type": "fake_adapter_manifest",
            "training_performed": False,
            "weights_created": False,
            "base_model": config.base_model,
            "dataset_path": config.dataset_path,
            "lora_rank": config.lora_rank,
            "epochs": config.epochs,
            "learning_rate": config.learning_rate,
            "trainer": "fake",
        }, indent=2) + "\n", encoding="utf-8")
        return manifest


class HuggingFaceTrainer:
    """Explicit placeholder; never starts training or downloads model weights."""

    def train(self, config: JobConfig) -> Path:
        configured = os.getenv("ZUBAN_ENABLE_HF_TRAINING", "").lower() in {"1", "true", "yes"}
        dependencies_present = all(importlib.util.find_spec(name) for name in ("torch", "transformers", "peft"))
        if not configured or not dependencies_present:
            raise NotConfigured(
                "Hugging Face training is not configured. Set ZUBAN_ENABLE_HF_TRAINING=true "
                "and install optional torch, transformers, and peft dependencies."
            )
        raise NotConfigured(
            "HuggingFaceTrainer is an interface stub in Chunk 6; real LoRA/QLoRA training is not implemented."
        )
