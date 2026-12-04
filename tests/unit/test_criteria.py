import pytest

from tester_agent.generation.criteria import clarification_questions, parse_all, parse_criterion


@pytest.mark.parametrize(
    "text, pattern",
    [
        ("THE SYSTEM SHALL return 404 for unknown payments.", "ubiquitous"),
        ("WHEN a refund exceeds the captured amount minus earlier refunds, THE SYSTEM SHALL return 422.", "event"),
        ("WHILE a payment is pending, THE SYSTEM SHALL reject captures with 409.", "state"),
        ("IF a refund amount is zero or negative, THEN THE SYSTEM SHALL reject it with 422.", "unwanted"),
        ("WHERE webhooks are enabled, THE SYSTEM SHALL send a signed event.", "optional"),
    ],
)
def test_ears_patterns_are_recognised(text, pattern):
    c = parse_criterion(1, text)
    assert c.pattern == pattern
    assert c.testable, c.problem


def test_condition_and_response_are_split():
    c = parse_criterion(2, "WHEN a refund exceeds the balance, THE SYSTEM SHALL return 422.")
    assert c.id == "AC2"
    assert c.condition == "a refund exceeds the balance"
    assert c.response == "return 422"


def test_money_limits_produce_boundary_values():
    c = parse_criterion(1, "WHEN a refund is over $500, THE SYSTEM SHALL require a second approver.")
    assert c.boundary_values == ["499.99", "500.00", "500.01"]
    assert "over" in c.comparators


@pytest.mark.parametrize(
    "text",
    [
        "Refunds should work.",  # not EARS
        "THE SYSTEM SHALL process refunds fast.",  # unmeasurable
        "WHEN a refund arrives, THE SYSTEM SHALL handle it appropriately.",  # unmeasurable
        "WHEN a refund arrives, THE SYSTEM SHALL be nice.",  # no observable outcome
    ],
)
def test_untestable_criteria_are_flagged(text):
    c = parse_criterion(1, text)
    assert not c.testable
    assert c.problem


def test_questions_only_for_untestable():
    crits = parse_all(["THE SYSTEM SHALL return 422 on bad input.", "THE SYSTEM SHALL be fast."])
    qs = clarification_questions(crits)
    assert len(qs) == 1 and qs[0].startswith("AC2")


def test_golden_ticket_envelopes_parse_and_are_testable():
    import json

    from tester_agent.contract import parse_task

    from ..conftest import ROOT

    for path in sorted((ROOT / "evaluation" / "golden").glob("*.task.json")):
        task = parse_task(json.loads(path.read_text()))
        crits = parse_all(list(task.inputs.task_spec.acceptance))
        assert all(c.testable for c in crits), (path.name, [c.problem for c in crits])
