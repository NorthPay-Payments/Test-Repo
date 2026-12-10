"""T2.4.4: the NP-101 verdicts on the real Target_Repo, run locally only.

Needs a local clone of the private NorthPay-Payments/Target_Repo in ``NORTHPAY_REPO_PATH``
and a network-isolated sandbox (Linux with user namespaces, e.g. WSL2 Ubuntu). Without either
it skips, so CI, which cannot read the private repo, stays green.

The clone is never changed: it is copied with ``git clone`` into a temporary folder, the
Builder's NP-101 change (tests/contract/target_np101.py) is written there uncommitted, as
Team 4 hands it over, and the Tester runs on that copy.
"""

from __future__ import annotations

import json
import subprocess

import pytest

from tester_agent.config import (
    ApprovalsConfig,
    ArtifactsConfig,
    LLMConfig,
    RepositoryConfig,
    TesterConfig,
)
from tester_agent.contract import validate_result
from tester_agent.demo import ACCEPTANCE, RUN_ID, TASK_ID, TICKET
from tester_agent.pipeline import TesterAgent
from tests.conftest import ROOT, git

from . import target_np101

pytestmark = [pytest.mark.integration, pytest.mark.target_repo]

RECORDINGS = ROOT / "evaluation" / "recordings" / "target_repo"


def _state(repo):
    return git(repo, "rev-parse", "HEAD"), git(repo, "status", "--porcelain")


@pytest.fixture
def run_on_target(target_repo, isolated_sandbox, clean_history_scan, tmp_path):
    clone_before = _state(target_repo)

    def run(variant):
        work = tmp_path / variant / "target"
        subprocess.run(["git", "clone", "--quiet", "--no-hardlinks", str(target_repo), str(work)],
                       check=True, capture_output=True)
        base = git(work, "rev-parse", "HEAD")
        target_np101.apply(work, variant)
        patch = git(work, "diff", "HEAD")
        approvals = tmp_path / variant / "approvals.json"
        approvals.write_text(json.dumps([{
            "gate": "PLAN_APPROVAL", "run_id": RUN_ID, "approved": True, "approved_by": "reviewer@northpay.test",
            "approved_at": "2026-12-10T00:00:00+00:00", "why": "T2.4.4 local check on Target_Repo.",
        }]), encoding="utf-8")
        cfg = TesterConfig(
            repository=RepositoryConfig(path=work, base_commit=base),
            approvals=ApprovalsConfig(file=approvals),
            llm=LLMConfig(provider="replay", responses_dir=RECORDINGS,
                          prompt_template=ROOT / "src" / "tester_agent" / "prompts" / "test_generation.v3.md"),
            artifacts=ArtifactsConfig(root=tmp_path / variant / "artifacts"),
        )
        task = {
            "contract_version": "0.1", "run_id": RUN_ID, "task_id": TASK_ID, "agent": "tester",
            "type": "verify_change",
            "inputs": {"ticket_id": TICKET,
                       "task_spec": {"id": "T2.1", "title": "Add partial refund validation", "acceptance": ACCEPTANCE},
                       "repo_ref": {"branch": "np-101/refunds", "base": "main"}},
            "constraints": {"allowed_paths": ["app.py", "tests/"], "no_new_dependencies": True, "max_iterations": 2},
            "budget": {"max_tokens": 20000, "max_seconds": 120},
        }
        result = validate_result(TesterAgent(cfg).run(task))
        # Read-only: the copy keeps its commit and the uncommitted change; the clone is untouched.
        assert git(work, "rev-parse", "HEAD") == base and git(work, "diff", "HEAD") == patch
        assert _state(target_repo) == clone_before
        return result

    return run


def test_target_repo_correct_change_passes(run_on_target):
    result = run_on_target("correct")

    assert result.status == "succeeded", result.outputs.summary
    assert result.errors == [] and result.outputs.tests_run > 0 and result.outputs.defects == []


def test_target_repo_seeded_defect_is_found(run_on_target):
    result = run_on_target("seeded")

    assert result.status == "failed" and result.errors[0].code == "defects_found", result.outputs.summary
    blocking = [d for d in result.outputs.defects if d.severity in ("critical", "high")]
    assert len(blocking) == 1, result.outputs.summary
    assert blocking[0].description.startswith("[functional][AC2]")
    assert "exactly_remaining_balance" in blocking[0].description
    assert blocking[0].file == "tests/test_np101_refunds_generated.py" and blocking[0].line


# --- the change itself, checked without the clone or a sandbox --------------------------------

_SHAPE = ('import re\nfrom urllib.parse import urlsplit\n\n\nclass PaymentHandler:\n'
          '    capture_path = re.compile(r"^/payments/([^/]+)/capture$")\n\n'
          '    def do_POST(self):\n        path = urlsplit(self.path).path\n        pass\n\n'
          '    def do_GET(self):\n        pass\n')


@pytest.mark.parametrize(("variant", "comparison"), [("correct", "if amount > remaining:"),
                                                     ("seeded", "if amount >= remaining:")])
def test_the_change_is_inserted_at_each_anchor(tmp_path, variant, comparison):
    (tmp_path / "tests").mkdir()
    (tmp_path / "app.py").write_bytes(_SHAPE.replace("\n", "\r\n").encode("utf-8"))  # CRLF checkout
    target_np101.apply(tmp_path, variant)
    app = (tmp_path / "app.py").read_text(encoding="utf-8")
    assert app.index("capture_path") < app.index("refund_path = re.compile") < app.index("def do_POST")
    assert app.index("path = urlsplit") < app.index("refund_match = ") < app.index("def refund(")
    assert app.index("def refund(") < app.index("def do_GET")
    assert comparison in app and app.count("if amount >") == 1
    compile(app, "app.py", "exec")
    assert (tmp_path / "tests" / "test_refunds.py").read_text(encoding="utf-8") == target_np101.BUILDER_TESTS


@pytest.mark.parametrize("change", ["missing", "twice"])
def test_a_changed_target_fails_loudly(tmp_path, change):
    shape = _SHAPE.replace("    def do_GET(self):\n", "") if change == "missing" else _SHAPE + _SHAPE
    (tmp_path / "app.py").write_text(shape, encoding="utf-8")
    with pytest.raises(target_np101.AnchorMissing, match="expected the anchor once"):
        target_np101.apply(tmp_path, "correct")


def test_an_unknown_variant_is_refused(tmp_path):
    with pytest.raises(ValueError, match="variant"):
        target_np101.apply(tmp_path, "other")
