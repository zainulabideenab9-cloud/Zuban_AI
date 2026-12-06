"""Offline benchmark runner for the synthetic Roman Urdu evaluation set.

No LLM judge is called. The default adapter and judge are deterministic and local.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Protocol
from urllib.request import Request, urlopen

from zuban_ai.router import classify_intent

DIMENSIONS = ("correctness", "language_understanding", "tone")


@dataclass(frozen=True)
class Prediction:
    intent: str
    response: str


class ModelAdapter(Protocol):
    name: str

    def predict(self, query: str) -> Prediction: ...


class Judge(Protocol):
    name: str

    def score(self, item: dict[str, Any], prediction: Prediction) -> dict[str, dict[str, Any]]: ...


class RuleBasedAdapter:
    """Uses the repository's existing deterministic intent router."""

    name = "rule"

    def predict(self, query: str) -> Prediction:
        intent = classify_intent(query)
        return Prediction(intent=intent, response="Ji, main aap ki madad karta hoon. Mazeed tafseel share kar dein.")


class HTTPAdapter:
    """Optional JSON HTTP adapter. Only used when explicitly selected by CLI."""

    name = "http"

    def __init__(self, endpoint: str | None = None) -> None:
        self.endpoint = endpoint or os.getenv("ZUBAN_EVAL_HTTP_URL", "")
        if not self.endpoint:
            raise ValueError("Set ZUBAN_EVAL_HTTP_URL to use the optional HTTP adapter")

    def predict(self, query: str) -> Prediction:
        payload = json.dumps({"query": query}).encode("utf-8")
        request = Request(self.endpoint, data=payload, headers={"Content-Type": "application/json"}, method="POST")
        with urlopen(request, timeout=30) as response:  # no network call unless explicitly selected
            result = json.loads(response.read().decode("utf-8"))
        return Prediction(intent=str(result["intent"]), response=str(result.get("response", "")))


class FakeJudge:
    """Deterministic test judge; scores are heuristics, not human or LLM judgments."""

    name = "fake-deterministic"

    def score(self, item: dict[str, Any], prediction: Prediction) -> dict[str, dict[str, Any]]:
        correct = prediction.intent == item["expected_intent"]
        response = prediction.response.strip()
        return {
            "correctness": {
                "score": 5 if correct else 1,
                "justification": "Predicted intent matches expected intent." if correct else
                    f"Predicted {prediction.intent!r}; expected {item['expected_intent']!r}.",
            },
            "language_understanding": {
                "score": 5 if correct else 2,
                "justification": "Intent label aligns with the benchmark query." if correct else
                    "Intent mismatch indicates the query meaning was not mapped to the expected category.",
            },
            "tone": {
                "score": 5 if response and any(word in response.lower() for word in ("ji", "please", "shukriya")) else 3,
                "justification": "Non-empty response uses a polite marker." if response and any(
                    word in response.lower() for word in ("ji", "please", "shukriya")
                ) else "Response is empty or has no recognized polite marker.",
            },
        }


def load_dataset(path: str | Path) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    examples = data.get("examples")
    if not isinstance(examples, list):
        raise ValueError("Dataset must contain an examples list")
    if data.get("example_count") != len(examples):
        raise ValueError("example_count does not match examples length")
    required = {"id", "query", "expected_intent", "expected_behavior", "difficulty"}
    for item in examples:
        missing = required - item.keys()
        if missing:
            raise ValueError(f"Example {item.get('id', '<unknown>')} missing: {sorted(missing)}")
    return data


def evaluate(dataset: dict[str, Any], adapter: ModelAdapter, judge: Judge | None = None) -> dict[str, Any]:
    judge = judge or FakeJudge()
    rows: list[dict[str, Any]] = []
    for item in dataset["examples"]:
        prediction = adapter.predict(item["query"])
        scores = judge.score(item, prediction)
        row = {
            "id": item["id"], "query": item["query"],
            "expected_intent": item["expected_intent"], "predicted_intent": prediction.intent,
            "intent_correct": prediction.intent == item["expected_intent"],
            "response": prediction.response,
            **{dim: scores[dim]["score"] for dim in DIMENSIONS},
            **{f"{dim}_justification": scores[dim]["justification"] for dim in DIMENSIONS},
        }
        row["rubric_aggregate"] = round(sum(row[d] for d in DIMENSIONS) / 3, 2)
        rows.append(row)
    return {
        "report_version": "1.0",
        "dataset_name": dataset.get("dataset_name", "unnamed"),
        "dataset_version": dataset.get("version"),
        "dataset_status": dataset.get("dataset_status"),
        "synthetic": dataset.get("synthetic", False),
        "human_review_required": dataset.get("human_review_required", False),
        "adapter": adapter.name,
        "judge": judge.name,
        "judge_disclaimer": "Deterministic heuristic judge; not an LLM-as-a-judge and not human evaluation.",
        "total": len(rows),
        "intent_accuracy": round(sum(r["intent_correct"] for r in rows) / len(rows), 4) if rows else 0.0,
        "aggregate_scores": {
            dim: round(sum(r[dim] for r in rows) / len(rows), 2) if rows else 0.0 for dim in DIMENSIONS
        } | {"rubric_aggregate": round(sum(r["rubric_aggregate"] for r in rows) / len(rows), 2) if rows else 0.0},
        "per_intent": _per_intent(rows),
        "results": rows,
    }


def _per_intent(rows: list[dict[str, Any]]) -> dict[str, Any]:
    output: dict[str, Any] = {}
    for intent in sorted({r["expected_intent"] for r in rows}):
        group = [r for r in rows if r["expected_intent"] == intent]
        output[intent] = {
            "count": len(group),
            "intent_accuracy": round(sum(r["intent_correct"] for r in group) / len(group), 4),
            **{dim: round(sum(r[dim] for r in group) / len(group), 2) for dim in DIMENSIONS},
            "rubric_aggregate": round(sum(r["rubric_aggregate"] for r in group) / len(group), 2),
        }
    return output


def compare_reports(base: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    """Return candidate-minus-base deltas; positive means candidate is higher."""
    metric_keys = ["intent_accuracy", *DIMENSIONS, "rubric_aggregate"]
    base_metrics = {"intent_accuracy": base["intent_accuracy"], **base["aggregate_scores"]}
    candidate_metrics = {"intent_accuracy": candidate["intent_accuracy"], **candidate["aggregate_scores"]}
    return {
        "base_adapter": base.get("adapter"),
        "candidate_adapter": candidate.get("adapter"),
        "deltas": {key: round(candidate_metrics[key] - base_metrics[key], 4) for key in metric_keys},
        "per_intent_deltas": {
            intent: {
                key: round(candidate["per_intent"][intent][key] - base["per_intent"][intent][key], 4)
                for key in ["intent_accuracy", *DIMENSIONS, "rubric_aggregate"]
            }
            for intent in sorted(set(base["per_intent"]) & set(candidate["per_intent"]))
        },
    }


def export_json(report: dict[str, Any], path: str | Path) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def export_csv(report: dict[str, Any], path: str | Path) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    rows = report.get("results", [])
    fields = list(rows[0].keys()) if rows else [
        "id", "query", "expected_intent", "predicted_intent", "intent_correct", "response",
        *DIMENSIONS, *(f"{d}_justification" for d in DIMENSIONS), "rubric_aggregate"
    ]
    with target.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the offline Roman Urdu benchmark.")
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--adapter", choices=("rule", "http"), default="rule")
    parser.add_argument("--out", required=True, help="JSON report output path")
    parser.add_argument("--csv-out", help="CSV output path (default: same stem with .csv)")
    args = parser.parse_args(argv)
    dataset = load_dataset(args.dataset)
    adapter: ModelAdapter = RuleBasedAdapter() if args.adapter == "rule" else HTTPAdapter()
    report = evaluate(dataset, adapter)
    export_json(report, args.out)
    csv_path = args.csv_out or str(Path(args.out).with_suffix(".csv"))
    export_csv(report, csv_path)
    print(f"Evaluated {report['total']} queries; intent accuracy={report['intent_accuracy']:.2%}")
    print(f"JSON: {args.out}\nCSV: {csv_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
