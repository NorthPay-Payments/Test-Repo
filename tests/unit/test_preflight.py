"""S0.6: the recorded human plan approval (guardrails/preflight.py)."""

from tester_agent.guardrails.preflight import load_approval_records, plan_approval_problem

OK = {"gate": "PLAN_APPROVAL", "run_id": "run-7", "approved": True}


def test_matching_plan_approval_passes():
    assert plan_approval_problem([OK], "run-7") is None
    assert plan_approval_problem([{"gate": "PLAN_APPROVAL", "run_id": "run-1", "approved": True}, OK],
                                 "run-7") is None


def test_anything_else_fails_closed():
    for records in ([], [None], ["approved"], [{**OK, "approved": "true"}], [{**OK, "approved": 1}],
                    [{**OK, "run_id": "run-8"}], [{**OK, "gate": "MERGE_APPROVAL"}],
                    [{k: v for k, v in OK.items() if k != "gate"}]):
        assert "run-7" in plan_approval_problem(records, "run-7")


def test_unreadable_approvals_file_means_none(tmp_path):
    assert load_approval_records(tmp_path / "missing.json") == []
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert load_approval_records(bad) == []
    bad.write_text('{"run_id": "run-7"}', encoding="utf-8")  # an object, not a list
    assert load_approval_records(bad) == []
