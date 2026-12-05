from __future__ import annotations

import json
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


def _make_env(tmp_path: Path, variant: str, responses: Path | None = None) -> DemoEnv:
    from tester_agent.demo import build_demo_sandbox

    task = build_demo_sandbox(tmp_path, variant)
    cfg = TesterConfig(
        repository=RepositoryConfig(path=tmp_path / "northpay-sandbox-api"),
        approvals=ApprovalsConfig(file=tmp_path / "approvals.json"),
        llm=LLMConfig(
            provider="mock",
            responses_dir=responses or ROOT / "evaluation" / "recordings",
            prompt_template=ROOT / "prompts" / "test_generation.v1.md",
        ),
        artifacts=ArtifactsConfig(root=tmp_path / "artifacts"),
    )
    return DemoEnv(tmp_path, cfg.repository.path, cfg, task)


@pytest.fixture
def seeded_env(tmp_path: Path) -> DemoEnv:
    return _make_env(tmp_path, "seeded")


@pytest.fixture
def correct_env(tmp_path: Path) -> DemoEnv:
    return _make_env(tmp_path, "correct")


@pytest.fixture
def make_env(tmp_path: Path):
    def factory(variant: str = "seeded", responses: dict[str, object] | None = None) -> DemoEnv:
        rdir = None
        if responses is not None:
            rdir = tmp_path / "responses"
            rdir.mkdir(exist_ok=True)
            for key, body in responses.items():
                text = body if isinstance(body, str) else json.dumps(body)
                (rdir / f"{key}.json").write_text(text, encoding="utf-8")
        return _make_env(tmp_path / "env", variant, rdir)

    return factory


@pytest.fixture
def load_sample():
    def _load(rel: str) -> dict:
        return json.loads((SAMPLES / rel).read_text(encoding="utf-8"))

    return _load


@pytest.fixture(autouse=True)
def _require_git():
    if shutil.which("git") is None:
        pytest.skip("git is required")
