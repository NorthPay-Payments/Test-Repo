"""Trusted configuration for the Tester (story S0.4, ADR-0006).

Everything here comes from the team's own config file or the environment, never from
the task envelope, so ticket text cannot change what the Tester runs or where it writes.

    cfg = load_config("config/tester.config.yaml")
    cfg = load_config()   # the default file: see default_config_path()

Relative paths in the file are resolved against the folder that holds the file, and a
leading ``~`` means the user's home folder.
Secrets (``GEMINI_API_KEY``) are read from the environment only and never stored here.
"""

from __future__ import annotations

import os
import re
from importlib import resources
from pathlib import Path
from typing import Annotated, Any, ClassVar, Literal

import yaml
from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    ValidationError,
    field_validator,
)

# config/ next to src/ exists only in a source checkout (development, CI, the CLI).
SOURCE_CONFIG = Path(__file__).resolve().parents[2] / "config" / "tester.config.yaml"
# A normal `pip install` (how Team 4 installs us) ships this copy inside the package instead.
PACKAGED_CONFIG = "tester.config.yaml"
_COMMIT = re.compile(r"[0-9a-f]{40}")

# Environment variables that override the file (names match .env.example and ADR-0003).
_ENV_OVERRIDES = {
    "TESTER_LLM": ("llm", "provider"),
    "TESTER_GEMINI_MODEL": ("llm", "gemini_model"),
    "TESTER_OLLAMA_MODEL": ("llm", "ollama_model"),
    "OLLAMA_HOST": ("llm", "ollama_host"),
    "NORTHPAY_REPO_PATH": ("repository", "path"),
}


def _not_blank(value: Any) -> Any:
    # Path("") means the current folder, so an empty setting would silently point somewhere.
    if isinstance(value, str) and not value.strip():
        raise ValueError("must not be empty")
    return value


SettingPath = Annotated[Path, BeforeValidator(_not_blank)]


class ConfigError(Exception):
    """The trusted configuration is missing, unreadable or invalid. Raised at startup."""


class _Section(BaseModel):
    # Mutable so tests can change one setting; every assignment is still validated.
    # Unknown keys are rejected so a typo cannot silently fall back to a default.
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class RepositoryConfig(_Section):
    path: SettingPath
    # Team 4 passes base_commit in its config. Standalone generation also needs it for the history gate.
    base_commit: str | None = None

    @field_validator("base_commit")
    @classmethod
    def _full_commit_id(cls, value: str | None) -> str | None:
        if value is not None and not _COMMIT.fullmatch(value):
            raise ValueError("must be a full 40-character lowercase commit id")
        return value


class ApprovalsConfig(_Section):
    file: SettingPath


class ChecksConfig(_Section):
    """Tester-only check settings (contract section 4). Never taken from the envelope."""

    # Strict: YAML `true` must not load as 1 re-run, nor "0.8" as a number.
    flaky_reruns: StrictInt = Field(default=2, ge=0, le=5)
    mutation_testing: StrictBool = True
    coverage_threshold: float = Field(default=0.8, ge=0.0, le=1.0, strict=True)


class SandboxConfig(_Section):
    """Where generated tests run (S2.2). Never taken from the envelope."""

    # Off by default: without network isolation the sandbox refuses to run (fail closed). True
    # is for local development only; the runner then records sandbox_isolation as not run, so
    # the verdict is inconclusive, never a pass. Strict: YAML "yes" or 1 must not opt in.
    allow_unisolated: StrictBool = False


class LLMConfig(_Section):
    provider: Literal["mock", "replay", "gemini", "ollama"]
    responses_dir: SettingPath
    prompt_template: SettingPath
    gemini_model: str = "gemini-3.5-flash-lite"
    ollama_model: str = "qwen2.5:7b"
    ollama_host: str = "http://localhost:11434"


class ArtifactsConfig(_Section):
    root: SettingPath


class TesterConfig(_Section):
    __test__: ClassVar[bool] = False  # not a pytest test class, despite the name

    repository: RepositoryConfig
    approvals: ApprovalsConfig
    llm: LLMConfig
    artifacts: ArtifactsConfig
    checks: ChecksConfig = Field(default_factory=ChecksConfig)
    sandbox: SandboxConfig = Field(default_factory=SandboxConfig)


_PATH_FIELDS = (
    ("repository", "path"),
    ("approvals", "file"),
    ("llm", "responses_dir"),
    ("llm", "prompt_template"),
    ("artifacts", "root"),
)


def default_config_path(env: dict[str, str] | None = None) -> Path:
    """The trusted settings file to use when none is given, in this order:

    1. ``TESTER_CONFIG``, if set: a file chosen by whoever runs the Tester.
    2. ``config/tester.config.yaml`` in a source checkout.
    3. The copy shipped inside the package, for an installed package (Team 4's ``pip install``).
    """
    env = os.environ if env is None else env
    if env.get("TESTER_CONFIG"):
        return Path(env["TESTER_CONFIG"])
    if SOURCE_CONFIG.is_file():
        return SOURCE_CONFIG
    return Path(str(resources.files("tester_agent").joinpath(PACKAGED_CONFIG)))


def load_config(path: str | Path | None = None, env: dict[str, str] | None = None) -> TesterConfig:
    """Read the YAML file, apply environment overrides, and validate everything up front."""
    env = os.environ if env is None else env
    path = default_config_path(env) if path is None else Path(path)
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ConfigError(f"config file not found: {path}") from None
    except (OSError, yaml.YAMLError) as e:
        raise ConfigError(f"cannot read config file {path}: {e}") from None
    if not isinstance(raw, dict):
        raise ConfigError(f"config file {path} must contain a mapping of sections")

    for var, (section, key) in _ENV_OVERRIDES.items():
        if env.get(var):
            if not isinstance(raw.get(section), dict):
                raw[section] = {}
            raw[section][key] = env[var]

    _resolve_paths(raw, path.resolve().parent)
    try:
        return TesterConfig.model_validate(raw)
    except ValidationError as e:
        raise ConfigError(f"invalid config {path}: {_describe(e)}") from None


def _resolve_paths(raw: dict[str, Any], base: Path) -> None:
    for section, key in _PATH_FIELDS:
        block = raw.get(section)
        # Blank values are left for validation to reject, not resolved to the config folder.
        if isinstance(block, dict) and isinstance(block.get(key), str) and block[key].strip():
            p = Path(block[key]).expanduser()
            block[key] = p if p.is_absolute() else (base / p).resolve()


def _describe(error: ValidationError) -> str:
    """Name every bad setting as section.key, e.g. 'repository.path: missing'."""
    parts = []
    for item in error.errors():
        name = ".".join(str(x) for x in item["loc"])
        reason = "missing" if item["type"] == "missing" else item["msg"]
        parts.append(f"{name}: {reason}")
    return "; ".join(parts)
