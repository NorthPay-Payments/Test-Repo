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
    data = copy.deepcopy(load_sample("output/succeeded.json"))
    data["errors"] = [{"code": "x", "message": "y"}]
    with pytest.raises(ValidationError):
        validate_result(data)


@pytest.mark.parametrize("name", [
    "failed_defects_found.json", "failed_commit_mismatch.json", "needs_clarification.json",
    "needs_clarification_inconclusive.json", "blocked_by_guardrail.json",
])
def test_non_success_requires_errors(name, load_sample):
    data = copy.deepcopy(load_sample(f"output/{name}"))
    data["errors"] = []
    with pytest.raises(ValidationError):
        validate_result(data)


def test_success_requires_report_and_defect_list(load_sample):
    data = copy.deepcopy(load_sample("output/succeeded.json"))
    data["artifacts"] = [a for a in data["artifacts"] if a["type"] != "defect_list"]
    with pytest.raises(ValueError, match="defect_list"):
        validate_result(data)


def test_success_without_artifacts_dir_needs_no_artifacts(load_sample):
    """ADR-0007 fallback: with no artifacts_dir in Team 4's config, results travel in summary only."""
    data = copy.deepcopy(load_sample("output/succeeded.json"))
    data["artifacts"] = []
    validate_result(data, artifacts_required=False)
    with pytest.raises(ValueError, match="test_report"):
        validate_result(data)  # the default still demands the report


def test_outputs_are_exactly_team4_shape(load_sample):
    """Team 4's validate_result accepts exactly tests_run, defects and summary for the Tester."""
    data = copy.deepcopy(load_sample("output/succeeded.json"))
    assert set(data["outputs"]) == {"tests_run", "defects", "summary"}
    data["outputs"]["verdict"] = "pass"
    with pytest.raises(ValidationError):
        validate_result(data)


def test_defects_use_builder_repair_shape(load_sample):
    """Team 4 passes our defects to the Builder as repair_context: id, severity, description, file, line."""
    data = copy.deepcopy(load_sample("output/failed_defects_found.json"))
    assert set(data["outputs"]["defects"][0]) <= {"id", "severity", "description", "file", "line"}
    data["outputs"]["defects"][0]["category"] = "functional"
    with pytest.raises(ValidationError):
        validate_result(data)


def test_succeeded_cannot_carry_blocking_defects(load_sample):
    """Team 4 sends a succeeded Tester result to the merge gate, so it must not hide a real bug."""
    data = copy.deepcopy(load_sample("output/succeeded.json"))
    data["outputs"]["defects"] = [{"id": "D1", "severity": "high", "description": "bug"}]
    with pytest.raises(ValueError, match="blocking"):
        validate_result(data)


def test_failed_with_defects_says_defects_found(load_sample):
    """Lets Team 4 tell 'the change has bugs' (send back to Builder) from 'the Tester broke'."""
    data = copy.deepcopy(load_sample("output/failed_defects_found.json"))
    assert data["errors"][0]["code"] == "defects_found"
    data["errors"] = [{"code": "tool_error", "message": "pytest crashed"}]
    with pytest.raises(ValueError, match="defects_found"):
        validate_result(data)


@pytest.mark.parametrize("field", ["metrics.tokens", "metrics.iterations", "outputs.tests_run"])
def test_negative_counts_are_rejected(field, load_sample):
    data = copy.deepcopy(load_sample("output/succeeded.json"))
    section, key = field.split(".")
    data[section][key] = -1
    with pytest.raises(ValidationError):
        validate_result(data)


@pytest.mark.parametrize("summary", ["", "   ", "\n"])
def test_empty_summary_is_rejected(summary, load_sample):
    """Team 4 shows `summary` at the merge gate, so the Tester never sends a blank one."""
    data = copy.deepcopy(load_sample("output/succeeded.json"))
    data["outputs"]["summary"] = summary
    with pytest.raises(ValidationError, match="summary"):
        validate_result(data)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(data, _schema("tester_result.v0.1.schema.json"))
