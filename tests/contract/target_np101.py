"""NP-101 (partial refunds) for the real Target_Repo, for T2.4.4 (run locally only).

The class target repository is private, and Test-Repo keeps none of its code (see
tests/fixtures/README.md). So the Builder's NP-101 change is stored here as Team 3's own lines,
inserted at three anchors in the target's ``app.py``; the anchors are the only target text
named here. A correct and a seeded change differ in one operator, as in tests/fixtures: the
seeded one rejects a refund of exactly the remaining balance with 422.

If the target's ``app.py`` changes so that an anchor is missing or appears twice, ``apply``
raises ``AnchorMissing`` and the test fails with that message, instead of testing something else.
"""

from __future__ import annotations

from pathlib import Path

VARIANTS = ("correct", "seeded")

# Anchor in the target -> Team 3's lines inserted after it (or before it, for "before").
_ROUTE_ANCHOR = '    capture_path = re.compile(r"^/payments/([^/]+)/capture$")\n'
_ROUTE = '    refund_path = re.compile(r"^/payments/([^/]+)/refunds$")\n'

_DISPATCH_ANCHOR = "    def do_POST(self):\n        path = urlsplit(self.path).path\n"
_DISPATCH = (
    "        refund_match = self.refund_path.fullmatch(path)\n"
    "        if refund_match:\n"
    "            self.refund(refund_match.group(1))\n"
    "            return\n"
)

_HANDLER_BEFORE = "    def do_GET(self):\n"
_HANDLER = '''    def refund(self, payment_id):
        payment = self.payments.get(payment_id)
        if payment is None:
            self._send_json(404, {"error": "payment not found"})
            return
        if payment["status"] != "captured":
            self._send_json(409, {"error": "only captured payments can be refunded"})
            return
        payload = self._read_json()
        if payload is None:
            return
        amount = payload.get("amount")
        if isinstance(amount, bool) or not isinstance(amount, (int, float)) or not amount > 0:
            self._send_json(422, {"error": "refund amount must be positive"})
            return
        refunded = payment.get("refunded", 0.0)
        remaining = round(payment["amount"] - refunded, 2)
        if amount {comparison} remaining:
            self._send_json(422, {"error": "refund exceeds the refundable balance"})
            return
        payment["refunded"] = round(refunded + amount, 2)
        self._send_json(201, {"payment_id": payment_id, "amount": amount,
                              "refundable_balance": round(remaining - amount, 2)})

'''

# The Builder's own tests for its change (Team 3's code): the branches the criteria do not cover.
BUILDER_TESTS = '''import unittest

from test_api import PaymentApiTests


class RefundRouteTests(PaymentApiTests):
    def test_refund_of_unknown_payment_is_not_found(self):
        status, _ = self.request("POST", "/payments/missing/refunds", {"amount": 1})
        self.assertEqual(status, 404)

    def test_refund_before_capture_conflicts(self):
        _, created = self.request("POST", "/payments", {"amount": 10, "currency": "USD"})
        status, _ = self.request("POST", f"/payments/{created['id']}/refunds", {"amount": 1})
        self.assertEqual(status, 409)


if __name__ == "__main__":
    unittest.main()
'''


class AnchorMissing(Exception):
    """The target's app.py no longer has the shape this change was written for."""


def apply(repo: Path, variant: str) -> None:
    """Write the Builder's NP-101 change into ``repo`` (a throwaway copy), uncommitted."""
    if variant not in VARIANTS:
        raise ValueError(f"variant must be one of {VARIANTS}, got {variant!r}")
    app = Path(repo) / "app.py"
    text = app.read_bytes().decode("utf-8").replace("\r\n", "\n")
    text = _insert(text, _ROUTE_ANCHOR, _ROUTE, after=True)
    text = _insert(text, _DISPATCH_ANCHOR, _DISPATCH, after=True)
    handler = _HANDLER.replace("{comparison}", ">" if variant == "correct" else ">=")
    text = _insert(text, _HANDLER_BEFORE, handler, after=False)
    app.write_bytes(text.encode("utf-8"))
    (Path(repo) / "tests" / "test_refunds.py").write_bytes(BUILDER_TESTS.encode("utf-8"))


def _insert(text: str, anchor: str, lines: str, *, after: bool) -> str:
    count = text.count(anchor)
    if count != 1:
        raise AnchorMissing(f"Target_Repo app.py: expected the anchor once, found it {count} times: {anchor!r}")
    return text.replace(anchor, anchor + lines if after else lines + anchor)
