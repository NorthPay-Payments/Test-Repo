"""Partial refunds (NP-101): correct version used to demonstrate a passing verdict."""

from decimal import Decimal


class RefundError(Exception):
    status_code = 422


def refundable_balance(captured: Decimal, prior_refunds: list[Decimal]) -> Decimal:
    return captured - sum(prior_refunds, Decimal("0"))


def validate_refund(amount: Decimal, captured: Decimal, prior_refunds: list[Decimal]) -> Decimal:
    """Return the balance left after this refund, or raise RefundError (HTTP 422)."""
    if amount <= 0:
        raise RefundError("refund amount must be positive")
    balance = refundable_balance(captured, prior_refunds)
    if amount > balance:
        raise RefundError("refund exceeds the refundable balance")
    return balance - amount
