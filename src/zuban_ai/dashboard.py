"""Read-only local dashboard and safe evaluation-report API endpoints."""
from __future__ import annotations

import json
import math
import os
import stat
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import FileResponse

router = APIRouter(tags=["dashboard"])
REPORTS_DIR = Path(__file__).resolve().parents[2] / "reports"
DASHBOARD_FILE = Path(__file__).with_name("static") / "dashboard.html"
MAX_REPORT_BYTES = 5 * 1024 * 1024
RUBRIC_DIMENSIONS = ("correctness", "language_understanding", "tone")
COMPARISON_METRICS = (*RUBRIC_DIMENSIONS, "intent_accuracy", "rubric_aggregate")


class ReportReadError(ValueError):
    """Raised when a local report cannot be read or does not match the report schema."""


def _reports_root() -> Path | None:
    """Return the canonical reports directory, or None when it does not exist."""
    configured = Path(REPORTS_DIR)
    if configured.is_symlink():
        raise ReportReadError("The reports directory must not be a symlink.")
    try:
        root = configured.resolve(strict=True)
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise ReportReadError("The reports directory could not be accessed.") from exc
    if not root.is_dir():
        raise ReportReadError("The reports path is not a directory.")
    return root


def _report_files() -> list[tuple[Path, float]]:
    """List regular JSON files directly inside reports/, newest first."""
    root = _reports_root()
    if root is None:
        return []

    found: list[tuple[int, str, Path, float]] = []
    try:
        for candidate in root.iterdir():
            if candidate.suffix.lower() != ".json":
                continue
            try:
                metadata = candidate.lstat()
                if not stat.S_ISREG(metadata.st_mode):
                    continue
                if candidate.resolve(strict=True).parent != root:
                    continue
            except FileNotFoundError:
                continue
            except OSError:
                continue
            found.append((metadata.st_mtime_ns, candidate.name, candidate, metadata.st_mtime))
    except OSError as exc:
        raise ReportReadError("The reports directory could not be listed.") from exc

    found.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [(path, modified_at) for _, _, path, modified_at in found]


def _read_report(path: Path) -> tuple[dict[str, Any], float]:
    """Read one bounded regular file without following a final-component symlink."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise ReportReadError("The evaluation report could not be opened.") from exc

    try:
        try:
            metadata = os.fstat(descriptor)
            if not stat.S_ISREG(metadata.st_mode):
                raise ReportReadError("The evaluation report is not a regular file.")
            if metadata.st_size > MAX_REPORT_BYTES:
                raise ReportReadError("The evaluation report exceeds the size limit.")
            with os.fdopen(descriptor, "rb") as handle:
                descriptor = -1
                content = handle.read(MAX_REPORT_BYTES + 1)
        except OSError as exc:
            raise ReportReadError("The evaluation report could not be read.") from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)

    if len(content) > MAX_REPORT_BYTES:
        raise ReportReadError("The evaluation report exceeds the size limit.")
    try:
        decoded = content.decode("utf-8")
        report = json.loads(decoded)
    except (RecursionError, ValueError) as exc:
        raise ReportReadError("The evaluation report is not valid UTF-8 JSON.") from exc
    if not isinstance(report, dict):
        raise ReportReadError("The evaluation report must be a JSON object.")
    return report, metadata.st_mtime


def _number(value: Any, field: str, minimum: float, maximum: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ReportReadError(f"The evaluation report has an invalid {field} value.")
    try:
        result = float(value)
    except (OverflowError, ValueError) as exc:
        raise ReportReadError(f"The evaluation report has an invalid {field} value.") from exc
    if not math.isfinite(result) or not minimum <= result <= maximum:
        raise ReportReadError(f"The evaluation report has an invalid {field} value.")
    return result


def _count(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ReportReadError(f"The evaluation report has an invalid {field} value.")
    return value


def _optional_text(value: Any, limit: int = 1000) -> str | None:
    if not isinstance(value, str):
        return None
    return value[:limit]


def _safe_comparison(value: Any) -> dict[str, Any] | None:
    """Keep only known numeric comparison fields from optional report metadata."""
    if not isinstance(value, dict) or not isinstance(value.get("deltas"), dict):
        return None

    deltas: dict[str, float] = {}
    for metric in COMPARISON_METRICS:
        if metric not in value["deltas"]:
            continue
        try:
            deltas[metric] = _number(value["deltas"][metric], f"comparison.{metric}", -5, 5)
        except ReportReadError:
            continue

    if not deltas:
        return None

    per_intent_deltas: dict[str, dict[str, float]] = {}
    raw_per_intent = value.get("per_intent_deltas")
    if isinstance(raw_per_intent, dict):
        for intent, metrics in raw_per_intent.items():
            if not isinstance(intent, str) or not isinstance(metrics, dict):
                continue
            clean_metrics: dict[str, float] = {}
            for metric in COMPARISON_METRICS:
                if metric not in metrics:
                    continue
                try:
                    clean_metrics[metric] = _number(
                        metrics[metric], f"per_intent_deltas.{metric}", -5, 5
                    )
                except ReportReadError:
                    continue
            if clean_metrics:
                per_intent_deltas[intent[:80]] = clean_metrics

    return {
        "base_adapter": _optional_text(value.get("base_adapter"), 120),
        "candidate_adapter": _optional_text(value.get("candidate_adapter"), 120),
        "deltas": deltas,
        "per_intent_deltas": per_intent_deltas,
    }


def _normalise_report(report: dict[str, Any], filename: str, modified_at: float) -> dict[str, Any]:
    """Validate the report metrics and return a dashboard-safe summary."""
    total = _count(report.get("total"), "total")
    accuracy = _number(report.get("intent_accuracy"), "intent_accuracy", 0, 1)

    aggregate = report.get("aggregate_scores")
    if not isinstance(aggregate, dict):
        raise ReportReadError("The evaluation report is missing aggregate_scores.")
    aggregate_scores = {
        dimension: round(_number(aggregate.get(dimension), dimension, 1, 5), 2)
        for dimension in RUBRIC_DIMENSIONS
    }
    if "rubric_aggregate" in aggregate:
        aggregate_scores["rubric_aggregate"] = round(
            _number(aggregate["rubric_aggregate"], "rubric_aggregate", 1, 5), 2
        )

    raw_per_intent = report.get("per_intent")
    if not isinstance(raw_per_intent, dict):
        raise ReportReadError("The evaluation report is missing per_intent.")
    per_intent: dict[str, dict[str, Any]] = {}
    for intent, metrics in raw_per_intent.items():
        if not isinstance(intent, str) or not intent or not isinstance(metrics, dict):
            raise ReportReadError("The evaluation report has an invalid per_intent entry.")
        per_intent[intent[:80]] = {
            "count": _count(metrics.get("count"), f"{intent}.count"),
            "intent_accuracy": round(
                _number(metrics.get("intent_accuracy"), f"{intent}.intent_accuracy", 0, 1), 4
            ),
        }

    synthetic = report.get("synthetic")
    review_required = report.get("human_review_required")
    human_reviewed = report.get("human_reviewed")
    for field, value in (
        ("synthetic", synthetic),
        ("human_review_required", review_required),
        ("human_reviewed", human_reviewed),
    ):
        if value is not None and not isinstance(value, bool):
            raise ReportReadError(f"The evaluation report has an invalid {field} flag.")

    try:
        modified = datetime.fromtimestamp(modified_at, tz=timezone.utc).isoformat()
    except (OverflowError, OSError, ValueError):
        modified = None

    return {
        "filename": filename,
        "modified_at": modified,
        "report_version": _optional_text(report.get("report_version"), 80),
        "dataset_name": _optional_text(report.get("dataset_name"), 200),
        "dataset_version": _optional_text(report.get("dataset_version"), 80),
        "dataset_status": _optional_text(report.get("dataset_status"), 1000),
        "synthetic": synthetic,
        "human_review_required": review_required,
        "human_reviewed": human_reviewed,
        "adapter": _optional_text(report.get("adapter"), 120),
        "judge": _optional_text(report.get("judge"), 120),
        "judge_disclaimer": _optional_text(report.get("judge_disclaimer"), 500),
        "total": total,
        "intent_accuracy": round(accuracy, 4),
        "aggregate_scores": aggregate_scores,
        "per_intent": per_intent,
        "intent_coverage": sorted(per_intent),
        "comparison": _safe_comparison(report.get("comparison")),
    }


def _no_report_message() -> dict[str, Any]:
    return {
        "status": "no_report",
        "message": "No JSON evaluation reports were found in reports/.",
        "report": None,
    }


@router.get("/dashboard", response_class=FileResponse)
async def dashboard_page() -> FileResponse:
    """Serve the self-contained local dashboard page."""
    if not DASHBOARD_FILE.is_file():
        raise HTTPException(status_code=404, detail="Dashboard asset is unavailable.")
    return FileResponse(
        DASHBOARD_FILE,
        media_type="text/html",
        headers={"Cache-Control": "no-store"},
    )


@router.get("/api/eval/latest")
async def latest_eval_report(response: Response) -> dict[str, Any]:
    """Return the newest validated report summary, or an explicit empty state."""
    response.headers["Cache-Control"] = "no-store"
    try:
        files = _report_files()
    except ReportReadError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if not files:
        return _no_report_message()

    path, _ = files[0]
    try:
        raw_report, modified_at = _read_report(path)
        summary = _normalise_report(raw_report, path.name, modified_at)
    except ReportReadError as exc:
        raise HTTPException(
            status_code=422,
            detail="The latest evaluation report is invalid or unreadable.",
        ) from exc
    return {"status": "ok", "report": summary}


@router.get("/api/eval/reports")
async def list_eval_reports(response: Response) -> dict[str, Any]:
    """List report summaries newest-first and mark unreadable files without exposing details."""
    response.headers["Cache-Control"] = "no-store"
    try:
        files = _report_files()
    except ReportReadError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if not files:
        return {
            "status": "no_report",
            "count": 0,
            "invalid_count": 0,
            "reports": [],
            "message": "No JSON evaluation reports were found in reports/.",
        }

    reports: list[dict[str, Any]] = []
    valid_count = 0
    invalid_count = 0
    for path, modified_at in files:
        try:
            raw_report, actual_modified_at = _read_report(path)
            summary = _normalise_report(raw_report, path.name, actual_modified_at)
        except ReportReadError:
            invalid_count += 1
            try:
                modified = datetime.fromtimestamp(modified_at, tz=timezone.utc).isoformat()
            except (OverflowError, OSError, ValueError):
                modified = None
            reports.append({
                "filename": path.name,
                "modified_at": modified,
                "status": "invalid",
            })
            continue
        valid_count += 1
        summary["status"] = "ok"
        reports.append(summary)

    return {
        "status": "partial" if invalid_count else "ok",
        "count": valid_count,
        "invalid_count": invalid_count,
        "reports": reports,
    }
