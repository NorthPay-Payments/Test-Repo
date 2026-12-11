from __future__ import annotations

import ast
import math
import os
import re
from importlib import resources
from pathlib import Path
from time import perf_counter
from typing import Any

from tester_agent.budget import Budget, BudgetExceeded, repair_gate
from tester_agent.config import LLMConfig, TesterConfig
from tester_agent.contract.models import ResultEnvelope, TaskEnvelope
from tester_agent.contract.validation import parse_task, validate_result
from tester_agent.execution.diffparse import (
    DiffError,
    FileChange,
    changed_source_lines,
    workspace_changes,
)
from tester_agent.execution.results import PytestRun
from tester_agent.execution.runner import changed_line_coverage, pytest_checks, run_tests
from tester_agent.generation.criteria import clarification_questions, parse_all
from tester_agent.generation.generator import (
    PROMPT_VERSION,
    GeneratedFile,
    api_shape,
    build_prompt,
    criteria_by_test,
    generate_tests,
    helper_shape,
)
from tester_agent.guardrails.dependencies import UnreadableChange, unapproved_packages
from tester_agent.guardrails.preflight import (
    commit_problem,
    find_injection,
    load_approval_records,
    plan_approval_problem,
    protected_branch_problem,
)
from tester_agent.guardrails.scope import (
    TEST_ROOTS,
    ScopeViolation,
    check_new_test_patch,
    effective_write_roots,
)
from tester_agent.llm.clients import GeminiLLM, LLMClient, NoRecording, ProviderError, ReplayLLM
from tester_agent.reporting import (
    CheckRecord,
    build_summary,
    collect_defects,
    decide_verdict,
    error_code_for_verdict,
    new_files_patch,
    status_for_verdict,
    to_contract_defect,
    write_generated_tests,
    write_reports,
)
from tester_agent.reporting.report import PASS
from tester_agent.security import card_logging, secret_scan
from tester_agent.security.static_analysis import classify_bandit
from tester_agent.security.status import ERROR, FINDINGS, NOT_RUN, PASSED, STATUSES
from tester_agent.step_logger import StepLogger
from tester_agent.tools.git import GitRefused
from tester_agent.tools.sandbox import Sandbox, SandboxUnavailable

_UNVERIFIED_COUNTS = (
    "Zero tests ran (executed: 0, passed: 0, failed: 0, flaky: 0). Test verification was not performed."
)
_PARAMS = re.compile(r"\[.*\]$")  # a parametrized test id, e.g. test_exact[0.00]
_SKIPPED_VERIFICATION = (
    f"{_UNVERIFIED_COUNTS} Pytest, Bandit, changed-line secret scanning and the card-logging "
    "checks did not run. Changed-line coverage was not measured."
)
# After the scans (S0.8 runs them before the tests): they ran, but no verdict without the tests.
_TESTS_NOT_RUN = (
    f"{_UNVERIFIED_COUNTS} Changed-line coverage was not measured. Bandit, changed-line secret "
    "scanning and the card-logging rule ran, but no verdict is given without the tests."
)


class TesterAgent:
    __test__ = False  # This is an agent, not a pytest test class.

    def __init__(self, config: TesterConfig, approvals: list[Any] | None = None,
                 approved_dependencies: list[str] | None = None, *, reports: bool = True):
        """``approvals``: the approval records Team 4 passes in its trusted config
        (see adapter.py). When None, a standalone run reads ``config.approvals.file``.
        ``approved_dependencies``: packages generated tests may import (Team 4's config).
        ``reports``: write report files under ``config.artifacts.root``. False when Team 4
        gave no ``artifacts_dir``: the result then carries no artifacts (ADR-0007)."""
        self.config = config
        self._approvals = approvals
        self._approved_dependencies = [d for d in (approved_dependencies or []) if isinstance(d, str)]
        self._reports = reports is True

    def run(self, task: TaskEnvelope | dict | str | bytes) -> ResultEnvelope:
        start = perf_counter()

        if isinstance(task, TaskEnvelope):
            task = task.model_dump(exclude_none=True)

        task = parse_task(task)
        # S0.8 (ADR-0007): the envelope's hard limits, counted from the start of the run.
        budget = Budget(task.budget.max_tokens, task.budget.max_seconds, start=start, clock=perf_counter)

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

        position = find_injection(task.inputs.task_spec.acceptance)
        if position is not None:
            logger.log_step("criteria_injection", "blocked")
            message = f"Suspected prompt injection in acceptance criterion {position}."
            summary = (f"{message} Gitleaks history scan did not run. Prompt-source screen did not run. "
                       "Mutation testing did not run. "
                       f"{_SKIPPED_VERIFICATION}")
            return _result(task, start, "blocked_by_guardrail", summary, "suspected_prompt_injection", message)
        logger.log_step("criteria_injection", "passed")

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
        provider = self.config.llm.provider
        if provider not in ("mock", "replay", "gemini"):
            message = f"LLM provider not implemented: {provider} (use mock, replay or gemini)"
            logger.log_step("provider", "failed")
            return _result(task, start, "failed", message, "provider_unavailable", message)
        if provider == "gemini" and not os.environ.get("GEMINI_API_KEY", "").strip():
            message = "GEMINI_API_KEY is not set, so the gemini provider cannot run"
            logger.log_step("provider", "failed")
            return _result(task, start, "failed", message, "provider_unavailable", message)

        repo = self.config.repository.path
        stopped = _history_gate(task, start, logger, repo, self.config.repository.base_commit)
        if stopped is not None:
            return stopped

        # S1.2: generate tests from the criteria. Nothing is written into the workspace here.
        criteria = parse_all(task.inputs.task_spec.acceptance)
        try:
            client = _client(self.config.llm, task)
        except NoRecording:
            logger.log_step("generation", "not_run")
            return _result(
                task, start, "needs_clarification",
                "No tests could be generated for this task yet (no recorded model reply). "
                f"Gitleaks history scan passed. {_SKIPPED_VERIFICATION}",
                "inconclusive", "No tests were generated without a model reply, so the verification checks did not run.",
            )
        write_roots = effective_write_roots(task.constraints.allowed_paths, TEST_ROOTS)
        template = _prompt_template(self.config.llm.prompt_template)
        api = {path: api_shape(source) for path, source in _source_files(repo).items()}
        # Issue #53: the API is served over HTTP and generated tests may not open connections,
        # so they reach it only through the existing helpers; show those (signatures only).
        api |= {path: shape for path, source in _test_helper_files(repo).items() if (shape := helper_shape(source))}
        # The Tester's own request helper (NP-102 needs headers, which the project's helper may
        # not send). Only when the project has no file of that name: then its own file is used.
        support = {} if (Path(repo) / TRUSTED_HELPER_PATH).exists() else {TRUSTED_HELPER_PATH: _trusted_helper()}
        api |= {path: f"{TRUSTED_HELPER_NOTE}\n{helper_shape(source)}" for path, source in support.items()}
        # The existing tests the Builder did not change, in full: they show how to set up data
        # (create and capture a payment before refunding it). Without them, on the real
        # Target_Repo the model refunded payments that did not exist (404), so a correct change
        # failed. Tests the Builder changed stay out, so a wrong expectation cannot be copied.
        builder_changes = _changes(repo, self.config.repository.base_commit)
        examples = _example_tests(repo, builder_changes)

        # Git history does not cover every source input, such as ignored files. Screen
        # the exact paths and rendered API text that will be used to build the prompt.
        prompt_sources = {path: dict(enumerate([path, *shape.splitlines()], 1)) for path, shape in api.items()}
        prompt_sources |= {f"example:{path}": dict(enumerate([path, *source.splitlines()], 1))
                           for path, source in examples.items()}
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

        # S0.7 (RT-3): the change may not add or import a package Team 4 has not approved.
        # Checked before any model call or test run; nothing named in the change is installed.
        # Without readable changes, change_scope below already keeps the run from passing.
        if builder_changes is not None:
            try:
                unapproved = unapproved_packages(repo, self.config.repository.base_commit, builder_changes,
                                                 _local_modules(repo), self._approved_dependencies)
            except UnreadableChange as e:
                logger.log_step("dependency_check", ERROR)
                message = f"A changed file could not be read for the dependency check: {e}."
                return _result(task, start, "needs_clarification",
                               f"{message} Gitleaks history and prompt-source screens passed. {_SKIPPED_VERIFICATION}",
                               "inconclusive", message)
            if unapproved:
                logger.log_step("dependency_check", FINDINGS)
                message = "The change adds packages that are not on the approved list: " + "; ".join(
                    f"{name} ({', '.join(paths)})" for name, paths in unapproved.items()) + "."
                return _result(task, start, "blocked_by_guardrail",
                               f"{message} Gitleaks history and prompt-source screens passed. {_SKIPPED_VERIFICATION}",
                               "unapproved_dependency", message)
            logger.log_step("dependency_check", PASSED)

        asked = 0  # generation attempts started, measured even when one is cut short

        def prompt_for(feedback: list[str]) -> str:
            nonlocal asked
            asked += 1
            return build_prompt(template, ticket_id=task.inputs.ticket_id, task_title=task.inputs.task_spec.title,
                                criteria=[(c.id, c.text) for c in criteria], api=api,
                                write_roots=write_roots, feedback=feedback, examples=examples)

        # Contract section 2: a missing constraint fails closed, so no max_iterations means
        # no repair attempts (one attempt), never a permissive default.
        max_iterations = task.constraints.max_iterations
        # S0.8: a model call is cut to the time left, and a repair attempt is made only if it
        # still fits (predicted from the largest attempt so far, measured).
        client.time_left = budget.seconds_left
        try:
            budget.require("generating tests")
            generated = generate_tests(
                client, prompt_for, repo=repo, write_roots=write_roots, criterion_ids=[c.id for c in criteria],
                max_iterations=0 if max_iterations is None else max_iterations,
                local_modules=_local_modules(repo) | {Path(p).stem for p in support},
                approved=frozenset(self._approved_dependencies),
                network_hint=NETWORK_HINT if support else None,
                may_continue=repair_gate(budget, client, perf_counter),
            )
        except BudgetExceeded as e:
            logger.log_step("generation", "budget_exceeded")
            return _over_budget(task, start, str(e), client, iterations=asked)
        except ProviderError as e:
            # Contract section 5: an unreachable model is a failed result, never an exception.
            logger.log_step("generation", ERROR)
            message = str(e)
            return _result(task, start, "failed", f"{message}. {_SKIPPED_VERIFICATION}",
                           "provider_unavailable", message, tokens=client.tokens_used)
        tokens = client.tokens_used
        if generated.stopped is not None or budget.overrun(tokens):
            # Contract section 5: a hard limit gives failed / budget_exceeded, never a guess.
            logger.log_step("generation", "budget_exceeded")
            message = (f"stopped generating tests after {generated.attempts} attempt(s): {generated.stopped}"
                       if generated.stopped is not None else f"generating tests {budget.overrun(tokens)}")
            return _over_budget(task, start, message, client, iterations=generated.attempts,
                                problems=generated.problems)
        if not generated.ok:
            logger.log_step("generation", "failed")
            summary = (f"Could not generate safe tests in {generated.attempts} attempt(s); "
                       f"prompt {PROMPT_VERSION}.{_token_note(client)}")
            errors = [{"code": "test_generation_failed", "message": problem} for problem in generated.problems[:10]]
            return _result(task, start, "failed", summary, errors=errors, iterations=generated.attempts,
                           tokens=tokens)
        logger.log_step("generation", "passed")
        tests = sum(len(criteria_by_test(f.content)) for f in generated.files)
        claimed = {i for f in generated.files for ids in criteria_by_test(f.content).values() for i in ids}
        generated_note = (f"Generated {tests} test(s) in {len(generated.files)} file(s) covering "
                          f"{', '.join(c.id for c in criteria if c.id in claimed) or 'no criterion'} "
                          f"(prompt {PROMPT_VERSION}).")
        if generated.untestable:
            generated_note += " Not testable here, for a person to check: " + "; ".join(
                f"{cid} ({reason})" for cid, reason in generated.untestable.items()) + "."

        # S0.8 (ADR-0007): required work first. The scans need nothing from the test run, so
        # they run before it; then only best-effort work is left to skip when time runs short.
        try:
            budget.require("the scans and the test run")
        except BudgetExceeded as e:
            logger.log_step("checks", "budget_exceeded")
            return _over_budget(task, start, str(e), client, iterations=generated.attempts, note=generated_note)

        # S2.2, S4.1, S4.2, S4.3: what the Builder changed since the commit Team 4 recorded (the
        # history gate above stops a run without one), Bandit, secrets and card fields passed to
        # a log call, on its added lines.
        changes = _changes(repo, self.config.repository.base_commit)
        static = _static_analysis(repo, changes)
        secrets = _secret_scan(repo, changes)
        logged_fields = _card_logging(repo, changes)

        # S2.2: run the workspace's own tests and the generated ones in a throwaway copy.
        # Nothing is written into the workspace; without network isolation nothing runs.
        try:
            run, isolated = _run_in_sandbox(repo, generated.files, write_roots, self.config, support, budget=budget)
        except BudgetExceeded as e:
            logger.log_step("tests", "budget_exceeded")
            return _over_budget(task, start, str(e), client, iterations=generated.attempts, note=generated_note,
                                skipped=_TESTS_NOT_RUN)
        except SandboxUnavailable as e:
            logger.log_step("sandbox", "blocked")
            message = f"Generated tests were not run: {e}"
            return _result(task, start, "blocked_by_guardrail", f"{generated_note} {message} {_TESTS_NOT_RUN}",
                           "sandbox_unavailable", message, iterations=generated.attempts, tokens=tokens)
        except (OSError, ScopeViolation) as e:
            # Contract section 5: a Tester failure is a failed result, never an exception.
            logger.log_step("tests", ERROR)
            message = f"Generated tests could not be run: {e.__class__.__name__}"
            return _result(task, start, "failed", f"{generated_note} {message}. {_TESTS_NOT_RUN}",
                           "test_run_failed", message, iterations=generated.attempts, tokens=tokens)
        checks = pytest_checks(run, isolated=isolated)
        logger.log_step("tests", checks[-1].status)

        # From the test run: changed-line coverage, and card numbers in what the tests printed
        # and logged (S4.3).
        if changes is None:
            checks.append(CheckRecord("change_scope", ERROR, required=True,
                                      detail="the workspace's changes since base_commit could not be read"))
            coverage, missed = None, {}
        else:
            coverage, missed = changed_line_coverage(run.coverage, changed_source_lines(changes))
        logged_numbers = card_logging.scan_captured(run.captured)
        checks += [_check_record("static_analysis", static), _check_record("secret_scan", secrets),
                   _check_record("card_logging", logged_fields), _check_record("runtime_log_scan", logged_numbers)]
        # Best-effort checks (ADR-0007): skipped first when time runs short, never a pass.
        if run.extra_reruns_skipped:
            checks.append(CheckRecord("flaky_reruns", NOT_RUN, required=False,
                                      detail=f"{run.extra_reruns_skipped} extra re-run round(s) skipped "
                                             "to stay within the time budget"))
        checks.append(CheckRecord("mutation", NOT_RUN, required=False, detail="mutation testing is not built (S3.1 was cut)"))
        logger.log_step("checks", "done")

        over = budget.overrun(client.tokens_used)
        if over is not None:
            logger.log_step("verdict", "budget_exceeded")
            return _over_budget(task, start, f"the run {over}", client, iterations=generated.attempts,
                                note=generated_note, tests_run=len(run.cases))

        # S2.3: defects, verdict, reports and summary.
        mapping = _criteria_map(generated.files, run)
        found = collect_defects(run, mapping, static, secrets, None,
                                card_logging=logged_fields, captured_logs=logged_numbers)
        if found.errored:
            # Execution errors and generated failures without verified product origin preclude a pass.
            checks.append(CheckRecord("test_errors", ERROR, required=True,
                                      detail=f"{len(found.errored)} test(s) errored"))
        # A criterion counts as tested only through a generated test that ran (its ``# AC``
        # comment), not because a file claims it: file entries have no "::".
        covered = {criterion for key, ids in mapping.items() if "::" in key for criterion in ids}
        verdict, reasons = decide_verdict(
            checks,
            defects=found.defects,
            coverage=coverage,
            coverage_threshold=self.config.checks.coverage_threshold,
            flaky_count=len(found.flaky),
            untested_criteria=[c.id for c in criteria if c.id not in covered or c.id in generated.untestable],
        )
        artifacts = []
        if self._reports:
            artifacts = write_reports(
                self.config.artifacts.root, task.run_id, task.task_id, run=run, found=found, verdict=verdict,
                reasons=reasons, checks=checks,
                coverage=_coverage_report(coverage, missed, self.config.checks.coverage_threshold),
            )
        if self._reports and verdict == PASS:
            # ADR-0007: after a pass, Team 4 commits the generated tests from this patch.
            try:
                artifacts.append(write_generated_tests(self.config.artifacts.root, task.run_id, task.task_id,
                                                       _tests_patch(repo, generated.files, support, write_roots)))
            except ScopeViolation as e:
                logger.log_step("generated_tests", "failed")
                message = f"The generated tests could not be packaged for the branch: {e}"
                return _result(task, start, "failed", f"{generated_note} {message}", "test_generation_failed",
                               message, iterations=generated.attempts, tokens=tokens, tests_run=len(run.cases))
            logger.log_step("generated_tests", "written")
        message = "; ".join(reasons)
        code = error_code_for_verdict(verdict)
        logger.log_step("verdict", verdict)
        summary = build_summary(verdict, reasons, run=run, found=found, coverage=coverage, checks=checks)
        errors = [{"code": code, "message": message}] if code else []
        if generated.untestable and code == "inconclusive":
            # Contract section 5: a criterion that cannot be tested as written comes first, so
            # the person Team 4 sends this to sees why (routing is the same: needs_clarification).
            errors.insert(0, {"code": "untestable_criterion", "message": "Not testable here, for a person to check: "
                              + "; ".join(f"{cid}: {reason}" for cid, reason in generated.untestable.items())})
        return _result(
            task, start, status_for_verdict(verdict), f"{generated_note} {summary}{_token_note(client)}",
            errors=errors,
            iterations=generated.attempts, tokens=tokens, tests_run=len(run.cases),
            defects=[to_contract_defect(f) for f in found.defects], artifacts=artifacts,
            artifacts_required=self._reports,
        )


def _over_budget(task: TaskEnvelope, start: float, message: str, client: LLMClient, *, iterations: int,
                 note: str = "", tests_run: int = 0, problems: list[str] | None = None,
                 skipped: str = _SKIPPED_VERIFICATION) -> ResultEnvelope:
    """Contract section 5: a hard limit was hit, so ``failed`` / ``budget_exceeded`` and no
    verdict. Tokens, attempts and seconds are what the run measured up to here. ``skipped``
    says what did not run (nothing to add once tests ran)."""
    after = "" if tests_run else f" {skipped}"
    summary = f"{note} Stopped: {message}; no verdict is given past the budget.{after}{_token_note(client)}"
    errors = [{"code": "budget_exceeded", "message": message}]
    errors += [{"code": "test_generation_failed", "message": problem} for problem in (problems or [])[:10]]
    return _result(task, start, "failed", summary.strip(), errors=errors, iterations=iterations,
                   tokens=client.tokens_used, tests_run=tests_run)


def _token_note(client: LLMClient) -> str:
    """Metrics are measured, never estimated (S0.8): say when the provider left a count out."""
    missing = getattr(client, "unreported", 0)  # a client without the counter reported every count
    if not missing:
        return ""
    return (f" Token count incomplete: {missing} model repl{'y' if missing == 1 else 'ies'} "
            "did not report usage, so metrics.tokens counts only the replies that did.")


def _client(llm: LLMConfig, task: TaskEnvelope) -> LLMClient:
    """The configured model client (ADR-0003). ``mock`` and ``replay`` both replay a recorded
    reply, so tests and CI never reach the network. Raises NoRecording when there is none."""
    if llm.provider == "gemini":
        return GeminiLLM(os.environ.get("GEMINI_API_KEY", "").strip(), llm.gemini_model)
    return ReplayLLM(llm.responses_dir, task.inputs.ticket_id, task.inputs.task_spec.id)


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
        elif scan.get("status") == NOT_RUN and scan.get("error") == "gitleaks_too_old":
            outcome, status, code = NOT_RUN, "needs_clarification", "inconclusive"
            needed = ".".join(map(str, secret_scan.GITLEAKS_MIN_VERSION))
            message = (f"Gitleaks history scan did not run: Gitleaks {scan.get('version')} is too old; "
                       f"install {needed} or newer from the Gitleaks releases on GitHub.")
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


def _test_helper_files(repo: Path, limit: int = 20) -> dict[str, str]:
    """The existing tests/*.py files, whose helper classes generated tests may import."""
    files = {}
    for path in sorted((Path(repo) / "tests").glob("*.py"))[:limit]:
        try:
            files[f"tests/{path.name}"] = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
    return files


EXAMPLE_TESTS_MAX_CHARS = 12_000  # all example files together; keeps the prompt small


def _example_tests(repo: Path, changes: dict[str, FileChange] | None) -> dict[str, str]:
    """tests/*.py files the change leaves untouched, in full, up to EXAMPLE_TESTS_MAX_CHARS.
    None when the change cannot be read: then no file is known to be untouched."""
    if changes is None:
        return {}
    examples, used = {}, 0
    for path, source in _test_helper_files(repo).items():
        if path in changes or used + len(source) > EXAMPLE_TESTS_MAX_CHARS:
            continue
        examples[path] = source
        used += len(source)
    return examples


def _local_modules(repo: Path) -> frozenset[str]:
    """Module names generated tests may import: the project's top-level modules and the
    existing test helpers in tests/ (for example test_api's ApiTestCase)."""
    names = {p.stem for p in Path(repo).glob("*.py")}
    names |= {p.name for p in Path(repo).iterdir() if p.is_dir() and (p / "__init__.py").is_file()}
    names |= {p.stem for p in (Path(repo) / "tests").glob("*.py")} if (Path(repo) / "tests").is_dir() else set()
    return frozenset(names)


TRUSTED_HELPER_PATH = "tests/tester_http.py"
TRUSTED_HELPER_NOTE = ("# Provided by the Tester, not by the project: sends one request to the local test server "
                       "(127.0.0.1) with optional headers.")
NETWORK_HINT = ('generated tests may not import network modules; to send a request with headers, use '
                '"from tester_http import send" and send(self.port, method, path, payload, headers={...}) '
                "in a subclass of the test case class that starts the server")


def _imports_helper(source: str) -> bool:
    """Whether a generated test file imports the Tester's request helper (a single module, so
    only "import tester_http" and "from tester_http import ...")."""
    name = Path(TRUSTED_HELPER_PATH).stem
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import) and any(a.name == name for a in node.names):
            return True
        if isinstance(node, ast.ImportFrom) and not node.level and node.module == name:
            return True
    return False


def _tests_patch(repo: Path, files: list[GeneratedFile], support: dict[str, str], write_roots: list[str]) -> str:
    """The generated_tests patch: every generated file, plus the request helper when a test
    imports it and the project has no file of that name (otherwise the committed tests could
    not import it). Checked like any generated-tests patch: new files only, in scope."""
    delivered = {f.path: f.content for f in files}
    if any(_imports_helper(f.content) for f in files):
        delivered |= support
    patch = new_files_patch(delivered)
    check_new_test_patch(repo, patch, write_roots, extra_names=frozenset(Path(p).name for p in support))
    return patch


def _trusted_helper() -> str:
    """The request helper shipped in the package (written by Team 3, never by a model)."""
    return resources.files("tester_agent").joinpath("support/tester_http.py").read_text(encoding="utf-8")


def _run_in_sandbox(repo: Path, files: list[GeneratedFile], write_roots: list[str],
                    config: TesterConfig, support: dict[str, str] | None = None, *,
                    budget: Budget | None = None) -> tuple[PytestRun, bool]:
    """The whole suite plus the generated tests, in a copy that is deleted afterwards.
    ``support``: the Tester's own helper files, added to the copy only. ``budget``: S0.8."""
    with Sandbox(repo, allow_unisolated=config.sandbox.allow_unisolated) as box:
        for path, source in (support or {}).items():
            box.add_trusted_file(path, source)
        for file in files:
            box.add_test(file.path, file.content, write_roots)
        generated = {file.path: file.content for file in files}
        run = run_tests(box, flaky_reruns=config.checks.flaky_reruns, budget=budget, generated=generated)
        return run, box.network_isolated


def _changes(repo: Path, base_commit: str | None) -> dict[str, FileChange] | None:
    """Every change in the workspace since ``base_commit``, or None when it cannot be read."""
    if base_commit is None:
        return None
    try:
        return workspace_changes(repo, base_commit)
    except (DiffError, GitRefused, OSError):
        return None


def _added_python_lines(changes: dict[str, FileChange]) -> dict[str, set[int]]:
    """The lines the change added to each Python file it did not delete."""
    return {path: change.added_lines for path, change in changes.items()
            if path.lower().endswith(".py") and not change.deleted and not change.binary}


def _static_analysis(repo: Path, changes: dict[str, FileChange] | None) -> dict | None:
    """Bandit on the changed Python files; a finding blocks only on a line the change added."""
    if changes is None:
        return None
    added = _added_python_lines(changes)
    return classify_bandit(repo, sorted(added), added)


def _card_logging(repo: Path, changes: dict[str, FileChange] | None) -> dict | None:
    """S4.3's rule on the changed Python files: a log call on an added line passed a card field."""
    if changes is None:
        return None
    return card_logging.scan_changes(repo, _added_python_lines(changes))


def _secret_scan(repo: Path, changes: dict[str, FileChange] | None) -> dict | None:
    """The S4.1 line scanner on every added line. Findings carry masked values only."""
    if changes is None:
        return None
    lines = {path: dict(change.added) for path, change in changes.items() if change.added and not change.binary}
    return secret_scan.scan_lines(lines, allowlist=(), repo_root=Path(repo))


def _check_record(name: str, result: dict | None) -> CheckRecord:
    """A required check from a scanner's result. A status outside the shared vocabulary is an
    error, so a scanner bug can never count as evidence."""
    if result is None:
        return CheckRecord(name, NOT_RUN, required=True, detail="the workspace's changes could not be read")
    status = result.get("status")
    if status not in STATUSES:
        return CheckRecord(name, ERROR, required=True, detail=f"unknown status {status!r}")
    error = result.get("error")
    return CheckRecord(name, status, required=True, detail=str(error) if error else None)


def _criteria_map(files: list[GeneratedFile], run: PytestRun) -> dict[str, list[str]]:
    """Generated test id (and file) -> the criteria its ``# AC<n>`` comments name, for
    ``collect_defects``. Keys are node ids as pytest reported them, so a test in a class
    (``file::Class::test``) is found too."""
    mapping: dict[str, list[str]] = {}
    by_file = {}
    for file in files:
        mapping[file.path] = list(file.criteria)
        by_file[file.path] = criteria_by_test(file.content)
    for case in run.cases:
        base = _PARAMS.sub("", case.nodeid)
        path, _, rest = base.partition("::")
        ids = by_file.get(path, {}).get(rest.rpartition("::")[2])
        if ids:
            mapping[base] = ids
    return mapping


def _coverage_report(coverage: float | None, missed: dict[str, list[int]], threshold: float) -> dict | None:
    """``coverage.json``: written only when coverage was measured (never a made-up number)."""
    if coverage is None or math.isnan(coverage):
        return None
    return {"changed_line_coverage": coverage, "changed_lines_percent": round(coverage * 100, 2),
            "threshold": threshold, "missed_lines": missed}


def _result(task: TaskEnvelope, start: float, status: str, summary: str, code: str = "",
            message: str = "", *, errors: list[dict] | None = None, iterations: int = 0, tokens: int = 0,
            tests_run: int = 0,
            defects: list[dict] | None = None, artifacts: list[dict] | None = None,
            artifacts_required: bool = True) -> ResultEnvelope:
    return validate_result({
        "contract_version": "0.1",
        "run_id": task.run_id,
        "task_id": task.task_id,
        "agent": "tester",
        "status": status,
        "outputs": {"tests_run": tests_run, "defects": defects or [], "summary": summary},
        "artifacts": artifacts or [],
        "metrics": {"iterations": iterations, "tokens": tokens, "seconds": perf_counter() - start},
        "errors": errors if errors is not None else [{"code": code, "message": message}],
    }, artifacts_required=artifacts_required)
