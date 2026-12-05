from __future__ import annotations

from time import perf_counter

from tester_agent.config import TesterConfig
from tester_agent.contract.models import ResultEnvelope, TaskEnvelope
from tester_agent.contract.validation import parse_task, validate_result
from tester_agent.generation.criteria import clarification_questions, parse_all
from tester_agent.llm.clients import MockLLM
from tester_agent.step_logger import StepLogger


class TesterAgent:
    __test__ = False  # This is an agent, not a pytest test class.

    def __init__(self, config: TesterConfig):
        self.config = config

    def run(self, task: TaskEnvelope | dict | str | bytes) -> ResultEnvelope:
        start = perf_counter()

        if isinstance(task, TaskEnvelope):
            task = task.model_dump(exclude_none=True)

        task = parse_task(task)
        questions = clarification_questions(parse_all(task.inputs.task_spec.acceptance))
        if questions:
            log_file = self.config.artifacts.root / task.run_id / task.task_id / "steps.jsonl"
            logger = StepLogger(log_file, task.run_id, task.task_id)
            logger.log_step("validation", "passed")
            logger.log_step("testability", "needs_clarification")
            message = " ".join(questions)
            return validate_result({
                "contract_version": "0.1",
                "run_id": task.run_id,
                "task_id": task.task_id,
                "agent": "tester",
                "status": "needs_clarification",
                "outputs": {"tests_run": 0, "defects": [], "summary": message},
                "artifacts": [],
                "metrics": {"iterations": 0, "tokens": 0, "seconds": perf_counter() - start},
                "errors": [{"code": "untestable_criterion", "message": message}],
            })
        if self.config.llm.provider != "mock":
            raise NotImplementedError(f"LLM provider not implemented: {self.config.llm.provider}")

        log_file = self.config.artifacts.root / task.run_id / task.task_id / "steps.jsonl"
        logger = StepLogger(log_file, task.run_id, task.task_id)
        logger.log_step("validation", "passed")
        # Exercise the provider without claiming to generate or execute tests.
        MockLLM().generate("Walking skeleton provider probe")
        logger.log_step("checks", "not_run")

        result = {
            "contract_version": "0.1",
            "run_id": task.run_id,
            "task_id": task.task_id,
            "agent": "tester",
            "status": "needs_clarification",
            "outputs": {
                "tests_run": 0,
                "defects": [],
                "summary": "Walking skeleton: verification checks not implemented.",
            },
            "artifacts": [],
            "metrics": {
                "iterations": 0,
                "tokens": 0,
                "seconds": perf_counter() - start,
            },
            "errors": [
                {
                    "code": "inconclusive",
                    "message": "Verification checks are not implemented yet.",
                }
            ],
        }

        return validate_result(result)
