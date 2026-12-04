from decimal import Decimal

import pytest

from northpay.payments import PaymentError, capture


def test_capture_within_authorization():
    assert capture(Decimal("100.00"), Decimal("40.00")) == Decimal("40.00")


def test_capture_above_authorization_is_rejected():
    with pytest.raises(PaymentError):
        capture(Decimal("100.00"), Decimal("100.01"))
