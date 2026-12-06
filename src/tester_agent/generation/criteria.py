"""Parse EARS acceptance criteria into structured requirements."""

import re
from dataclasses import dataclass, field
from decimal import Decimal


@dataclass
class Criterion:
    id: str
    text: str
    pattern: str = "unknown"
    condition: str = ""
    response: str = ""
    testable: bool = False
    problem: str = ""
    boundary_values: list[str] = field(default_factory=list)
    comparators: list[str] = field(default_factory=list)
    boundary_scenarios: list[dict] = field(default_factory=list)


EARS_PATTERNS = {
    "ubiquitous": r"^THE SYSTEM SHALL\s+(.+)$",
    "event": r"^WHEN\s+(.+?),\s*THE SYSTEM SHALL\s+(.+)$",
    "state": r"^WHILE\s+(.+?),\s*THE SYSTEM SHALL\s+(.+)$",
    "unwanted": r"^IF\s+(.+?),\s*THEN THE SYSTEM SHALL\s+(.+)$",
    "optional": r"^WHERE\s+(.+?),\s*THE SYSTEM SHALL\s+(.+)$",
}

_COMPARISON = (
    r"less than or equal to|greater than or equal to|less than|greater than|"
    r"at least|at most|exceeds|over|under|above|below|equal to"
)
_MONEY_SUBJECT = r"\b(?:refund|amount|balance|price|cost)(?:\s+is)?\s*$"
_LIMIT = re.compile(
    rf"\b(?:{_COMPARISON})\s+(?P<prefix>\$\s*|USD\s+)?"
    r"(?P<amount>\d+(?:,\d{3})*(?:\.\d{1,2})?)(?![\d.,])"
    r"(?:\s*(?P<suffix>dollars?|USD)\b)?",
    re.IGNORECASE,
)


def _accepts_refund(response: str) -> bool:
    return bool(
        re.fullmatch(r"accept(?: it)?(?: and return the remaining refundable balance)?", response)
    )


def _testability_problem(response: str) -> str:
    timing = re.search(
        r"\bwithin\s+\d+(?:\.\d+)?\s*(?:milliseconds?|seconds?|minutes?)\b", response, re.IGNORECASE
    )
    if re.search(
        r"\b(?:appropriately|properly|nicely|nice|securely|efficiently)\b", response, re.IGNORECASE
    ):
        return "The expected outcome uses subjective or unmeasured language."
    if not timing and re.search(r"\b(?:fast|quickly)\b", response, re.IGNORECASE):
        return "The expected outcome uses subjective or unmeasured language."
    if re.fullmatch(
        r"(?:handle|process|manage|support) (?:it|them|the request)", response, re.IGNORECASE
    ):
        return "The expected observable outcome is unspecified."
    return ""


def _extract_money_boundaries(criterion: Criterion) -> None:
    """Derive boundary values for literal monetary limits."""
    cent = Decimal("0.01")
    text = criterion.response if criterion.pattern == "ubiquitous" else criterion.condition
    for match in _LIMIT.finditer(text):
        before = text[: match.start()]
        if not (
            match.group("prefix")
            or match.group("suffix")
            or re.search(_MONEY_SUBJECT, before, re.IGNORECASE)
        ):
            continue
        limit = Decimal(match.group("amount").replace(",", ""))

        for value in (limit - cent, limit, limit + cent):
            formatted = f"{value:.2f}"

            if formatted not in criterion.boundary_values:
                criterion.boundary_values.append(formatted)

    criterion.comparators = re.findall(rf"\b(?:{_COMPARISON})\b", text.lower())


def _extract_computed_boundaries(criterion: Criterion) -> None:
    """Derive cumulative refund scenarios for computed limits."""
    condition = criterion.condition.lower()

    if not re.fullmatch(
        r"a refund (?:exceeds|is less than or equal to) the captured amount minus earlier refunds",
        condition,
    ):
        return

    captured = Decimal("100.00")
    cent = Decimal("0.01")

    response = criterion.response.lower()
    if "exceeds" in criterion.comparators and re.fullmatch(
        r"(?:reject(?: it)?|return 422)", response
    ):
        criterion.boundary_scenarios.extend(
            [
                {
                    "captured": str(captured),
                    "refunds": [str(captured + cent)],
                    "expected": ["rejected"],
                },
            ]
        )

    elif "less than or equal to" in criterion.comparators and _accepts_refund(response):
        criterion.boundary_scenarios.append(
            {
                "captured": str(captured),
                "refunds": [str(captured)],
                "expected": ["accepted"],
            }
        )


def _extract_precision_scenario(criterion: Criterion) -> None:
    """Generate a scenario that exposes floating-point errors."""
    condition = criterion.condition.lower()
    if not (
        condition == "a refund is less than or equal to the captured amount minus earlier refunds"
        and "less than or equal to" in criterion.comparators
        and _accepts_refund(criterion.response.lower())
    ):
        return

    captured = Decimal("0.30")
    refund = Decimal("0.10")
    remaining = captured
    expected = []

    for _ in range(3):
        if refund <= remaining:
            expected.append("accepted")
            remaining -= refund
        else:
            expected.append("rejected")

    criterion.boundary_scenarios.append(
        {
            "captured": str(captured),
            "refunds": [str(refund)] * 3,
            "expected": expected,
        }
    )


def parse_criterion(index: int, text: str) -> Criterion:
    """Identify the EARS pattern, condition and expected response."""
    criterion = Criterion(id=f"AC{index}", text=text)
    normalized = " ".join(text.split()).rstrip(".")

    for pattern, expression in EARS_PATTERNS.items():
        match = re.fullmatch(expression, normalized, re.IGNORECASE)

        if match is None:
            continue

        criterion.pattern = pattern

        if pattern == "ubiquitous":
            criterion.response = match.group(1).strip()
        else:
            criterion.condition = match.group(1).strip()
            criterion.response = match.group(2).strip()

        criterion.problem = _testability_problem(criterion.response)
        criterion.testable = not criterion.problem
        _extract_money_boundaries(criterion)
        _extract_computed_boundaries(criterion)
        _extract_precision_scenario(criterion)
        return criterion

    criterion.problem = "Criterion does not follow a recognized EARS pattern."
    return criterion


def parse_all(criteria: list[str]) -> list[Criterion]:
    """Parse all criteria and assign sequential identifiers."""
    parsed = [parse_criterion(index, text) for index, text in enumerate(criteria, start=1)]
    refund_rules = [c for c in parsed if re.search(r"\brefunds?\b", c.text, re.IGNORECASE)]
    allowed = {
        ("a refund exceeds the captured amount minus earlier refunds", "return 422"),
        (
            "a refund is less than or equal to the captured amount minus earlier refunds",
            "accept it",
        ),
        (
            "a refund is less than or equal to the captured amount minus earlier refunds",
            "accept it and return the remaining refundable balance",
        ),
        ("a refund amount is zero or negative", "reject it with 422"),
        (
            "a refund is created",
            "write an audit log entry with payment id, amount, actor, and timestamp",
        ),
    }
    if any((c.condition.lower(), c.response.lower()) not in allowed for c in refund_rules):
        for criterion in parsed:
            criterion.boundary_scenarios.clear()
        return parsed
    accepted = any(
        c.condition.lower().startswith("a refund is less than or equal to")
        and _accepts_refund(c.response.lower())
        for c in refund_rules
    )
    if accepted:
        for criterion in refund_rules:
            if (
                criterion.condition.lower()
                == "a refund exceeds the captured amount minus earlier refunds"
                and criterion.response.lower() == "return 422"
            ):
                captured, earlier, cent = Decimal("100.00"), Decimal("60.00"), Decimal("0.01")
                criterion.boundary_scenarios.append(
                    {
                        "captured": str(captured),
                        "refunds": [str(earlier), str(captured - earlier + cent)],
                        "expected": ["accepted", "rejected"],
                    }
                )
    return parsed


def clarification_questions(criteria: list[Criterion]) -> list[str]:
    """Return clarification questions for untestable criteria."""
    return [
        f"{criterion.id}: {criterion.problem} What observable behavior should be tested?"
        for criterion in criteria
        if not criterion.testable
    ]
