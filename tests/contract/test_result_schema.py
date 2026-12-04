"""Contract tests for the result envelope and the published JSON Schemas."""

from __future__ import annotations

import copy
import json
import subprocess
import sys

import jsonschema
import pytest
from pydantic import ValidationError

from tester_agent.contract import STATUSES, validate_result

from ..conftest import ROOT, SAMPLES, SCHEMAS

OUTPUTS = sorted(p.name for p in (SAMPLES / "output").glob("*.json"))


def _schema(name: str) -> dict:
    return json.loads((SCHEMAS / name).read_text())


def test_committed_schemas_match_models():
    res = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "export_schemas.py"), "--check"],
        check=False, capture_output=True, text=True,
    )
    assert res.returncode == 0, res.stderr


def test_input_sample_matches_json_schema(load_sample):
    jsonschema.validate(load_sample("input/valid_np101_verify.json"), _schema("tester_task.v0.1.schema.json"))


@pytest.mark.parametrize("name", OUTPUTS)
def test_output_samples_are_valid(name, load_sample):
    data = load_sample(f"output/{name}")
    jsonschema.validate(data, _schema("tester_result.v0.1.schema.json"))
    validate_result(data)


def test_samples_cover_all_four_statuses(load_sample):
    seen = {load_sample(f"output/{n}")["status"] for n in OUTPUTS}
    assert seen == set(STATUSES)


def test_succeeded_requires_empty_errors(load_sample):
    data = copy.deepcopy(load_sample("output/succeeded_verdict_pass.json"))
    data["errors"] = [{"code": "x", "message": "y"}]
    with pytest.raises(ValidationError):
        validate_result(data)


@pytest.mark.parametrize("name", ["failed.json", "needs_clarification.json", "blocked_by_guardrail.json"])
def test_non_success_requires_errors(name, load_sample):
    data = copy.deepcopy(load_sample(f"output/{name}"))
    data["errors"] = []
    with pytest.raises(ValidationError):
        validate_result(data)


def test_success_requires_report_and_defect_list(load_sample):
    data = copy.deepcopy(load_sample("output/succeeded_verdict_pass.json"))
    data["artifacts"] = [a for a in data["artifacts"] if a["type"] != "defect_list"]
    with pytest.raises(ValueError, match="defect_list"):
        validate_result(data)


def test_success_with_added_tests_requires_full_commit(load_sample):
    data = copy.deepcopy(load_sample("output/succeeded_verdict_pass.json"))
    data["outputs"]["commit"] = None
    with pytest.raises(ValueError, match="commit"):
        validate_result(data)
    data["outputs"]["commit"] = "a1f3c9e"
    with pytest.raises(ValidationError):
        validate_result(data)


def test_negative_metrics_are_rejected(load_sample):
    data = copy.deepcopy(load_sample("output/succeeded_verdict_pass.json"))
    data["metrics"]["tokens"] = -1
    with pytest.raises(ValidationError):
        validate_result(data)
