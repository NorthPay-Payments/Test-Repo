"""Story S0.4: trusted configuration is loaded from the config file, validated at startup."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from tester_agent.config import DEFAULT_CONFIG, ConfigError, TesterConfig, load_config


def _write(tmp_path: Path, data: object) -> Path:
    path = tmp_path / "tester.config.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def _minimal() -> dict:
    return {
        "repository": {"path": "repo"},
        "approvals": {"file": "approvals.json"},
        "llm": {"provider": "mock", "responses_dir": "rec", "prompt_template": "p.md"},
        "artifacts": {"root": "out"},
    }


def test_committed_config_loads():
    cfg = load_config(DEFAULT_CONFIG, env={})
    assert isinstance(cfg, TesterConfig)
    assert cfg.llm.provider == "mock"
    assert cfg.repository.base_commit is None
    assert cfg.llm.prompt_template.is_absolute()


def test_relative_paths_resolve_against_the_config_folder(tmp_path):
    cfg = load_config(_write(tmp_path, _minimal()), env={})
    assert cfg.repository.path == (tmp_path / "repo").resolve()
    assert cfg.artifacts.root == (tmp_path / "out").resolve()


def test_checks_come_from_config_with_defaults(tmp_path):
    data = _minimal()
    data["checks"] = {"flaky_reruns": 3, "mutation_testing": False, "coverage_threshold": 0.9}
    cfg = load_config(_write(tmp_path, data), env={})
    assert (cfg.checks.flaky_reruns, cfg.checks.mutation_testing) == (3, False)
    assert load_config(_write(tmp_path, _minimal()), env={}).checks.flaky_reruns == 2


@pytest.mark.parametrize(
    ("section", "key", "name"),
    [
        ("repository", "path", "repository.path"),
        ("approvals", "file", "approvals.file"),
        ("llm", "provider", "llm.provider"),
        ("artifacts", "root", "artifacts.root"),
    ],
)
def test_missing_setting_fails_with_its_name(tmp_path, section, key, name):
    data = _minimal()
    del data[section][key]
    with pytest.raises(ConfigError, match=rf"{name}: missing"):
        load_config(_write(tmp_path, data), env={})


def test_missing_section_fails_with_its_name(tmp_path):
    data = _minimal()
    del data["llm"]
    with pytest.raises(ConfigError, match=r"llm: missing"):
        load_config(_write(tmp_path, data), env={})


def test_unknown_key_is_rejected(tmp_path):
    data = _minimal()
    data["checks"] = {"flaky_rerun": 3}  # typo must not silently fall back to the default
    with pytest.raises(ConfigError, match=r"checks\.flaky_rerun"):
        load_config(_write(tmp_path, data), env={})


@pytest.mark.parametrize("bad", ["abc123", "F" * 40, "f" * 39])
def test_base_commit_must_be_a_full_commit_id(tmp_path, bad):
    data = _minimal()
    data["repository"]["base_commit"] = bad
    with pytest.raises(ConfigError, match=r"repository\.base_commit"):
        load_config(_write(tmp_path, data), env={})


def test_assignment_is_validated(tmp_path):
    cfg = load_config(_write(tmp_path, _minimal()), env={})
    cfg.repository.base_commit = "f" * 40
    with pytest.raises(ValueError):
        cfg.repository.base_commit = "not-a-commit"


def test_environment_overrides_provider_and_repo(tmp_path):
    env = {"TESTER_LLM": "ollama", "NORTHPAY_REPO_PATH": str(tmp_path / "elsewhere")}
    cfg = load_config(_write(tmp_path, _minimal()), env=env)
    assert cfg.llm.provider == "ollama"
    assert cfg.repository.path == (tmp_path / "elsewhere").resolve()


def test_unknown_provider_is_rejected(tmp_path):
    with pytest.raises(ConfigError, match=r"llm\.provider"):
        load_config(_write(tmp_path, _minimal()), env={"TESTER_LLM": "gpt"})


def test_missing_file_and_bad_yaml_fail_clearly(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "nope.yaml", env={})
    bad = tmp_path / "bad.yaml"
    bad.write_text("repository: [unclosed", encoding="utf-8")
    with pytest.raises(ConfigError, match="cannot read"):
        load_config(bad, env={})
    bad.write_text("- just a list", encoding="utf-8")
    with pytest.raises(ConfigError, match="mapping"):
        load_config(bad, env={})
