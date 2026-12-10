import pytest


def test_target_repo_fixture_skips_when_path_is_unset(monkeypatch, request):
    monkeypatch.delenv("NORTHPAY_REPO_PATH", raising=False)

    with pytest.raises(pytest.skip.Exception, match=r"NORTHPAY_REPO_PATH.*(?:not set|unset)"):
        request.getfixturevalue("target_repo")


def test_target_repo_fixture_uses_configured_local_directory(monkeypatch, request, tmp_path):
    synthetic_repo = tmp_path / "synthetic-target"
    synthetic_repo.mkdir()
    monkeypatch.setenv("NORTHPAY_REPO_PATH", str(synthetic_repo))

    assert request.getfixturevalue("target_repo") == synthetic_repo.resolve()


@pytest.mark.parametrize("kind", ["blank", "spaces", "missing", "file"])
def test_target_repo_fixture_rejects_invalid_configured_path(kind, monkeypatch, request, tmp_path):
    path = tmp_path / "synthetic-target"
    if kind == "file":
        path.touch()
    # Spaces only: on Windows Path("   ") resolves to the current folder, which exists.
    value = {"blank": "", "spaces": "   "}.get(kind, str(path))
    monkeypatch.setenv("NORTHPAY_REPO_PATH", value)

    with pytest.raises(pytest.fail.Exception, match="NORTHPAY_REPO_PATH.*existing local directory"):
        request.getfixturevalue("target_repo")
