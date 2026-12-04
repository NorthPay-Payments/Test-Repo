"""Tiny stand-in for the NorthPay Sandbox API domain layer (synthetic, for Tester demos)."""

from decimal import Decimal


class PaymentError(Exception):
    status_code = 422


def capture(authorized: Decimal, amount: Decimal) -> Decimal:
    if amount <= 0 or amount > authorized:
        raise PaymentError("invalid capture amount")
    return amount
