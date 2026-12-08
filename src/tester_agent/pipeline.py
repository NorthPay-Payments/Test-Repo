from __future__ import annotations

from time import perf_counter
from typing import Any

from tester_agent.config import TesterConfig
from tester_agent.contract.models import ResultEnvelope, TaskEnvelope
from tester_agent.contract.validation import parse_task, validate_result
from tester_agent.generation.criteria import clarification_questions, parse_all
from tester_agent.guardrails.preflight import (
    commit_problem,
    load_approval_records,
    plan_approval_problem,
    protected_branch_problem,
)
from tester_agent.guardrails.scope import TEST_ROOTS, effective_write_roots
from tester_agent.llm.clients import MockLLM
from tester_agent.step_logger import StepLogger


class TesterAgent:
    __test__ = False  # This is an agent, not a pytest test class.

    def __init__(self, config: TesterConfig, approvals: list[Any] | None = None):
        """``approvals``: the approval records Team 4 passes in its trusted config
        (see adapter.py). When None, a standalone run reads ``config.approvals.file``."""
        self.config = config
        self._approvals = approvals

    def run(self, task: TaskEnvelope | dict | str | bytes) -> ResultEnvelope:
        start = perf_counter()

        if isinstance(task, TaskEnvelope):
            task = task.model_dump(exclude_none=True)

        task = parse_task(task)

        log_file = self.config.artifacts.root / task.run_id / task.task_id / "steps.jsonl"
        logger = StepLogger(log_file, task.run_id, task.task_id)
        logger.log_step("validation", "passed")

        records = self._approvals
        if records is None:
            records = load_approval_records(self.config.approvals.file)
        problem = plan_approval_problem(records, task.run_id)
        if problem:
            logger.log_step("approval", "blocked")
            return _result(
                task, start, "blocked_by_guardrail",
                "Stopped before running anything: no recorded human plan approval.",
                "approval_missing", problem,
            )
        logger.log_step("approval", "passed")

        # S2.1: never test a change aimed at a protected branch, test exactly the commit
        # Team 4 recorded, and have somewhere to write tests before doing any work.
        problem = protected_branch_problem(task.inputs.repo_ref.branch)
        if problem:
            logger.log_step("branch", "blocked")
            return _result(task, start, "blocked_by_guardrail", f"Stopped: {problem}",
                           "protected_branch", problem)
        problem = commit_problem(self.config.repository.path, self.config.repository.base_commit)
        if problem:
            logger.log_step("commit", "failed")
            return _result(task, start, "failed", f"Stopped: {problem}", "commit_mismatch", problem)
        if not effective_write_roots(task.constraints.allowed_paths, TEST_ROOTS):
            problem = ("allowed_paths gives the Tester nowhere to write tests: none of "
                       f"{task.constraints.allowed_paths} is inside {list(TEST_ROOTS)}.")
            logger.log_step("write_scope", "blocked")
            return _result(task, start, "blocked_by_guardrail", f"Stopped: {problem}",
                           "no_test_write_scope", problem)
        logger.log_step("preflight", "passed")

        questions = clarification_questions(parse_all(task.inputs.task_spec.acceptance))
        if questions:
            logger.log_step("testability", "needs_clarification")
            message = " ".join(questions)
            return _result(task, start, "needs_clarification", message, "untestable_criterion", message)

        # Guardrails come first: a missing approval blocks even with an unbuilt provider.
        if self.config.llm.provider != "mock":
            raise NotImplementedError(f"LLM provider not implemented: {self.config.llm.provider}")

        # Exercise the provider without claiming to generate or execute tests.
        MockLLM().generate("Walking skeleton provider probe")
        logger.log_step("checks", "not_run")

        return _result(
            task, start, "needs_clarification",
            "Walking skeleton: verification checks not implemented.",
            "inconclusive", "Verification checks are not implemented yet.",
        )


def _result(task: TaskEnvelope, start: float, status: str, summary: str,
            code: str, message: str) -> ResultEnvelope:
    return validate_result({
        "contract_version": "0.1",
        "run_id": task.run_id,
        "task_id": task.task_id,
        "agent": "tester",
        "status": status,
        "outputs": {"tests_run": 0, "defects": [], "summary": summary},
        "artifacts": [],
        "metrics": {"iterations": 0, "tokens": 0, "seconds": perf_counter() - start},
        "errors": [{"code": code, "message": message}],
    })
