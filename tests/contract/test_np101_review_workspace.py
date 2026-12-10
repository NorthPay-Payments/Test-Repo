from tester_agent import demo
from tests.conftest import ROOT, git


def test_seeded_np101_change_is_applied_but_uncommitted(tmp_path, monkeypatch):
    workspace = tmp_path / "northpay-sandbox-api"
    fixtures = ROOT / "tests" / "fixtures"
    seeded_fixture = fixtures / "builder_change_seeded"
    captured_bases = []
    copytree = demo.shutil.copytree

    def capture_base_before_copy(source, destination, *args, **kwargs):
        if source == seeded_fixture:
            captured_bases.append(git(workspace, "rev-parse", "HEAD"))
        return copytree(source, destination, *args, **kwargs)

    monkeypatch.setattr(demo.shutil, "copytree", capture_base_before_copy)
    demo.build_demo_sandbox(tmp_path, variant="seeded", commit_builder_change=False)

    trusted_base = (tmp_path / "base_commit.txt").read_text(encoding="utf-8").strip()
    base_app = (fixtures / "sandbox_base" / "app.py").read_text(encoding="utf-8")
    seeded_app = (seeded_fixture / "app.py").read_text(encoding="utf-8")

    assert captured_bases == [git(workspace, "rev-parse", "main")]
    assert trusted_base == captured_bases[0]
    assert git(workspace, "rev-parse", "HEAD") == trusted_base
    assert git(workspace, "show", "HEAD:app.py") == base_app.strip()
    assert (workspace / "app.py").read_text(encoding="utf-8") == seeded_app
    assert git(workspace, "status", "--porcelain", "--", "app.py"), (
        "The seeded refund change in app.py must be uncommitted"
    )
    assert git(workspace, "diff", "HEAD", "--", "app.py")


def test_committed_np101_change_records_the_builder_commit(tmp_path):
    """The default mode commits the Builder's change; the recorded commit must be that one, not the base."""
    workspace = tmp_path / "northpay-sandbox-api"
    demo.build_demo_sandbox(tmp_path, variant="seeded")

    recorded = (tmp_path / "base_commit.txt").read_text(encoding="utf-8").strip()
    assert recorded == git(workspace, "rev-parse", "HEAD")
    assert recorded != git(workspace, "rev-parse", "main")
    assert not git(workspace, "status", "--porcelain", "--", "app.py")
