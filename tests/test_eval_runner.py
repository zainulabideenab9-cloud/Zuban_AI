import csv
import json

from zuban_ai.eval.runner import (
    FakeJudge,
    Prediction,
    RuleBasedAdapter,
    compare_reports,
    evaluate,
    export_csv,
    export_json,
    load_dataset,
)


def test_benchmark_has_100_examples_and_all_intents():
    path = "data/eval/roman_urdu_benchmark_v1.json"
    dataset = load_dataset(path)
    assert len(dataset["examples"]) == 100
    assert dataset["example_count"] == 100
    assert set(x["expected_intent"] for x in dataset["examples"]) == {
        "order_status", "return", "refund", "complaint", "product_question", "chitchat"
    }
    assert dataset["synthetic"] is True
    assert dataset["human_review_required"] is True
    assert all({"id", "query", "expected_intent", "expected_behavior", "difficulty"} <= x.keys()
               for x in dataset["examples"])


def test_runner_completes_with_rule_adapter():
    dataset = load_dataset("data/eval/roman_urdu_benchmark_v1.json")
    report = evaluate(dataset, RuleBasedAdapter())
    assert report["total"] == 100
    assert set(report["per_intent"]) == set(dataset["intents"])
    assert "not an LLM-as-a-judge" in report["judge_disclaimer"]
    assert all(1 <= row["correctness"] <= 5 for row in report["results"])


def test_metrics_on_tiny_fixture_are_exact():
    dataset = {"dataset_name": "tiny", "version": "test", "examples": [
        {"id": "1", "query": "hello", "expected_intent": "chitchat", "expected_behavior": "polite", "difficulty": "easy"},
        {"id": "2", "query": "order status", "expected_intent": "order_status", "expected_behavior": "track", "difficulty": "easy"},
    ]}
    class Fixed:
        name = "fixed"
        def predict(self, query):
            return Prediction("chitchat", "Ji, shukriya.")
    report = evaluate(dataset, Fixed(), FakeJudge())
    assert report["intent_accuracy"] == 0.5
    assert report["per_intent"]["chitchat"]["count"] == 1
    assert report["aggregate_scores"]["correctness"] == 3.0
    assert report["results"][0]["rubric_aggregate"] == 5.0
    assert report["results"][1]["rubric_aggregate"] == 2.67


def test_comparison_deltas_are_candidate_minus_base():
    base = {"adapter": "base", "intent_accuracy": 0.5,
            "aggregate_scores": {"correctness": 3, "language_understanding": 3, "tone": 4, "rubric_aggregate": 3.33},
            "per_intent": {"chitchat": {"intent_accuracy": 1.0, "correctness": 5, "language_understanding": 5, "tone": 5, "rubric_aggregate": 5}}}
    candidate = {"adapter": "candidate", "intent_accuracy": 0.75,
                 "aggregate_scores": {"correctness": 4, "language_understanding": 4, "tone": 3, "rubric_aggregate": 3.67},
                 "per_intent": {"chitchat": {"intent_accuracy": 0.5, "correctness": 3, "language_understanding": 3, "tone": 4, "rubric_aggregate": 3.33}}}
    delta = compare_reports(base, candidate)
    assert delta["deltas"] == {"intent_accuracy": 0.25, "correctness": 1, "language_understanding": 1, "tone": -1, "rubric_aggregate": 0.34}
    assert delta["per_intent_deltas"]["chitchat"]["intent_accuracy"] == -0.5


def test_json_and_csv_exports_have_valid_shapes(tmp_path):
    dataset = load_dataset("data/eval/roman_urdu_benchmark_v1.json")
    report = evaluate(dataset, RuleBasedAdapter())
    json_path, csv_path = tmp_path / "report.json", tmp_path / "report.csv"
    export_json(report, json_path)
    export_csv(report, csv_path)
    loaded = json.loads(json_path.read_text(encoding="utf-8"))
    assert loaded["total"] == 100 and len(loaded["results"]) == 100
    with csv_path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 100
    assert {"expected_intent", "predicted_intent", "correctness_justification"} <= rows[0].keys()
