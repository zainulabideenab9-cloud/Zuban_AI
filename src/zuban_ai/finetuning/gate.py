"""Evaluation threshold gate for candidate model records."""
from __future__ import annotations

from typing import Any

from zuban_ai.finetuning.registry import ModelRecord


def evaluate_gate(
    record: ModelRecord,
    report: dict[str, Any],
    min_intent_accuracy: float = 0.80,
    min_aggregate_score: float = 4.0,
) -> ModelRecord:
    """Mutate and return a candidate record with approval/rejection reasons."""
    if record.kind not in ("candidate", "fine_tuned"):
        raise ValueError("Only candidate or fine_tuned model records can pass the eval gate")
    if not (0 <= min_intent_accuracy <= 1 and 1 <= min_aggregate_score <= 5):
        raise ValueError("Thresholds must be intent accuracy 0..1 and aggregate score 1..5")
    reasons: list[str] = []
    accuracy = float(report.get("intent_accuracy", 0.0))
    aggregates = report.get("aggregate_scores", {})
    rubric_score = float(aggregates.get("rubric_aggregate", 0.0))
    if accuracy < min_intent_accuracy:
        reasons.append(f"intent_accuracy {accuracy:.4f} is below required {min_intent_accuracy:.4f}")
    if rubric_score < min_aggregate_score:
        reasons.append(f"rubric_aggregate {rubric_score:.2f} is below required {min_aggregate_score:.2f}")
    record.metrics = {"intent_accuracy": accuracy, "rubric_aggregate": rubric_score}
    record.status = "rejected" if reasons else "approved"
    record.rejection_reasons = reasons
    return record
