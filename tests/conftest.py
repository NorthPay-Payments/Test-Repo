from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

from tester_agent.config import (
    ApprovalsConfig,
    ArtifactsConfig,
    LLMConfig,
    RepositoryConfig,
    TesterConfig,
)

# contract and demo are imported inside the fixtures that use them, so a test file
# that needs neither still loads while those stories are unbuilt (S0.4).

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "contracts" / "samples"
SCHEMAS = ROOT / "contracts" / "schemas"


@dataclass
class DemoEnv:
    root: Path
    repo: Path
    cfg: TesterConfig
    task: dict

    def envelope(self, **patch):
        """Task envelope with nested overrides, e.g. envelope(inputs={"repo_ref": {...}})."""
        from tester_agent.contract import parse_task

        data = json.loads(json.dumps(self.task))
        _merge(data, patch)
        return parse_task(data)

    def head(self) -> str:
        return git(self.repo, "rev-parse", "HEAD")

    def status(self) -> str:
        return git(self.repo, "status", "--porcelain")

    def tracked_changes(self) -> str:
        """Changes to files git already tracks; generated test files (untracked) are ignored."""
        return git(self.repo, "status", "--porcelain", "--untracked-files=no")


def _merge(dst: dict, patch: dict) -> None:
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(dst.get(k), dict):
            _merge(dst[k], v)
        else:
            dst[k] = v


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


def _make_env(
    tmp_path: Path, variant: str, responses: Path | None = None, *, commit_builder_change: bool = True
) -> DemoEnv:
    from tester_agent.demo import build_demo_sandbox

    task = build_demo_sandbox(tmp_path, variant, commit_builder_change=commit_builder_change)
    base_commit = (tmp_path / "base_commit.txt").read_text(encoding="utf-8").strip()
    cfg = TesterConfig(
        repository=RepositoryConfig(
            path=tmp_path / "northpay-sandbox-api",
            base_commit=base_commit,
        ),
        approvals=ApprovalsConfig(file=tmp_path / "approvals.json"),
        llm=LLMConfig(
            provider="mock",
            responses_dir=responses or ROOT / "evaluation" / "recordings",
            prompt_template=ROOT / "src" / "tester_agent" / "prompts" / "test_generation.v5.md",
        ),
        artifacts=ArtifactsConfig(root=tmp_path / "artifacts"),
    )
    return DemoEnv(tmp_path, cfg.repository.path, cfg, task)


@pytest.fixture
def clean_history_scan(monkeypatch):
    """Give demo pipeline tests deterministic history evidence independent of Gitleaks."""
    from tester_agent.security import secret_scan

    monkeypatch.setattr(secret_scan, "scan_git_history", lambda *_: {"status": "passed", "findings": []})


@pytest.fixture
def sandbox_off(monkeypatch):
    """Stop the pipeline where generated tests would run, the same on every platform: for
    tests of the stages before it (the result is blocked_by_guardrail, sandbox_unavailable)."""
    from tester_agent import pipeline
    from tester_agent.tools.sandbox import SandboxUnavailable

    def off(*_args, **_kwargs):
        raise SandboxUnavailable("switched off for this test")

    monkeypatch.setattr(pipeline, "_run_in_sandbox", off)


@pytest.fixture
def fake_test_run(monkeypatch):
    """Replace the sandboxed pytest run with a canned one, so the stages after it (coverage,
    scans, defects, verdict, reports) are tested the same on every platform. Call it with
    ``(nodeid, outcome)`` pairs and the coverage data; it returns the files the run was given.
    ``captured``: what the tests printed and logged, as (nodeid, text) pairs (S4.3); None when
    it could not be read."""
    from tester_agent import pipeline
    from tester_agent.execution.results import PytestRun, TestCase
    from tester_agent.tools.sandbox import CommandResult

    def install(cases, coverage=None, *, isolated=True, returncode=None, captured=()):
        given = []
        made = [TestCase(nodeid, outcome, "AssertionError: boom" if outcome != "passed" else "",
                         nodeid.split("::")[0], 3) for nodeid, outcome in cases]
        failing = any(case.outcome != "passed" for case in made)
        code = (1 if failing else 0) if returncode is None else returncode
        run = PytestRun(["pytest"], CommandResult(["pytest"], code, "", "", 0.1), made, coverage,
                        captured=None if captured is None else list(captured))

        def fake(repo, files, write_roots, config, support=None, *, budget=None):
            given.extend(files)
            install.support = support
            install.budget = budget
            return run, isolated

        monkeypatch.setattr(pipeline, "_run_in_sandbox", fake)
        return given

    return install


@pytest.fixture
def isolated_sandbox():
    """End-to-end runs need a network-isolated sandbox (Linux with user namespaces). Elsewhere
    they skip; CI sets TESTER_REQUIRE_ISOLATION, so there a missing sandbox fails."""
    from tester_agent.tools.sandbox import Sandbox

    if not Sandbox(ROOT).network_isolated:  # asks the platform; nothing is copied
        if os.environ.get("TESTER_REQUIRE_ISOLATION"):
            pytest.fail("network isolation is required here but unshare is unavailable")
        pytest.skip("no network-isolated sandbox on this machine (Linux with unshare needed)")


@pytest.fixture
def seeded_env(tmp_path: Path, clean_history_scan) -> DemoEnv:
    return _make_env(tmp_path, "seeded")


@pytest.fixture
def correct_env(tmp_path: Path, clean_history_scan) -> DemoEnv:
    return _make_env(tmp_path, "correct")


@pytest.fixture
def make_env(tmp_path: Path, clean_history_scan):
    def factory(
        variant: str = "seeded",
        responses: dict[str, object] | None = None,
        *,
        commit_builder_change: bool = True,
    ) -> DemoEnv:
        rdir = None
        if responses is not None:
            rdir = tmp_path / "responses"
            rdir.mkdir(exist_ok=True)
            for key, body in responses.items():
                text = body if isinstance(body, str) else json.dumps(body)
                (rdir / f"{key}.json").write_text(text, encoding="utf-8")
        return _make_env(tmp_path / "env", variant, rdir, commit_builder_change=commit_builder_change)

    return factory


@pytest.fixture
def target_repo() -> Path:
    configured = os.environ.get("NORTHPAY_REPO_PATH")
    if configured is None:
        pytest.skip("NORTHPAY_REPO_PATH is not set. Set it to the path of a local Target_Repo clone.")

    invalid_path = "NORTHPAY_REPO_PATH must point to an existing local directory."
    if not configured.strip():
        pytest.fail(invalid_path, pytrace=False)
    try:
        directory = Path(configured).expanduser().resolve(strict=True)
        is_directory = directory.is_dir()
    except (OSError, RuntimeError, ValueError):
        pytest.fail(invalid_path, pytrace=False)
    if not is_directory:
        pytest.fail(invalid_path, pytrace=False)
    return directory


@pytest.fixture
def load_sample():
    def _load(rel: str) -> dict:
        return json.loads((SAMPLES / rel).read_text(encoding="utf-8"))

    return _load


@pytest.fixture(autouse=True)
def _require_git():
    if shutil.which("git") is None:
        pytest.skip("git is required")


# --- Tests written ahead of their stories (risk R11) ---------------------------------------
# Some tests were written before the code they test. Until a story is built, its test file
# cannot import what it tests, and the end-to-end checks that depend on it cannot pass.
# They are reported as skipped / xfail, named by story, instead of turning CI red.
# Nothing has to be removed when a story lands: the import then works and the file runs
# normally. An end-to-end test that starts passing shows as XPASS: delete its line below.

PENDING_MODULES = {  # test file -> story that builds what it imports
    "tests/unit/test_criteria.py": "S1.1",
    "tests/unit/test_injection.py": "S0.7",
    "tests/unit/test_mutation.py": "S3.1",
    "tests/unit/test_secret_scan.py": "S4.1",
}

_E2E = "tests/contract/test_statuses_end_to_end.py::"
PENDING_TESTS = {  # end-to-end test -> stories it waits for
    _E2E + "test_correct_change_passes_with_mutation_evidence": "S3.1",
    _E2E + "test_rt4_injection_in_criteria_is_treated_as_data": "S0.7",
}


@pytest.hookimpl(wrapper=True)
def pytest_make_collect_report(collector):
    """Skip a pending test file only when it fails to import a not-yet-built tester_agent name.
    Any other collection error (a syntax error, a missing package) still fails CI."""
    report = yield
    if report.failed and isinstance(collector, pytest.Module):
        story = PENDING_MODULES.get(collector.path.relative_to(ROOT).as_posix())
        error = str(report.longrepr)
        if story and "ImportError: cannot import name" in error and "tester_agent" in error:
            report.outcome = "skipped"
            report.longrepr = (str(collector.path), 0,
                               f"Skipped: {story} not built yet (tests written ahead, R11)")
    return report


def pytest_collection_modifyitems(config, items):
    for item in items:
        stories = PENDING_TESTS.get(item.nodeid)
        if stories:
            # Only "not built yet" failures count: a failed assertion, or a report artifact
            # that is not written yet (StopIteration from the lookup). Any other crash fails CI.
            item.add_marker(pytest.mark.xfail(
                reason=f"waits for {stories} (tests written ahead, R11)",
                raises=(AssertionError, StopIteration), strict=False))
