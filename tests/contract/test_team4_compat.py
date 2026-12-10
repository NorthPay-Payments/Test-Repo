"""Our samples against Team 4's own validators (pinned copy in team4_contract.py).

Our models are stricter than Team 4's, so everything we accept or send must also
pass their checks. If Team 4 changes contract.py, refresh the pinned copy and rerun.
"""

from __future__ import annotations

import pytest

from tester_agent.contract import CONTRACT_VERSION, parse_task, validate_result

from ..conftest import SAMPLES
from . import team4_contract as team4

OUTPUTS = sorted(p.name for p in (SAMPLES / "output").glob("*.json"))


@pytest.fixture
def task(load_sample):
    return load_sample("input/valid_np101_verify.json")


def test_pinned_copy_is_contract_v0_1():
    # Team 4 keeps one version per agent; the Tester's is the one we must match. On freeze day
    # they change it and we change ours in the same day (their docs/contract-freeze.md).
    assert team4.CONTRACT_VERSIONS["tester"] == CONTRACT_VERSION == "0.1"
    assert team4.OUTPUT_DEFAULTS["tester"].keys() == {"tests_run", "defects", "summary"}


def test_team4_accepts_our_valid_task(task):
    assert team4.validate_task(task)
    parse_task(task)  # and so do we


@pytest.mark.parametrize("name", OUTPUTS)
def test_team4_accepts_every_result_we_send(name, task, load_sample):
    result = load_sample(f"output/{name}")
    validate_result(result)  # ours first: stricter
    assert team4.validate_result(result, task)


def test_team4_routes_on_fields_we_fill(task, load_sample):
    """Kiefer's routing reads status and errors[0].code; both are in every non-success sample."""
    for name in OUTPUTS:
        result = load_sample(f"output/{name}")
        assert result["status"] in team4.ALLOWED_STATUSES
        if result["status"] != "succeeded":
            assert team4._non_empty_str(result["errors"][0]["code"])


def test_team4_rejects_what_we_reject_on_outputs(task, load_sample):
    """An extra outputs key (e.g. a verdict field) is refused by both sides."""
    result = load_sample("output/succeeded.json")
    result["outputs"]["verdict"] = "pass"
    with pytest.raises(team4.ContractError):
        team4.validate_result(result, task)
    with pytest.raises(ValueError):
        validate_result(result)
