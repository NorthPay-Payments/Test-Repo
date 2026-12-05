"""Parse task envelopes and check result envelopes (stories S0.1 and S0.2).

parse_task runs before any tool or model call, so bad input fails fast with a code
that names the problem. It never invents a run_id or task_id: only well-formed IDs
from the input are echoed back.
"""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import ValidationError

from .models import CONTRACT_VERSION, ResultEnvelope, TaskEnvelope

_ID_FORMATS = {"run_id": re.compile(r"run-[0-9]+"), "task_id": re.compile(r"t-[0-9]+")}


class EnvelopeRejected(Exception):
    """The task envelope was rejected before any work started.

    code is one of: invalid_json, not_an_object, unsupported_version, invalid_envelope.
    """

    def __init__(self, code: str, message: str, run_id: str | None = None, task_id: str | None = None):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.run_id = run_id
        self.task_id = task_id

    def to_dict(self) -> dict[str, Any]:
        return {"rejected": True, "code": self.code, "message": self.message,
                "run_id": self.run_id, "task_id": self.task_id}


def _correlation(data: dict, key: str) -> str | None:
    value = data.get(key)
    return value if isinstance(value, str) and _ID_FORMATS[key].fullmatch(value) else None


def parse_task(raw: str | bytes | dict) -> TaskEnvelope:
    """Validate a task envelope (JSON text or an already-decoded dict)."""
    if isinstance(raw, (str, bytes)):
        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            raise EnvelopeRejected("invalid_json", f"not valid JSON: {e}") from None
    else:
        data = raw
    if not isinstance(data, dict):
        raise EnvelopeRejected("not_an_object", f"envelope must be a JSON object, got {type(data).__name__}")

    run_id, task_id = _correlation(data, "run_id"), _correlation(data, "task_id")
    version = data.get("contract_version")
    if version is not None and version != CONTRACT_VERSION:
        raise EnvelopeRejected(
            "unsupported_version", f"contract_version {version!r} is not supported (expected {CONTRACT_VERSION!r})",
            run_id, task_id,
        )
    try:
        return TaskEnvelope.model_validate(data)
    except ValidationError as e:
        raise EnvelopeRejected("invalid_envelope", _describe(e), run_id, task_id) from None


def validate_result(result: ResultEnvelope | dict, artifacts_required: bool = True) -> ResultEnvelope:
    """Check a result before it leaves the Tester (the output guardrail).

    artifacts_required=False is the ADR-0007 fallback: Team 4 gave no artifacts_dir, so a
    succeeded result carries its findings in outputs.summary instead of report files.
    Raises pydantic.ValidationError (a ValueError) naming the broken rule.
    """
    data = result.model_dump(mode="json", exclude_none=True) if isinstance(result, ResultEnvelope) else result
    return ResultEnvelope.model_validate(data, context={"artifacts_required": artifacts_required})


def _describe(error: ValidationError) -> str:
    parts = []
    for item in error.errors():
        where = ".".join(str(x) for x in item["loc"]) or "envelope"
        parts.append(f"{where}: {item['msg']}")
    return "; ".join(parts)
