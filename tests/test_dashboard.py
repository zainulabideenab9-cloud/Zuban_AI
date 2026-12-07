import json
import os
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from zuban_ai import dashboard
from zuban_ai.main import app

client = TestClient(app)


def _report(**overrides):
    report = {
        "report_version": "1.0",
        "dataset_name": "Zuban AI Roman Urdu Benchmark v1",
        "dataset_version": "1.0.0",
        "dataset_status": "SYNTHETIC V1 — not human-curated; human review required.",
        "synthetic": True,
        "human_review_required": True,
        "adapter": "rule",
        "judge": "fake-deterministic",
        "judge_disclaimer": "Deterministic heuristic judge; not an LLM-as-a-judge and not human evaluation.",
        "total": 100,
        "intent_accuracy": 0.72,
        "aggregate_scores": {
            "correctness": 3.88,
            "language_understanding": 4.12,
            "tone": 5.0,
            "rubric_aggregate": 4.33,
        },
        "per_intent": {
            "order_status": {"count": 20, "intent_accuracy": 0.8},
            "return": {"count": 20, "intent_accuracy": 0.7},
        },
        "results": [{"query": "synthetic query text", "response": "synthetic response"}],
    }
    report.update(overrides)
    return report


def _write_report(directory: Path, name: str, report=None) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text(json.dumps(_report() if report is None else report), encoding="utf-8")
    return path


def test_dashboard_serves_self_contained_html():
    response = client.get("/dashboard")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "Zuban AI" in response.text
    assert "fetch(\"/api/eval/latest\"" in response.text
    assert "<script src=" not in response.text
    assert "cdn." not in response.text


def test_latest_and_reports_return_honest_empty_state(tmp_path, monkeypatch):
    monkeypatch.setattr(dashboard, "REPORTS_DIR", tmp_path / "missing-reports")

    latest = client.get("/api/eval/latest")
    reports = client.get("/api/eval/reports")

    assert latest.status_code == 200
    assert latest.json() == {
        "status": "no_report",
        "message": "No JSON evaluation reports were found in reports/.",
        "report": None,
    }
    assert reports.status_code == 200
    assert reports.json()["status"] == "no_report"
    assert reports.json()["count"] == 0
    assert reports.json()["reports"] == []
    assert latest.headers["cache-control"] == "no-store"


def test_latest_returns_validated_summary_without_per_example_text(tmp_path, monkeypatch):
    _write_report(tmp_path, "eval_report.json")
    monkeypatch.setattr(dashboard, "REPORTS_DIR", tmp_path)

    response = client.get("/api/eval/latest")
    payload = response.json()

    assert response.status_code == 200
    assert payload["status"] == "ok"
    assert payload["report"]["total"] == 100
    assert payload["report"]["intent_accuracy"] == 0.72
    assert payload["report"]["aggregate_scores"]["correctness"] == 3.88
    assert payload["report"]["intent_coverage"] == ["order_status", "return"]
    assert payload["report"]["synthetic"] is True
    assert payload["report"]["human_review_required"] is True
    assert "results" not in payload["report"]
    assert "synthetic query text" not in response.text


def test_latest_includes_optional_base_candidate_deltas(tmp_path, monkeypatch):
    report = _report(comparison={
        "base_adapter": "rule",
        "candidate_adapter": "candidate",
        "deltas": {
            "intent_accuracy": 0.08,
            "correctness": 0.4,
            "tone": -0.1,
            "unknown_metric": 99,
        },
        "per_intent_deltas": {"return": {"intent_accuracy": 0.1}},
    })
    _write_report(tmp_path, "compared.json", report)
    monkeypatch.setattr(dashboard, "REPORTS_DIR", tmp_path)

    payload = client.get("/api/eval/latest").json()["report"]
    assert payload["comparison"]["base_adapter"] == "rule"
    assert payload["comparison"]["candidate_adapter"] == "candidate"
    assert payload["comparison"]["deltas"] == {
        "correctness": 0.4,
        "tone": -0.1,
        "intent_accuracy": 0.08,
    }
    assert payload["comparison"]["per_intent_deltas"]["return"]["intent_accuracy"] == 0.1


def test_reports_are_newest_first_and_mark_invalid_files(tmp_path, monkeypatch):
    older = _write_report(tmp_path, "older.json")
    newer = tmp_path / "newer.json"
    newer.write_text("{not valid json", encoding="utf-8")
    os.utime(older, (time.time() - 30, time.time() - 30))
    os.utime(newer, (time.time(), time.time()))
    monkeypatch.setattr(dashboard, "REPORTS_DIR", tmp_path)

    response = client.get("/api/eval/reports")
    payload = response.json()

    assert response.status_code == 200
    assert payload["status"] == "partial"
    assert payload["count"] == 1
    assert payload["invalid_count"] == 1
    assert [item["filename"] for item in payload["reports"]] == ["newer.json", "older.json"]
    assert payload["reports"][0]["status"] == "invalid"
    assert payload["reports"][1]["status"] == "ok"


def test_latest_returns_controlled_error_for_malformed_json(tmp_path, monkeypatch):
    (tmp_path / "broken.json").write_text("not-json", encoding="utf-8")
    monkeypatch.setattr(dashboard, "REPORTS_DIR", tmp_path)

    response = client.get("/api/eval/latest")
    assert response.status_code == 422
    assert response.json()["detail"] == "The latest evaluation report is invalid or unreadable."
    assert str(tmp_path) not in response.text


def test_latest_rejects_invalid_metric_schema(tmp_path, monkeypatch):
    _write_report(tmp_path, "invalid-metric.json", _report(intent_accuracy=1.5))
    monkeypatch.setattr(dashboard, "REPORTS_DIR", tmp_path)

    response = client.get("/api/eval/latest")
    assert response.status_code == 422


def test_oversized_report_is_rejected(tmp_path, monkeypatch):
    _write_report(tmp_path, "large.json")
    monkeypatch.setattr(dashboard, "REPORTS_DIR", tmp_path)
    monkeypatch.setattr(dashboard, "MAX_REPORT_BYTES", 20)

    response = client.get("/api/eval/latest")
    assert response.status_code == 422


def test_symlink_report_is_not_followed(tmp_path, monkeypatch):
    outside = tmp_path.parent / f"{tmp_path.name}-outside.json"
    outside.write_text(json.dumps(_report()), encoding="utf-8")
    reports_dir = tmp_path / "reports"
    reports_dir.mkdir()
    link = reports_dir / "linked.json"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("Symlinks are unavailable in this environment")
    monkeypatch.setattr(dashboard, "REPORTS_DIR", reports_dir)

    response = client.get("/api/eval/latest")
    assert response.status_code == 200
    assert response.json()["status"] == "no_report"


def test_reports_path_must_be_a_directory(tmp_path, monkeypatch):
    reports_path = tmp_path / "reports-file"
    reports_path.write_text("not a directory", encoding="utf-8")
    monkeypatch.setattr(dashboard, "REPORTS_DIR", reports_path)

    response = client.get("/api/eval/reports")
    assert response.status_code == 503



def test_dashboard_returns_not_found_if_static_asset_is_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(dashboard, "DASHBOARD_FILE", tmp_path / "missing.html")
    response = client.get("/dashboard")
    assert response.status_code == 404


def test_symlinked_reports_directory_is_rejected(tmp_path, monkeypatch):
    target = tmp_path / "actual-reports"
    target.mkdir()
    reports_link = tmp_path / "reports-link"
    try:
        reports_link.symlink_to(target, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Directory symlinks are unavailable in this environment")
    monkeypatch.setattr(dashboard, "REPORTS_DIR", reports_link)

    response = client.get("/api/eval/latest")
    assert response.status_code == 503
    assert "symlink" in response.json()["detail"]


def test_latest_rejects_non_object_json_and_overflowing_metrics(tmp_path, monkeypatch):
    (tmp_path / "array.json").write_text("[]", encoding="utf-8")
    monkeypatch.setattr(dashboard, "REPORTS_DIR", tmp_path)
    assert client.get("/api/eval/latest").status_code == 422

    (tmp_path / "array.json").unlink()
    _write_report(tmp_path, "overflow.json", _report(intent_accuracy=10**400))
    assert client.get("/api/eval/latest").status_code == 422


def test_zero_example_report_is_rejected_without_sample_metrics(tmp_path, monkeypatch):
    report = _report(
        total=0,
        intent_accuracy=0.0,
        per_intent={},
        aggregate_scores={"correctness": 0, "language_understanding": 0, "tone": 0},
    )
    # The runner emits zero rubric averages for no examples; those are not 1–5 scores.
    _write_report(tmp_path, "empty.json", report)
    monkeypatch.setattr(dashboard, "REPORTS_DIR", tmp_path)
    response = client.get("/api/eval/latest")
    assert response.status_code == 422
