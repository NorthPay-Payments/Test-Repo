from __future__ import annotations

from importlib import resources
from pathlib import Path
from time import perf_counter
from typing import Any

from tester_agent.config import TesterConfig
from tester_agent.contract.models import ResultEnvelope, TaskEnvelope
from tester_agent.contract.validation import parse_task, validate_result
from tester_agent.generation.criteria import clarification_questions, parse_all
from tester_agent.generation.generator import (
    PROMPT_VERSION,
    api_shape,
    build_prompt,
    criteria_by_test,
    generate_tests,
)
from tester_agent.guardrails.preflight import (
    commit_problem,
    load_approval_records,
    plan_approval_problem,
    protected_branch_problem,
)
from tester_agent.guardrails.scope import TEST_ROOTS, effective_write_roots
from tester_agent.llm.clients import NoRecording, ReplayLLM
from tester_agent.reporting import (
    CheckRecord,
    decide_verdict,
    error_code_for_verdict,
    status_for_verdict,
)
from tester_agent.security import secret_scan
from tester_agent.security.status import ERROR, FINDINGS, NOT_RUN, PASSED
from tester_agent.step_logger import StepLogger

_UNVERIFIED_COUNTS = (
    "Zero tests ran (executed: 0, passed: 0, failed: 0, flaky: 0). Test verification was not performed."
)
_SKIPPED_VERIFICATION = (
    f"{_UNVERIFIED_COUNTS} Pytest, Bandit and changed-line secret scanning did not run. "
    "Changed-line coverage was not measured."
)


class TesterAgent:
    __test__ = False  # This is an agent, not a pytest test class.

    def __init__(self, config: TesterConfig, approvals: list[Any] | None = None,
                 approved_dependencies: list[str] | None = None):
        """``approvals``: the approval records Team 4 passes in its trusted config
        (see adapter.py). When None, a standalone run reads ``config.approvals.file``.
        ``approved_dependencies``: packages generated tests may import (Team 4's config)."""
        self.config = config
        self._approvals = approvals
        self._approved_dependencies = [d for d in (approved_dependencies or []) if isinstance(d, str)]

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
        # Contract section 5: the Tester failing is a failed result with a code, never an
        # exception into Team 4's orchestrator (which would only record an agent error).
        if self.config.llm.provider not in ("mock", "replay"):
            message = f"LLM provider not implemented: {self.config.llm.provider} (use mock or replay)"
            logger.log_step("provider", "failed")
            return _result(task, start, "failed", message, "provider_unavailable", message)

        repo = self.config.repository.path
        stopped = _history_gate(task, start, logger, repo, self.config.repository.base_commit)
        if stopped is not None:
            return stopped

        # S1.2: generate tests from the criteria. Nothing is written into the workspace here.
        criteria = parse_all(task.inputs.task_spec.acceptance)
        try:
            client = ReplayLLM(self.config.llm.responses_dir, task.inputs.ticket_id, task.inputs.task_spec.id)
        except NoRecording:
            logger.log_step("generation", "not_run")
            return _result(
                task, start, "needs_clarification",
                "No tests could be generated for this task yet (no recorded model reply). "
                f"Gitleaks history scan passed. {_SKIPPED_VERIFICATION}",
                "inconclusive", "Verification checks are not implemented yet.",
            )
        write_roots = effective_write_roots(task.constraints.allowed_paths, TEST_ROOTS)
        template = _prompt_template(self.config.llm.prompt_template)
        api = {path: api_shape(source) for path, source in _source_files(repo).items()}

        # Git history does not cover every source input, such as ignored files. Screen
        # the exact paths and rendered API text that will be used to build the prompt.
        prompt_sources = {path: dict(enumerate([path, *shape.splitlines()], 1)) for path, shape in api.items()}
        screening = secret_scan.scan_lines(prompt_sources, allowlist=())
        if screening.get("status") == FINDINGS:
            logger.log_step("prompt_source_scan", FINDINGS)
            message = "A potential secret was detected in workspace-derived prompt input. Human review is required."
            return _result(task, start, "blocked_by_guardrail",
                           f"{message} Gitleaks history scan passed. {_SKIPPED_VERIFICATION}",
                           "prompt_source_secret_detected", message)
        if screening.get("status") != PASSED or screening.get("findings") != []:
            logger.log_step("prompt_source_scan", ERROR)
            message = "Workspace-derived prompt input could not be screened reliably."
            return _result(task, start, "failed",
                           f"{message} Gitleaks history scan passed. {_SKIPPED_VERIFICATION}",
                           "prompt_source_scan_failed", message)
        logger.log_step("prompt_source_scan", PASSED)

        def prompt_for(feedback: list[str]) -> str:
            return build_prompt(template, ticket_id=task.inputs.ticket_id, task_title=task.inputs.task_spec.title,
                                criteria=[(c.id, c.text) for c in criteria], api=api,
                                write_roots=write_roots, feedback=feedback)

        # Contract section 2: a missing constraint fails closed, so no max_iterations means
        # no repair attempts (one attempt), never a permissive default.
        max_iterations = task.constraints.max_iterations
        generated = generate_tests(
            client, prompt_for, repo=repo, write_roots=write_roots, criterion_ids=[c.id for c in criteria],
            max_iterations=0 if max_iterations is None else max_iterations,
            local_modules=_local_modules(repo), approved=frozenset(self._approved_dependencies),
        )
        if not generated.ok:
            logger.log_step("generation", "failed")
            summary = (f"Could not generate safe tests in {generated.attempts} attempt(s); "
                       f"prompt {PROMPT_VERSION}.")
            errors = [{"code": "test_generation_failed", "message": problem} for problem in generated.problems[:10]]
            return _result(task, start, "failed", summary, errors=errors, iterations=generated.attempts)
        logger.log_step("generation", "passed")
        tests = sum(len(criteria_by_test(f.content)) for f in generated.files)

        # Generation is not verification. Keep required checks explicit until the
        # runner, verified change scope and finding-to-defect integration can supply evidence.
        checks = [
            CheckRecord("pytest", "not_run", required=True, detail="S2.2 runner unavailable"),
            CheckRecord("static_analysis", "not_run", required=True, detail="verified changed lines unavailable"),
            CheckRecord(
                "secret_scan", NOT_RUN, required=True,
                detail="Gitleaks history scan passed; changed-line secret scanning did not run",
            ),
        ]
        verdict, reasons = decide_verdict(
            checks,
            defects=[],
            coverage=None,
            coverage_threshold=self.config.checks.coverage_threshold,
            flaky_count=0,
            untested_criteria=[],
        )
        message = "; ".join(reasons)
        code = error_code_for_verdict(verdict)
        logger.log_step("checks", "not_run")
        return _result(
            task, start, status_for_verdict(verdict),
            f"Generated {tests} test(s) in {len(generated.files)} file(s) covering "
            f"{', '.join(c.id for c in criteria)} (prompt {PROMPT_VERSION}); "
            f"running them is not implemented yet. {_UNVERIFIED_COUNTS} {message}.",
            errors=[{"code": code, "message": message}] if code else [],
            iterations=generated.attempts,
        )


def _history_gate(
    task: TaskEnvelope, start: float, logger: StepLogger, repo: Path, base_commit: str | None
) -> ResultEnvelope | None:
    if base_commit is None:
        outcome, status, code = NOT_RUN, "needs_clarification", "inconclusive"
        message = "Gitleaks history scan did not run: trusted base_commit is missing."
    else:
        scan = secret_scan.scan_git_history(repo, base_commit)
        if scan == {"status": PASSED, "findings": []}:
            logger.log_step("secret_history", PASSED)
            return None
        # History findings have no verified changed-line attribution here. Do not
        # forward their locations or evidence as defects against the current Builder.
        if scan.get("status") == FINDINGS:
            outcome, status, code = FINDINGS, "blocked_by_guardrail", "secret_history_detected"
            message = ("Gitleaks history scan detected a potential secret that could not be attributed to a "
                       "verified changed line. Human review is required.")
        elif scan.get("status") == NOT_RUN:
            outcome, status, code = NOT_RUN, "needs_clarification", "inconclusive"
            message = "Gitleaks history scan did not run: Git or Gitleaks is unavailable."
        else:
            outcome, status, code = ERROR, "failed", "secret_history_scan_failed"
            message = "Gitleaks history scan failed to return a trustworthy result."
    logger.log_step("secret_history", outcome)
    summary = f"{message} Prompt-source screening did not run. {_SKIPPED_VERIFICATION}"
    return _result(task, start, status, summary, code, message)


def _prompt_template(configured: Path) -> str:
    """The configured template, or the copy shipped in the package (pip installs)."""
    path = Path(configured)
    if path.is_file():
        return path.read_text(encoding="utf-8")
    return resources.files("tester_agent").joinpath(f"prompts/{PROMPT_VERSION}.md").read_text(encoding="utf-8")


def _source_files(repo: Path, limit: int = 20) -> dict[str, str]:
    """The project's own Python modules (not its tests), for the API shape in the prompt."""
    files = {}
    for path in sorted(Path(repo).glob("*.py"))[:limit]:
        try:
            files[path.name] = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
    return files


def _local_modules(repo: Path) -> frozenset[str]:
    """Module names generated tests may import: the project's top-level modules and the
    existing test helpers in tests/ (for example test_api's ApiTestCase)."""
    names = {p.stem for p in Path(repo).glob("*.py")}
    names |= {p.name for p in Path(repo).iterdir() if p.is_dir() and (p / "__init__.py").is_file()}
    names |= {p.stem for p in (Path(repo) / "tests").glob("*.py")} if (Path(repo) / "tests").is_dir() else set()
    return frozenset(names)


def _result(task: TaskEnvelope, start: float, status: str, summary: str, code: str = "",
            message: str = "", *, errors: list[dict] | None = None, iterations: int = 0) -> ResultEnvelope:
    return validate_result({
        "contract_version": "0.1",
        "run_id": task.run_id,
        "task_id": task.task_id,
        "agent": "tester",
        "status": status,
        "outputs": {"tests_run": 0, "defects": [], "summary": summary},
        "artifacts": [],
        "metrics": {"iterations": iterations, "tokens": 0, "seconds": perf_counter() - start},
        "errors": errors if errors is not None else [{"code": code, "message": message}],
    })
