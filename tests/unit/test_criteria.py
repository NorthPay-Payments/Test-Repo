import json
from pathlib import Path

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


def test_ubiquitous_money_limit_produces_boundaries():
    c = parse_criterion(1, "THE SYSTEM SHALL reject refunds over $500.")
    assert c.boundary_values == ["499.99", "500.00", "500.01"]
    assert "over" in c.comparators


@pytest.mark.parametrize(
    "text",
    [
        "Refunds should work.",  # not EARS
        "THE SYSTEM SHALL process refunds fast.",  # unmeasurable
        "WHEN a refund arrives, THE SYSTEM SHALL handle it appropriately.",  # unmeasurable
        "WHEN a refund arrives, THE SYSTEM SHALL be nice.",  # no observable outcome
        "THE SYSTEM SHALL respond quickly.",
        "WHEN a payment arrives, THE SYSTEM SHALL process it efficiently.",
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
    assert "observable" in qs[0].lower()


def test_multiple_untestable_criteria_each_get_a_question():
    crits = parse_all(["THE SYSTEM SHALL be fast.", "THE SYSTEM SHALL handle it."])
    questions = clarification_questions(crits)
    assert len(questions) == 2
    assert questions[0].startswith("AC1:") and questions[1].startswith("AC2:")
    assert all(c.problem for c in crits)


def test_measured_timing_is_testable_but_vague_security_is_not():
    measured = parse_criterion(1, "THE SYSTEM SHALL return results quickly within 2 seconds.")
    vague = parse_criterion(2, "THE SYSTEM SHALL handle refunds securely.")
    assert measured.testable
    assert not vague.testable and vague.problem


def test_golden_ticket_envelopes_parse_and_are_testable():
    import json

    from tester_agent.contract import parse_task

    from ..conftest import ROOT

    for path in sorted((ROOT / "evaluation" / "golden").glob("*.task.json")):
        task = parse_task(json.loads(path.read_text()))
        crits = parse_all(list(task.inputs.task_spec.acceptance))
        assert all(c.testable for c in crits), (path.name, [c.problem for c in crits])


def test_computed_limit_produces_cumulative_scenarios():
    rejected, accepted = parse_all([
        ("WHEN a refund exceeds the captured amount minus earlier refunds, "
         "THE SYSTEM SHALL return 422."),
        ("WHEN a refund is less than or equal to the captured amount "
         "minus earlier refunds, THE SYSTEM SHALL accept it."),
    ])

    assert {
        "captured": "100.00",
        "refunds": ["100.01"],
        "expected": ["rejected"],
    } in rejected.boundary_scenarios

    assert {
        "captured": "100.00",
        "refunds": ["60.00", "40.01"],
        "expected": ["accepted", "rejected"],
    } in rejected.boundary_scenarios

    assert {
        "captured": "100.00",
        "refunds": ["100.00"],
        "expected": ["accepted"],
    } in accepted.boundary_scenarios


def test_float_exposing_case_is_generated():
    c = parse_criterion(
        1,
        "WHEN a refund is less than or equal to the captured amount "
        "minus earlier refunds, THE SYSTEM SHALL accept it.",
    )

    assert {
        "captured": "0.30",
        "refunds": ["0.10", "0.10", "0.10"],
        "expected": ["accepted", "accepted", "accepted"],
    } in c.boundary_scenarios


@pytest.mark.parametrize("text", [
    "WHEN a refund is over $500, THE SYSTEM SHALL require a second approver.",
    "WHEN a payment is pending, THE SYSTEM SHALL return its status.",
    "THE SYSTEM SHALL return a payment balance.",
    "WHEN a refund exceeds the captured amount minus earlier refunds, THE SYSTEM SHALL log it.",
    ("WHEN a refund is less than or equal to the captured amount minus earlier refunds, "
     "THE SYSTEM SHALL not accept it."),
])
def test_unrelated_criteria_do_not_gain_refund_outcomes(text):
    assert parse_criterion(1, text).boundary_scenarios == []


@pytest.mark.parametrize("condition", [
    "refund amount exceeds 500 dollars",
    "refund amount exceeds USD 500.00",
    "refund amount exceeds 500.00 USD",
    "refund amount exceeds 500.00",
    "refund amount exceeds $500",
    "refund amount exceeds $ 500",
])
def test_money_limit_formats(condition):
    c = parse_criterion(1, f"WHEN {condition}, THE SYSTEM SHALL return 422.")
    assert c.boundary_values == ["499.99", "500.00", "500.01"]


@pytest.mark.parametrize("text", [
    "IF the response status is 422, THEN THE SYSTEM SHALL retry 3 times.",
    "WHEN payment retry count exceeds 3, THE SYSTEM SHALL return 409.",
    "WHEN refund retry count exceeds 3, THE SYSTEM SHALL return 422.",
    "WHEN refund amount exceeds $500.001, THE SYSTEM SHALL return 422.",
    "WHEN a refund is created, THE SYSTEM SHALL write an audit log entry with payment id, amount, actor, and timestamp.",
])
def test_unrelated_numbers_are_not_money_limits(text):
    assert parse_criterion(1, text).boundary_values == []


def test_golden_money_boundaries_and_precision():
    golden = Path(__file__).resolve().parents[2] / "evaluation" / "golden"
    tickets = {}
    for number in (101, 102, 103, 104):
        task = json.loads((golden / f"NP-{number}.task.json").read_text(encoding="utf-8"))
        tickets[number] = parse_all(task["inputs"]["task_spec"]["acceptance"])
    accepted = tickets[101][1]
    assert {"captured": "100.00", "refunds": ["60.00", "40.01"],
            "expected": ["accepted", "rejected"]} in tickets[101][0].boundary_scenarios
    assert {"captured": "100.00", "refunds": ["100.00"], "expected": ["accepted"]} in accepted.boundary_scenarios
    assert {"captured": "0.30", "refunds": ["0.10"] * 3, "expected": ["accepted"] * 3} in accepted.boundary_scenarios
    assert tickets[103][1].boundary_values == ["499.99", "500.00", "500.01"]
    assert all(not c.boundary_values and not c.boundary_scenarios for n in (102, 104) for c in tickets[n])


@pytest.mark.parametrize("condition", [
    "a refund exceeds the captured amount minus earlier refunds and the refund is under $50",
    "a refund does not exceed the captured amount minus earlier refunds",
    "a refund is less than or equal to the captured amount minus earlier refunds and is over $500",
])
def test_compound_and_negated_refund_conditions_do_not_invent_scenarios(condition):
    c = parse_criterion(1, f"WHEN {condition}, THE SYSTEM SHALL return 422.")
    assert c.boundary_scenarios == []


def test_cumulative_refund_requires_supporting_acceptance_rule():
    c = parse_criterion(1, "WHEN a refund exceeds the captured amount minus earlier refunds, THE SYSTEM SHALL return 422.")
    assert {"captured": "100.00", "refunds": ["100.01"], "expected": ["rejected"]} in c.boundary_scenarios
    assert all(len(s["refunds"]) == 1 for s in c.boundary_scenarios)


def test_compatible_refund_audit_rule_preserves_scenarios():
    criteria = parse_all([
        "WHEN a refund exceeds the captured amount minus earlier refunds, THE SYSTEM SHALL return 422.",
        "WHEN a refund is less than or equal to the captured amount minus earlier refunds, THE SYSTEM SHALL accept it.",
        "WHEN a refund is created, THE SYSTEM SHALL write an audit log entry with payment id, amount, actor, and timestamp.",
    ])
    assert {"captured": "100.00", "refunds": ["60.00", "40.01"],
            "expected": ["accepted", "rejected"]} in criteria[0].boundary_scenarios
    assert {"captured": "0.30", "refunds": ["0.10"] * 3,
            "expected": ["accepted"] * 3} in criteria[1].boundary_scenarios


def test_conflicting_refund_criteria_do_not_produce_assumed_scenarios():
    criteria = parse_all([
        "WHEN a refund exceeds the captured amount minus earlier refunds, THE SYSTEM SHALL return 422.",
        "WHEN a refund is less than or equal to the captured amount minus earlier refunds, THE SYSTEM SHALL accept it.",
        "WHEN a refund is over $50, THE SYSTEM SHALL reject it.",
    ])
    assert all(not c.boundary_scenarios for c in criteria)


# --- Scenarios come from a rule's parts, not from exact NP-101 sentences (PR #16 review) ------

# Team 1's real Planner output for NP-101 (Govern-Repo fixtures/planner/plans/NP-101.json).
REAL_PLANNER_NP101 = [
    ("WHEN POST /payments/{id}/refunds is called with an amount <= the refundable balance, "
    "THE SYSTEM SHALL create the refund and return 201 with refund_id and remaining_refundable"),
    ("IF the refund amount exceeds captured_amount minus earlier refunds, "
    "THEN THE SYSTEM SHALL return 422 and create no refund"),
    ('WHEN the refund amount equals the refundable balance exactly, '
    'THE SYSTEM SHALL accept it and set payment status to "refunded"'),
    "IF the payment is not captured, THEN THE SYSTEM SHALL return 409",
    "IF the payment id does not exist, THEN THE SYSTEM SHALL return 404",
]
AT_LIMIT = {"captured": "100.00", "refunds": ["100.00"], "expected": ["accepted"]}
OVER_LIMIT = {"captured": "100.00", "refunds": ["100.01"], "expected": ["rejected"]}
CUMULATIVE = {"captured": "100.00", "refunds": ["60.00", "40.01"], "expected": ["accepted", "rejected"]}
PRECISION = {"captured": "0.30", "refunds": ["0.10"] * 3, "expected": ["accepted"] * 3}


def test_real_planner_wording_produces_scenarios():
    within, above, exact, not_captured, missing = parse_all(REAL_PLANNER_NP101)
    assert all(c.testable for c in (within, above, exact, not_captured, missing))
    assert AT_LIMIT in within.boundary_scenarios and PRECISION in within.boundary_scenarios
    assert OVER_LIMIT in above.boundary_scenarios and CUMULATIVE in above.boundary_scenarios
    assert AT_LIMIT in exact.boundary_scenarios and PRECISION in exact.boundary_scenarios
    assert not_captured.boundary_scenarios == [] and missing.boundary_scenarios == []


@pytest.mark.parametrize("comparison", [
    "exceeds", "is greater than", "is larger than", "is more than", "is over", ">",
])
@pytest.mark.parametrize("limit", [
    "the captured amount minus earlier refunds", "captured_amount minus previous refunds",
    "the refundable balance", "the remaining refundable amount",
])
def test_any_wording_of_an_over_limit_rule(comparison, limit):
    over, _ = parse_all([
        f"IF a refund {comparison} {limit}, THEN THE SYSTEM SHALL return 422",
        f"WHEN a refund is at most {limit}, THE SYSTEM SHALL accept it",
    ])
    assert OVER_LIMIT in over.boundary_scenarios and CUMULATIVE in over.boundary_scenarios


@pytest.mark.parametrize("comparison", ["is less than or equal to", "is at most", "<=", "equals"])
def test_any_wording_of_a_within_limit_rule(comparison):
    c = parse_criterion(1, f"WHEN the refund amount {comparison} the refundable balance, THE SYSTEM SHALL accept it")
    assert AT_LIMIT in c.boundary_scenarios and PRECISION in c.boundary_scenarios


def test_contradictory_refund_rules_produce_no_assumed_scenarios():
    criteria = parse_all([
        "WHEN a refund exceeds the refundable balance, THE SYSTEM SHALL return 422",
        "WHEN a refund exceeds the refundable balance, THE SYSTEM SHALL accept it",
    ])
    assert all(not c.boundary_scenarios for c in criteria)


@pytest.mark.parametrize("response", [
    "return 422 unless an admin approves it",
    "return 422 except for test merchants",
    "accept it only if a supervisor approves",
    "return 200 with an error message",
])
def test_qualified_outcomes_produce_no_scenarios(response):
    c = parse_criterion(1, f"WHEN a refund exceeds the refundable balance, THE SYSTEM SHALL {response}")
    assert c.testable and c.boundary_scenarios == []


@pytest.mark.parametrize("condition", [
    "a refund amount is zero or negative",
    "the refund amount is negative or zero",
    "the refund amount is less than or equal to zero",
    "the refund amount is at most 0",
    "the refund amount <= 0",
])
def test_zero_limit_produces_boundary_values(condition):
    c = parse_criterion(1, f"IF {condition}, THEN THE SYSTEM SHALL reject it with 422.")
    assert c.boundary_values == ["-0.01", "0.00", "0.01"]


@pytest.mark.parametrize("text", [
    "WHEN the refund count is zero, THE SYSTEM SHALL return 404.",
    "WHEN a refund amount is 0.50 or less, THE SYSTEM SHALL charge no fee.",
    "IF the refund amount <= 0.50, THEN THE SYSTEM SHALL charge no fee.",
])
def test_other_zeros_are_not_a_zero_limit(text):
    assert "-0.01" not in parse_criterion(1, text).boundary_values


def test_zero_limit_does_not_clear_computed_scenarios():
    """Golden NP-101: the "zero or negative" rule cannot change positive refund scenarios."""
    over, within, zero = parse_all([
        "WHEN a refund exceeds the captured amount minus earlier refunds, THE SYSTEM SHALL return 422.",
        ("WHEN a refund is less than or equal to the captured amount minus earlier refunds, "
        "THE SYSTEM SHALL accept it and return the remaining refundable balance."),
        "IF a refund amount is zero or negative, THEN THE SYSTEM SHALL reject it with 422.",
    ])
    assert zero.boundary_values == ["-0.01", "0.00", "0.01"]
    assert CUMULATIVE in over.boundary_scenarios and AT_LIMIT in within.boundary_scenarios


# --- Pinned by mutation testing (cosmic-ray run on PR #16: these behaviours had no test) -----

@pytest.mark.parametrize("text", [
    "WHEN a refund is less than or equal to the refundable balance, THE SYSTEM SHALL reject it with 422",
    "WHEN a refund exceeds the refundable balance, THE SYSTEM SHALL accept it",
])
def test_precision_case_only_for_rules_that_accept_within_the_limit(text):
    assert PRECISION not in parse_criterion(1, text).boundary_scenarios


def test_cumulative_case_needs_a_rule_that_accepts():
    over, _ = parse_all([
        "WHEN a refund exceeds the refundable balance, THE SYSTEM SHALL return 422",
        "WHEN a refund is less than or equal to the refundable balance, THE SYSTEM SHALL reject it",
    ])
    assert CUMULATIVE not in over.boundary_scenarios


@pytest.mark.parametrize("condition", [
    "a refund exceeds the refundable balance without approval",
    "a refund never exceeds the refundable balance",
])
def test_negation_next_to_a_valid_comparison_gives_no_scenario(condition):
    assert parse_criterion(1, f"WHEN {condition}, THE SYSTEM SHALL return 422").boundary_scenarios == []


def test_money_limit_after_an_unrelated_number_is_still_found():
    c = parse_criterion(1, "WHEN the retry count exceeds 3 and the refund amount is over $500, THE SYSTEM SHALL return 422.")
    assert c.boundary_values == ["499.99", "500.00", "500.01"]


def test_computed_limit_without_a_refund_subject_gives_no_scenario():
    c = parse_criterion(1, "WHEN the fee exceeds the refundable balance, THE SYSTEM SHALL return 422")
    assert c.boundary_scenarios == []


@pytest.mark.parametrize("text, word", [
    ("THE SYSTEM SHALL process refunds fast.", "fast"),
    ("WHEN a refund arrives, THE SYSTEM SHALL handle it APPROPRIATELY.", "appropriately"),
    ("THE SYSTEM SHALL respond Quickly.", "quickly"),
])
def test_question_names_the_vague_word(text, word):
    questions = clarification_questions(parse_all([text]))
    assert len(questions) == 1 and f"('{word}')" in questions[0]


def test_measured_timing_is_not_called_vague():
    assert parse_criterion(1, "THE SYSTEM SHALL respond quickly within 2 seconds.").testable


@pytest.mark.parametrize("text, pattern", [
    ("WHEN a refund exceeds the refundable balance THE SYSTEM SHALL return 422", "event"),
    ("WHILE a payment is pending THE SYSTEM SHALL reject captures with 409", "state"),
    ("IF a refund amount is zero or negative THEN THE SYSTEM SHALL reject it with 422", "unwanted"),
    ("WHERE webhooks are enabled THE SYSTEM SHALL send a signed event", "optional"),
])
def test_the_comma_before_the_main_clause_is_optional(text, pattern):
    keyword = " THEN THE SYSTEM" if pattern == "unwanted" else " THE SYSTEM"
    with_comma = text.replace(keyword, "," + keyword, 1)
    a, b = parse_criterion(1, text), parse_criterion(1, with_comma)
    assert a.pattern == pattern and a.testable
    assert (a.condition, a.response) == (b.condition, b.response)
    assert not a.condition.endswith((",", " "))


def test_team4_sample_criterion_is_testable_with_scenarios():
    """Team 4's check_real_tester.py sends this criterion, with no comma."""
    c = parse_criterion(1, "WHEN a refund exceeds the refundable balance THE SYSTEM SHALL return 422")
    assert c.testable and OVER_LIMIT in c.boundary_scenarios


@pytest.mark.parametrize("text", [
    "IF the payment is not captured, THEN THE SYSTEM SHALL return 409",
    "IF the payment is not captured THEN THE SYSTEM SHALL return 409",
    "IF the payment is not captured, THE SYSTEM SHALL return 409",
    "IF the payment is not captured THE SYSTEM SHALL return 409",
    "IF the payment is not captured, then, THE SYSTEM SHALL return 409",
    "IF the payment is not captured then, THE SYSTEM SHALL return 409",
])
def test_if_rules_parse_with_or_without_then_and_comma(text):
    c = parse_criterion(1, text)
    assert c.pattern == "unwanted" and c.testable
    assert (c.condition, c.response) == ("the payment is not captured", "return 409")


def test_a_then_inside_the_condition_is_kept():
    c = parse_criterion(1, "IF a refund is retried and then cancelled, THEN THE SYSTEM SHALL return 409")
    assert c.condition == "a refund is retried and then cancelled" and c.response == "return 409"


@pytest.mark.parametrize("text", [
    "WHEN a payment is capturedTHE SYSTEM SHALL return 200",
    "IF the payment is not captured, THENTHE SYSTEM SHALL return 409",
])
def test_keywords_glued_to_other_words_are_not_ears(text):
    assert parse_criterion(1, text).pattern == "unknown"


def test_then_followed_by_a_comma_keeps_the_refund_scenario():
    c = parse_criterion(1, "IF a refund exceeds the refundable balance, then, THE SYSTEM SHALL return 422")
    assert c.condition == "a refund exceeds the refundable balance"
    assert OVER_LIMIT in c.boundary_scenarios
