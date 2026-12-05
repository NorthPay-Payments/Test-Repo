import json

from tester_agent.step_logger import StepLogger


def test_each_step_is_logged_with_run_id(tmp_path):
    log_file = tmp_path / "steps.jsonl"
    logger = StepLogger(log_file, "run-1", "t-1")

    logger.log_step("validation", "passed")
    logger.log_step("coverage", "not_run")

    entries = [
        json.loads(line)
        for line in log_file.read_text().splitlines()
    ]

    assert len(entries) == 2

    assert entries[0] == {
        "run_id": "run-1",
        "task_id": "t-1",
        "step": "validation",
        "outcome": "passed",
    }

    assert entries[1] == {
        "run_id": "run-1",
        "task_id": "t-1",
        "step": "coverage",
        "outcome": "not_run",
    }


def test_logger_preserves_existing_entries(tmp_path):
    log_file = tmp_path / "steps.jsonl"

    first = StepLogger(log_file, "run-1", "t-1")
    first.log_step("validation", "passed")

    second = StepLogger(log_file, "run-2", "t-2")
    second.log_step("validation", "failed")

    entries = [
        json.loads(line)
        for line in log_file.read_text().splitlines()
    ]

    assert len(entries) == 2
    assert entries[0]["run_id"] == "run-1"
    assert entries[1]["run_id"] == "run-2"