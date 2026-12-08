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


# The comma before the main clause is optional: EARS examples are often written without it
# (Team 4's sample: "WHEN a refund exceeds the refundable balance THE SYSTEM SHALL return 422").
EARS_PATTERNS = {
    "ubiquitous": r"^THE SYSTEM SHALL\s+(.+)$",
    "event": r"^WHEN\s+(.+?)(?:,\s*|\s+)THE SYSTEM SHALL\s+(.+)$",
    "state": r"^WHILE\s+(.+?)(?:,\s*|\s+)THE SYSTEM SHALL\s+(.+)$",
    # Strict EARS writes "IF ..., THEN THE SYSTEM SHALL ..."; "THEN" is often dropped without
    # changing the meaning, so it is optional too.
    "unwanted": r"^IF\s+(.+?)(?:,\s*|\s+)(?:THEN,?\s+)?THE SYSTEM SHALL\s+(.+)$",
    "optional": r"^WHERE\s+(.+?)(?:,\s*|\s+)THE SYSTEM SHALL\s+(.+)$",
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


# --- Computed refund limits ("captured amount minus earlier refunds", "the refundable balance").
# Recognised by their parts, not by exact sentences, so any EARS wording of the same rule works:
# a refund subject, a comparison, a computed limit, and an accept or reject outcome.
_REFUND_SUBJECT = re.compile(r"\brefunds?\b", re.IGNORECASE)
_COMPUTED_LIMIT = re.compile(
    r"\b(?:(?:the\s+)?captured(?:[\s_]+amount)?\s+minus\s+(?:the\s+)?(?:sum\s+of\s+)?"
    r"(?:earlier|previous|prior)\s+refunds"
    r"|(?:the\s+)?(?:remaining\s+)?refundable(?:\s+(?:balance|amount))?)\b",
    re.IGNORECASE,
)
_ABOVE = r"exceeds|is\s+(?:greater|more|larger|higher)\s+than|is\s+(?:above|over)|>(?!=)"
_WITHIN = r"is\s+less\s+than\s+or\s+equal\s+to|is\s+at\s+most|is\s+within|<="
_EQUAL = r"equals|is\s+equal\s+to|=="
_COMPUTED_RULE = re.compile(
    rf"(?P<kind>{_ABOVE}|{_WITHIN}|{_EQUAL})\s+(?:to\s+)?(?P<limit>.+)$", re.IGNORECASE,
)
_NEGATION = re.compile(r"\b(?:not|no|never|without)\b|n't\b", re.IGNORECASE)
_COMPOUND = re.compile(r"\b(?:and|or|unless|but|except)\b", re.IGNORECASE)
_REJECT = re.compile(r"\b(?:reject|refuse|deny|decline|return\s+4\d\d)\b", re.IGNORECASE)
_ACCEPT = re.compile(
    r"\b(?:accept|allow|approve|create\s+the\s+refund|return\s+20[01])\b", re.IGNORECASE,
)
# An outcome with its own condition ("return 422 unless an admin approves") or an error despite
# a success code is not a plain accept or reject, so no scenario is assumed for it.
_QUALIFIED = re.compile(r"\b(?:unless|except|only\s+if|if|provided|error)\b", re.IGNORECASE)
# Example amounts for scenarios: the rule is about the computed limit, not these numbers.
_CAPTURED = Decimal("100.00")
_EARLIER = Decimal("60.00")
_CENT = Decimal("0.01")


def _outcome(response: str) -> str:
    """'accepted', 'rejected', or '' when the response is unclear, negated or both."""
    first = re.split(r"\band\b", response, maxsplit=1, flags=re.IGNORECASE)[0]
    if _NEGATION.search(first) or _QUALIFIED.search(response):
        return ""
    accept, reject = bool(_ACCEPT.search(first)), bool(_REJECT.search(first))
    if accept == reject:
        return ""
    return "accepted" if accept else "rejected"


def _computed_rule(criterion: Criterion) -> tuple[str, str] | None:
    """(comparison, outcome) for a single, positive condition on a computed refund limit."""
    condition = criterion.condition
    if not condition or not _REFUND_SUBJECT.search(condition) or _NEGATION.search(condition):
        return None
    match = _COMPUTED_RULE.search(condition)
    # "and"/"or" outside the comparison ("less than or equal to") makes it a compound condition.
    if not match or _COMPOUND.search(condition[:match.start()] + " " + match.group("limit")):
        return None
    if not _COMPUTED_LIMIT.fullmatch(match.group("limit").strip().rstrip(".")
                                                  .removesuffix(" exactly").strip()):
        return None
    outcome = _outcome(criterion.response)
    if not outcome:
        return None
    kind = match.group("kind").lower()
    if re.fullmatch(_ABOVE, kind, re.IGNORECASE):
        return "above", outcome
    if re.fullmatch(_WITHIN, kind, re.IGNORECASE):
        return "within", outcome
    return "equal", outcome


def _testability_problem(response: str) -> str:
    timing = re.search(
        r"\bwithin\s+\d+(?:\.\d+)?\s*(?:milliseconds?|seconds?|minutes?)\b", response, re.IGNORECASE
    )
    # The question names the vague word so a reviewer can see what to fix. The word comes from
    # the fixed lists below (lower-cased), never copied from the ticket text.
    vague = re.search(
        r"\b(?:appropriately|properly|nicely|nice|securely|efficiently)\b", response, re.IGNORECASE
    ) or (None if timing else re.search(r"\b(?:fast|quickly)\b", response, re.IGNORECASE))
    if vague:
        return f"The expected outcome uses subjective or unmeasured language ('{vague.group().lower()}')."
    if re.fullmatch(
        r"(?:handle|process|manage|support) (?:it|them|the request)", response, re.IGNORECASE
    ):
        return "The expected observable outcome is unspecified."
    return ""


_ZERO_LIMIT = re.compile(
    r"\b(?:refund\s+)?amount\s+is\s+(?:zero\s+or\s+(?:negative|less)|negative\s+or\s+zero"
    r"|(?:less\s+than\s+or\s+equal\s+to|at\s+most)\s+(?:zero|0(?:\.00)?)\b)"
    r"|\b(?:refund\s+)?amount\s*<=\s*0(?:\.00)?(?![\d.])",
    re.IGNORECASE,
)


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

    # A zero limit ("a refund amount is zero or negative") is a money limit too: 0.01 below, at
    # and above zero. Only the rule's own side is known: -0.01 and 0.00 fall under it.
    if _ZERO_LIMIT.search(text):
        for formatted in ("-0.01", "0.00", "0.01"):
            if formatted not in criterion.boundary_values:
                criterion.boundary_values.append(formatted)

    criterion.comparators = re.findall(rf"\b(?:{_COMPARISON})\b", text.lower())


def _extract_computed_boundaries(criterion: Criterion) -> None:
    """Single-refund scenarios for a computed refund limit, from the rule's parts."""
    rule = _computed_rule(criterion)
    if rule is None:
        return
    comparison, outcome = rule
    amount = _CAPTURED + _CENT if comparison == "above" else _CAPTURED
    criterion.boundary_scenarios.append(
        {"captured": str(_CAPTURED), "refunds": [str(amount)], "expected": [outcome]}
    )
    if outcome == "accepted" and comparison in {"within", "equal"}:
        # Three refunds of 0.10 against a 0.30 capture: float arithmetic leaves 0.30 - 0.20 a
        # hair under 0.10 and wrongly rejects the third; Decimal accepts all three.
        criterion.boundary_scenarios.append(
            {"captured": "0.30", "refunds": ["0.10"] * 3, "expected": ["accepted"] * 3}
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
        return criterion

    criterion.problem = "Criterion does not follow a recognized EARS pattern."
    return criterion


def parse_all(criteria: list[str]) -> list[Criterion]:
    """Parse all criteria and assign sequential identifiers.

    Cross-criterion rules: the cumulative scenario (earlier refund accepted, the next one cent
    over the remainder rejected) needs a rule that accepts refunds within the limit. Assumed
    scenarios are dropped when another refund rule could change their outcome: a fixed money
    limit on refunds, or two rules that contradict each other."""
    parsed = [parse_criterion(index, text) for index, text in enumerate(criteria, start=1)]
    rules = {c.id: _computed_rule(c) for c in parsed}
    computed = {cid: rule for cid, rule in rules.items() if rule}
    # A positive fixed limit (e.g. "over $50") could change the scenarios' outcomes; the zero
    # limit of a "zero or negative" rule cannot, since every scenario refund is positive.
    fixed_refund_limit = any(
        _REFUND_SUBJECT.search(c.text) and any(Decimal(v) > _CENT for v in c.boundary_values)
        for c in parsed
    )
    outcomes = {}
    for comparison, outcome in computed.values():
        side = "above" if comparison == "above" else "within"
        outcomes.setdefault(side, set()).add(outcome)
    contradictory = any(len(found) > 1 for found in outcomes.values())
    if fixed_refund_limit or contradictory:
        for criterion in parsed:
            if criterion.id in computed:
                criterion.boundary_scenarios.clear()
        return parsed
    accepts_within = any(rule[0] in {"within", "equal"} and rule[1] == "accepted"
                         for rule in computed.values())
    if accepts_within:
        for criterion in parsed:
            if computed.get(criterion.id) == ("above", "rejected"):
                criterion.boundary_scenarios.append({
                    "captured": str(_CAPTURED),
                    "refunds": [str(_EARLIER), str(_CAPTURED - _EARLIER + _CENT)],
                    "expected": ["accepted", "rejected"],
                })
    return parsed


def clarification_questions(criteria: list[Criterion]) -> list[str]:
    """Return clarification questions for untestable criteria."""
    return [
        f"{criterion.id}: {criterion.problem} What observable behavior should be tested?"
        for criterion in criteria
        if not criterion.testable
    ]
