"""Story S0.4: trusted configuration is loaded from the config file, validated at startup."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from tester_agent import config as config_module
from tester_agent.config import (
    SOURCE_CONFIG,
    ConfigError,
    TesterConfig,
    default_config_path,
    load_config,
)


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
    cfg = load_config(SOURCE_CONFIG, env={})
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
    assert cfg.checks.coverage_threshold == 0.9
    defaults = load_config(_write(tmp_path, _minimal()), env={}).checks
    assert (defaults.flaky_reruns, defaults.mutation_testing, defaults.coverage_threshold) == (
        2,
        True,
        0.8,
    )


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


def test_the_sandbox_fails_closed_unless_config_opts_in(tmp_path):
    """S2.2: without network isolation generated tests do not run, unless a developer opts in."""
    assert load_config(_write(tmp_path, _minimal()), env={}).sandbox.allow_unisolated is False
    data = _minimal()
    data["sandbox"] = {"allow_unisolated": True}
    assert load_config(_write(tmp_path, data), env={}).sandbox.allow_unisolated is True


@pytest.mark.parametrize("value", ["yes", "true", 1, None])
def test_only_a_yaml_boolean_opts_the_sandbox_in(tmp_path, value):
    data = _minimal()
    data["sandbox"] = {"allow_unisolated": value}
    with pytest.raises(ConfigError, match=r"sandbox\.allow_unisolated"):
        load_config(_write(tmp_path, data), env={})


@pytest.mark.parametrize(("key", "value"), [
    ("coverage_threshold", 0.0), ("coverage_threshold", 1.0), ("coverage_threshold", 1),
    ("flaky_reruns", 0), ("flaky_reruns", 5),
])
def test_check_limits_are_accepted_at_the_boundary(tmp_path, key, value):
    data = _minimal()
    data["checks"] = {key: value}
    assert getattr(load_config(_write(tmp_path, data), env={}).checks, key) == value


@pytest.mark.parametrize(("key", "value"), [
    ("coverage_threshold", -0.01), ("coverage_threshold", 1.01), ("coverage_threshold", "0.8"),
    ("coverage_threshold", True), ("flaky_reruns", -1), ("flaky_reruns", 6),
    ("flaky_reruns", 2.5), ("flaky_reruns", True), ("mutation_testing", "yes"),
])
def test_check_values_outside_limits_are_rejected(tmp_path, key, value):
    data = _minimal()
    data["checks"] = {key: value}
    with pytest.raises(ConfigError, match=rf"checks\.{key}"):
        load_config(_write(tmp_path, data), env={})


@pytest.mark.parametrize(("section", "key"), [
    ("repository", "path"), ("approvals", "file"), ("llm", "responses_dir"),
    ("llm", "prompt_template"), ("artifacts", "root"),
])
@pytest.mark.parametrize("blank", ["", "   "])
def test_empty_path_is_rejected_not_resolved_to_the_config_folder(tmp_path, section, key, blank):
    data = _minimal()
    data[section][key] = blank
    with pytest.raises(ConfigError, match=rf"{section}\.{key}: .*must not be empty"):
        load_config(_write(tmp_path, data), env={})


def test_empty_environment_override_keeps_the_file_value(tmp_path):
    cfg = load_config(_write(tmp_path, _minimal()), env={"NORTHPAY_REPO_PATH": ""})
    assert cfg.repository.path == (tmp_path / "repo").resolve()


# --- Installed package (Team 4's pip install has no config/ folder) -------------------------

PACKAGED = Path(config_module.__file__).with_name("tester.config.yaml")


def test_source_checkout_uses_config_folder():
    assert default_config_path(env={}) == SOURCE_CONFIG


def test_tester_config_env_var_wins(tmp_path):
    chosen = tmp_path / "mine.yaml"
    assert default_config_path(env={"TESTER_CONFIG": str(chosen)}) == chosen


def test_installed_package_falls_back_to_shipped_copy(monkeypatch, tmp_path):
    """Kiefer's report: pip install gave ConfigError, because config/ is not in the package."""
    monkeypatch.setattr(config_module, "SOURCE_CONFIG", tmp_path / "absent" / "tester.config.yaml")
    path = default_config_path(env={})
    assert path.resolve() == PACKAGED.resolve()
    cfg = load_config(env={})
    assert cfg.llm.provider == "mock"


def test_shipped_copy_never_points_inside_the_package(monkeypatch, tmp_path):
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    cfg = load_config(PACKAGED, env={})
    package_dir = PACKAGED.parent.resolve()
    for value in (cfg.repository.path, cfg.approvals.file, cfg.llm.responses_dir,
                  cfg.llm.prompt_template, cfg.artifacts.root):
        assert value.is_absolute()
        assert home in value.parents
        assert package_dir not in value.parents


def test_shipped_copy_matches_source_settings():
    """Two files, one set of settings: only the paths may differ."""
    shipped, source = load_config(PACKAGED, env={}), load_config(SOURCE_CONFIG, env={})
    assert shipped.checks == source.checks
    assert shipped.sandbox == source.sandbox and source.sandbox.allow_unisolated is False
    assert shipped.llm.model_dump(exclude={"responses_dir", "prompt_template"}) ==         source.llm.model_dump(exclude={"responses_dir", "prompt_template"})
    assert shipped.repository.base_commit is None


def test_tilde_means_home(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    path = tmp_path / "c.yaml"
    path.write_text(yaml.safe_dump({**_minimal(), "artifacts": {"root": "~/out"}}), encoding="utf-8")
    assert load_config(path, env={}).artifacts.root == tmp_path / "out"
