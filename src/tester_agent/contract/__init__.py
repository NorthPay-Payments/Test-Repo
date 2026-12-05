"""Contract v0.1 for the Tester: Team 4's envelope shape (ADR-0006) plus the Tester's rules."""

from .models import (
    ARTIFACT_TYPES,
    BLOCKING_SEVERITIES,
    CONTRACT_VERSION,
    SEVERITIES,
    STATUSES,
    Artifact,
    Budget,
    Constraints,
    Defect,
    ErrorItem,
    Metrics,
    Outputs,
    RepoRef,
    ResultEnvelope,
    TaskEnvelope,
    TaskInputs,
    TaskSpec,
)
from .validation import EnvelopeRejected, parse_task, validate_result

__all__ = [
    "ARTIFACT_TYPES", "BLOCKING_SEVERITIES", "CONTRACT_VERSION", "SEVERITIES", "STATUSES",
    "Artifact", "Budget", "Constraints", "Defect", "EnvelopeRejected", "ErrorItem", "Metrics",
    "Outputs", "RepoRef", "ResultEnvelope", "TaskEnvelope", "TaskInputs", "TaskSpec",
    "parse_task", "validate_result",
]
