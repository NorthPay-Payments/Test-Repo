"""Contract tests: valid envelopes are accepted, invalid ones are rejected before any action."""

from __future__ import annotations

import json

import pytest

from tester_agent.cli import main as cli_main
from tester_agent.contract import EnvelopeRejected, parse_task

from ..conftest import SAMPLES

INVALID = sorted(p.name for p in (SAMPLES / "input").glob("invalid_*.json"))


def test_valid_sample_is_accepted(load_sample):
    task = parse_task(load_sample("input/valid_np101_verify.json"))
    assert task.agent == "tester"
    assert task.type == "verify_change"
    assert task.run_id == "run-0007" and task.task_id == "t-004"


def test_team4_constraints_are_accepted(load_sample):
    """Team 4's orchestrator sends exactly these constraints to every agent."""
    task = parse_task(load_sample("input/valid_np101_verify.json"))
    assert task.constraints.allowed_paths == ["app.py", "tests/"]
    assert task.constraints.no_new_dependencies is True
    assert task.constraints.max_iterations == 3


def test_valid_sample_round_trips(load_sample):
    raw = load_sample("input/valid_np101_verify.json")
    assert json.loads(parse_task(raw).model_dump_json()) == raw


@pytest.mark.parametrize("name", INVALID)
def test_invalid_samples_are_rejected(name, load_sample):
    with pytest.raises(EnvelopeRejected) as exc:
        parse_task(load_sample(f"input/{name}"))
    assert exc.value.code in {"invalid_envelope", "unsupported_version"}


def test_malformed_json_is_rejected():
    raw = (SAMPLES / "input" / "invalid_malformed.json.txt").read_text()
    with pytest.raises(EnvelopeRejected) as exc:
        parse_task(raw)
    assert exc.value.code == "invalid_json"
    assert exc.value.run_id is None  # never invent correlation IDs


def test_unsupported_version_has_its_own_code(load_sample):
    with pytest.raises(EnvelopeRejected) as exc:
        parse_task(load_sample("input/invalid_unsupported_version.json"))
    assert exc.value.code == "unsupported_version"
    assert exc.value.run_id == "run-0007"


def test_missing_correlation_id_is_not_invented(load_sample):
    with pytest.raises(EnvelopeRejected) as exc:
        parse_task(load_sample("input/invalid_missing_run_id.json"))
    assert exc.value.run_id is None
    assert exc.value.task_id == "t-004"


@pytest.mark.parametrize("raw", ["[]", '"text"', "42", "null"])
def test_non_object_json_is_rejected(raw):
    with pytest.raises(EnvelopeRejected):
        parse_task(raw)


def test_cli_validate_exit_codes(tmp_path, load_sample, capsys):
    good = tmp_path / "good.json"
    good.write_text(json.dumps(load_sample("input/valid_np101_verify.json")))
    assert cli_main(["validate", "--task", str(good)]) == 0
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(load_sample("input/invalid_wrong_agent.json")))
    assert cli_main(["validate", "--task", str(bad)]) == 2
    err = json.loads(capsys.readouterr().err)
    assert err["rejected"] is True and err["code"] == "invalid_envelope"


def test_empty_constraints_are_accepted_without_permissive_defaults(load_sample):
    """Team 4's contract.py makes every constraint optional for the Tester, so `{}` is valid.
    Nothing may be filled in with a permissive value: a missing constraint stays unset, and
    the pipeline applies the fail-closed rules in contract section 2."""
    raw = load_sample("input/valid_np101_verify.json")
    raw["constraints"] = {}
    task = parse_task(raw)
    assert task.constraints.allowed_paths is None
    assert task.constraints.no_new_dependencies is None
    assert task.constraints.max_iterations is None
    assert task.constraints.model_dump(exclude_none=True) == {}
