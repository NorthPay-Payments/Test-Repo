"""Contract v0.1 models: Team 4's envelope shape for agent 'tester' (ADR-0006).

These models are the source of truth for contracts/schemas/*.json; regenerate those
with `python scripts/export_schemas.py`. The Tester is stricter than Team 4's
validate_task on safety: no blank text, non-empty acceptance, safe relative paths,
and no bool or float where an integer is expected.
"""

from __future__ import annotations

import re
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictFloat,
    StrictInt,
    StrictStr,
    StringConstraints,
    ValidationInfo,
    WithJsonSchema,
    model_validator,
)

CONTRACT_VERSION = "0.1"
STATUSES = ("succeeded", "failed", "needs_clarification", "blocked_by_guardrail")
SEVERITIES = ("critical", "high", "medium", "low")
BLOCKING_SEVERITIES = frozenset({"critical", "high"})
ARTIFACT_TYPES = (
    "test_report", "defect_list", "coverage_report", "mutation_report",
    "static_analysis", "secret_scan", "summary", "generated_tests",
)
# A succeeded result carries these, unless Team 4 gave no artifacts_dir (ADR-0007).
REQUIRED_SUCCESS_ARTIFACTS = ("test_report", "defect_list")

NonBlank = Annotated[StrictStr, StringConstraints(pattern=r"\S")]
RunId = Annotated[StrictStr, StringConstraints(pattern=r"^run-[0-9]+$")]
TaskId = Annotated[StrictStr, StringConstraints(pattern=r"^t-[0-9]+$")]
Count = Annotated[StrictInt, Field(ge=0)]
# The limit goes on each member: a limit on the whole union is lost from the JSON Schema.
Seconds = Annotated[StrictInt, Field(ge=0)] | Annotated[StrictFloat, Field(ge=0)]
PositiveSeconds = Annotated[StrictInt, Field(gt=0)] | Annotated[StrictFloat, Field(gt=0)]

_UNSAFE_PATH = re.compile(r"^[/\\]|^[A-Za-z]:|(^|[/\\])\.\.([/\\]|$)")


def _safe_relative_path(value: str) -> str:
    if not value.strip():
        raise ValueError("path must not be blank")
    if _UNSAFE_PATH.search(value):
        raise ValueError(f"path must be relative and stay inside the repo: {value!r}")
    return value


RelativePath = Annotated[
    StrictStr,
    AfterValidator(_safe_relative_path),
    WithJsonSchema({
        "type": "string",
        "pattern": r"\S",
        "not": {"anyOf": [
            {"pattern": r"^[/\\]"},
            {"pattern": r"^[A-Za-z]:"},
            {"pattern": r"(^|[/\\])\.\.([/\\]|$)"},
        ]},
    }),
]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


# ------------------------------------------------------------------ task envelope


class TaskSpec(_Strict):
    id: NonBlank
    title: NonBlank
    acceptance: Annotated[list[NonBlank], Field(min_length=1)]


class RepoRef(_Strict):
    branch: NonBlank
    base: NonBlank


class TaskInputs(_Strict):
    ticket_id: NonBlank
    task_spec: TaskSpec
    repo_ref: RepoRef


class Constraints(_Strict):
    """Team 4 sends all three to every agent; each is optional in its contract.py."""

    allowed_paths: Annotated[list[RelativePath], Field(min_length=1)] = None  # type: ignore[assignment]
    no_new_dependencies: StrictBool = None  # type: ignore[assignment]
    max_iterations: Count = None  # type: ignore[assignment]


class Budget(_Strict):
    max_tokens: Annotated[StrictInt, Field(ge=1)]
    max_seconds: PositiveSeconds


class TaskEnvelope(_Strict):
    """Matches Team 4's contract.py v0.1 (make_task / validate_task) for agent 'tester'.
    The Tester is stricter than Team 4 on safety: non-blank text, non-empty acceptance,
    and safe relative paths."""

    contract_version: Literal["0.1"]
    run_id: RunId
    task_id: TaskId
    agent: Literal["tester"]
    type: Literal["verify_change"]
    inputs: TaskInputs
    constraints: Constraints
    budget: Budget


# ---------------------------------------------------------------- result envelope


class Defect(_Strict):
    """The Builder's repair_context defect shape: Team 4 forwards our defects unchanged."""

    id: NonBlank
    severity: Literal["critical", "high", "medium", "low"]
    description: NonBlank
    file: NonBlank = None  # type: ignore[assignment]
    line: Annotated[StrictInt, Field(ge=1)] = None  # type: ignore[assignment]


class Outputs(_Strict):
    """Exactly what Team 4's validate_result accepts for the Tester."""

    tests_run: Count
    defects: list[Defect]
    summary: NonBlank  # stricter than Team 4: shown at the merge gate, so never empty


class Artifact(_Strict):
    type: Literal[
        "test_report", "defect_list", "coverage_report", "mutation_report",
        "static_analysis", "secret_scan", "summary", "generated_tests",
    ]
    uri: NonBlank


class Metrics(_Strict):
    iterations: Count
    tokens: Count
    seconds: Seconds


class ErrorItem(_Strict):
    code: NonBlank
    message: NonBlank


class ResultEnvelope(_Strict):
    """Tester result in Team 4's v0.1 shape. Validate with ``validate_result``, which
    also applies the rules a JSON Schema cannot express (contract section 5)."""

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        json_schema_extra={"allOf": [{
            "if": {"properties": {"status": {"const": "succeeded"}}},
            "then": {"properties": {"errors": {"maxItems": 0}}},
            "else": {"properties": {"errors": {"minItems": 1}}},
        }]},
    )
    contract_version: Literal["0.1"]
    run_id: RunId
    task_id: TaskId
    agent: Literal["tester"]
    status: Literal["succeeded", "failed", "needs_clarification", "blocked_by_guardrail"]
    outputs: Outputs
    artifacts: list[Artifact]
    metrics: Metrics
    errors: list[ErrorItem]

    @model_validator(mode="after")
    def _status_rules(self, info: ValidationInfo) -> ResultEnvelope:
        succeeded = self.status == "succeeded"
        if succeeded and self.errors:
            raise ValueError("a succeeded result must have no errors")
        if not succeeded and not self.errors:
            raise ValueError(f"a {self.status} result must explain itself in errors")
        if succeeded:
            blocking = [d.id for d in self.outputs.defects if d.severity in BLOCKING_SEVERITIES]
            if blocking:
                raise ValueError(f"a succeeded result cannot carry blocking defects: {blocking}")
            required = (info.context or {}).get("artifacts_required", True)
            present = {a.type for a in self.artifacts}
            missing = [t for t in REQUIRED_SUCCESS_ARTIFACTS if t not in present]
            if required and missing:
                raise ValueError(f"a succeeded result needs artifacts: {', '.join(missing)}")
        if self.status == "failed" and self.outputs.defects and self.errors[0].code != "defects_found":
            raise ValueError("a failed result with defects must use defects_found as its first error code")
        return self

    def to_dict(self) -> dict:
        """Plain dict for Team 4: optional defect fields are left out rather than sent as null."""
        return self.model_dump(mode="json", exclude_none=True)
