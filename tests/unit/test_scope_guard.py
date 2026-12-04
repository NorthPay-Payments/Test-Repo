import os

import pytest

from tester_agent.guardrails import ScopeViolation, check_write, effective_write_roots


def test_write_roots_are_the_intersection_with_test_roots():
    assert effective_write_roots(["src/", "tests/"], ["tests/"]) == ["tests/"]
    assert effective_write_roots(["tests/generated/"], ["tests/"]) == ["tests/generated/"]
    assert effective_write_roots(["src/"], ["tests/"]) == []


def test_allowed_test_file(tmp_path):
    target = check_write(tmp_path, "tests/generated/test_ok.py", ["tests/"])
    assert target == (tmp_path / "tests/generated/test_ok.py").resolve()


@pytest.mark.parametrize(
    "path",
    [
        "/etc/passwd",
        "../outside/test_x.py",
        "tests/../src/test_x.py",
        "tests\\test_x.py",
        "C:/tests/test_x.py",
        "src/northpay/test_x.py",  # outside write roots
        "tests/helpers.py",  # not a test module
        "tests/test_x.txt",
        "",
    ],
)
def test_unsafe_paths_are_blocked(tmp_path, path):
    with pytest.raises(ScopeViolation):
        check_write(tmp_path, path, ["tests/"])


@pytest.mark.skipif(os.name == "nt", reason="symlinks need privileges on Windows")
def test_symlink_escape_is_blocked(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "tests").symlink_to(outside, target_is_directory=True)
    with pytest.raises(ScopeViolation, match="symlink"):
        check_write(repo, "tests/test_escape.py", ["tests/"])
