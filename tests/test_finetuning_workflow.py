import csv
import json
from pathlib import Path

import pytest

from zuban_ai.finetuning.curation import curate_examples, load_and_curate, write_jsonl
from zuban_ai.finetuning.gate import evaluate_gate
from zuban_ai.finetuning.registry import ModelRecord, ModelRegistry
from zuban_ai.finetuning.trainer import FakeTrainer, JobConfig, NotConfigured, HuggingFaceTrainer


def test_curation_filters_unverified_redacts_and_hashes_sender():
    records = curate_examples([
        {"human_verified": False, "instruction": "x", "input": "y", "output": "z", "intent": "return"},
        {"human_verified": True, "instruction": "Help", "input": "Call me 03001234567", 
         "output": "Ji 0300-1234567", "intent": "complaint", "sender_id": "sender-123",
         "source": "synthetic 03123456789"},
    ])
    assert len(records) == 1
    row = records[0]
    assert set(row) == {"instruction", "input", "output", "intent", "source"}
    assert "03001234567" not in row["input"]
    assert "0300-1234567" not in row["output"]
    assert "03123456789" not in str(row["source"])
    assert row["source"]["sender_id_hash"] != "sender-123"
    assert len(row["source"]["sender_id_hash"]) == 64


def test_jsonl_shape_and_verified_requirement(tmp_path):
    source = tmp_path / "examples.json"
    source.write_text(json.dumps({"examples": [
        {"human_verified": True, "instruction": "I1", "input": "I2", "output": "O", "intent": "chitchat"},
        {"human_verified": "yes", "instruction": "I1", "input": "I2", "output": "O", "intent": "chitchat"},
    ]}), encoding="utf-8")
    output = tmp_path / "train.jsonl"
    records = load_and_curate(source)
    write_jsonl(records, output)
    lines = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
    assert len(lines) == 1
    assert set(lines[0]) == {"instruction", "input", "output", "intent", "source"}


def test_fake_trainer_writes_non_training_manifest(tmp_path):
    dataset = tmp_path / "data.jsonl"
    dataset.write_text('{"instruction":"x"}\n', encoding="utf-8")
    config = JobConfig("demo/base", str(dataset), str(tmp_path / "out"), 8, 2, 0.0001)
    manifest_path = FakeTrainer().train(config)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["training_performed"] is False
    assert manifest["weights_created"] is False
    assert manifest["lora_rank"] == 8


def test_registry_round_trip(tmp_path):
    registry = ModelRegistry(tmp_path / "registry.json")
    record = ModelRecord("model-a", "candidate", "v1", "dataset-v1", metrics={"intent_accuracy": 0.9})
    registry.upsert(record)
    loaded = registry.load()
    assert loaded == [record]


def test_eval_gate_approves_and_rejects_with_reasons():
    report_pass = {"intent_accuracy": 0.91, "aggregate_scores": {"rubric_aggregate": 4.3}}
    approved = ModelRecord("pass", "candidate", "v1", "d1")
    evaluate_gate(approved, report_pass, 0.9, 4.0)
    assert approved.status == "approved"
    assert approved.rejection_reasons == []

    rejected = ModelRecord("fail", "fine_tuned", "v1", "d1")
    evaluate_gate(rejected, {"intent_accuracy": 0.5, "aggregate_scores": {"rubric_aggregate": 3.2}}, 0.9, 4.0)
    assert rejected.status == "rejected"
    assert len(rejected.rejection_reasons) == 2


def test_huggingface_trainer_is_explicit_stub(tmp_path, monkeypatch):
    data = tmp_path / "data.jsonl"
    data.write_text("{}\n", encoding="utf-8")
    monkeypatch.delenv("ZUBAN_ENABLE_HF_TRAINING", raising=False)
    with pytest.raises(NotConfigured, match="not configured"):
        HuggingFaceTrainer().train(JobConfig("base", str(data), str(tmp_path / "out")))
