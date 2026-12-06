"""Command line tools for curation, fake training, and evaluation gating."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from zuban_ai.finetuning.curation import load_and_curate, write_jsonl
from zuban_ai.finetuning.gate import evaluate_gate
from zuban_ai.finetuning.registry import DEFAULT_REGISTRY, ModelRecord, ModelRegistry
from zuban_ai.finetuning.trainer import FakeTrainer, HuggingFaceTrainer, JobConfig


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Zuban AI offline fine-tuning workflow foundation")
    sub = parser.add_subparsers(dest="command", required=True)
    curate = sub.add_parser("curate", help="Curate human-verified examples to JSONL")
    curate.add_argument("--input", required=True)
    curate.add_argument("--out", required=True)
    train = sub.add_parser("train", help="Run a trainer interface")
    train.add_argument("--config", required=True)
    train.add_argument("--trainer", choices=("fake", "huggingface"), default="fake")
    gate = sub.add_parser("gate", help="Apply evaluation thresholds to a registry candidate")
    gate.add_argument("--registry", default=DEFAULT_REGISTRY)
    gate.add_argument("--report", required=True)
    gate.add_argument("--model-id", help="Candidate model ID; defaults to first candidate")
    gate.add_argument("--min-intent-accuracy", type=float, default=0.80)
    gate.add_argument("--min-aggregate-score", type=float, default=4.0)
    gate.add_argument("--dataset-version", default="unknown")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "curate":
        records = load_and_curate(args.input)
        write_jsonl(records, args.out)
        print(f"Wrote {len(records)} verified examples to {args.out}")
        return 0
    if args.command == "train":
        raw = json.loads(Path(args.config).read_text(encoding="utf-8"))
        config = JobConfig(**raw)
        trainer = FakeTrainer() if args.trainer == "fake" else HuggingFaceTrainer()
        manifest = trainer.train(config)
        print(f"Trainer artifact: {manifest}")
        return 0
    report = json.loads(Path(args.report).read_text(encoding="utf-8"))
    registry = ModelRegistry(args.registry)
    records = registry.load()
    target = next((r for r in records if r.model_id == args.model_id), None) if args.model_id else next(
        (r for r in records if r.status == "candidate" and r.kind in ("candidate", "fine_tuned")), None
    )
    if target is None:
        raise SystemExit("No matching candidate found in registry")
    target.eval_report_path = args.report
    target.dataset_version = args.dataset_version if args.dataset_version != "unknown" else target.dataset_version
    evaluate_gate(target, report, args.min_intent_accuracy, args.min_aggregate_score)
    registry.upsert(target)
    print(f"Model {target.model_id}: {target.status}")
    for reason in target.rejection_reasons:
        print(f"- {reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
