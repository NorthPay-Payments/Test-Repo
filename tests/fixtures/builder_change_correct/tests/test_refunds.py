from decimal import Decimal

import pytest

from northpay.refunds import RefundError, validate_refund


def test_partial_refund_is_accepted():
    assert validate_refund(Decimal("30.00"), Decimal("100.00"), []) == Decimal("70.00")


def test_refund_above_captured_is_rejected():
    with pytest.raises(RefundError):
        validate_refund(Decimal("150.00"), Decimal("100.00"), [])
