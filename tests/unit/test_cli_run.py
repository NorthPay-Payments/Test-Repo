import json
import socket
from pathlib import Path

import jsonschema
import yaml

from tester_agent.cli import main

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "contracts/samples/input/valid_np101_verify.json"


def test_cli_run_returns_valid_result(tmp_path, monkeypatch, capsys):
    config = {
        "repository": {"path": "repo"},
        "approvals": {"file": "approvals.json"},
        "llm": {"provider": "mock", "responses_dir": "recordings", "prompt_template": "prompt"},
        "artifacts": {"root": "artifacts"},
    }
    task_doc = json.loads(SAMPLE.read_text())
    (tmp_path / "approvals.json").write_text(json.dumps([{
        "gate": "PLAN_APPROVAL", "run_id": task_doc["run_id"], "approved": True,
        "approved_by": "reviewer@northpay.test", "approved_at": "2026-12-05T12:00:00+00:00",
        "why": "Test approval.",
    }]), encoding="utf-8")
    config_path = tmp_path / "config.yaml"
    config_path.write_text(yaml.safe_dump(config), encoding="utf-8")

    def block_network(*args, **kwargs):
        raise AssertionError("Network calls are not allowed")

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("TESTER_LLM", "mock")
    monkeypatch.setattr(socket.socket, "connect", block_network)
    monkeypatch.setattr(socket, "create_connection", block_network)
    monkeypatch.setattr(socket, "getaddrinfo", block_network)

    assert main(["run", "--task", str(SAMPLE), "--config", str(config_path)]) == 0
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    schema = json.loads((ROOT / "contracts/schemas/tester_result.v0.1.schema.json").read_text())
    jsonschema.validate(result, schema)
    task = json.loads(SAMPLE.read_text())
    assert (result["run_id"], result["task_id"]) == (task["run_id"], task["task_id"])
    assert result["status"] == "needs_clarification"
    assert result["errors"][0]["code"] == "inconclusive"
    assert result["outputs"]["tests_run"] == 0
    assert not captured.err
    assert (tmp_path / "artifacts" / task["run_id"] / task["task_id"] / "steps.jsonl").exists()


def test_run_reports_task_and_config_errors(tmp_path, capsys):
    missing = tmp_path / "missing.json"
    assert main(["run", "--task", str(missing)]) == 1
    assert "error" in json.loads(capsys.readouterr().err)

    bad = tmp_path / "bad.json"
    bad.write_text("{}", encoding="utf-8")
    assert main(["run", "--task", str(bad)]) == 2
    assert json.loads(capsys.readouterr().err)["rejected"] is True

    assert main(["run", "--task", str(SAMPLE), "--config", str(missing)]) == 1
    assert "error" in json.loads(capsys.readouterr().err)
