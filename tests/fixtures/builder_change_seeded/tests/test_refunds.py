import unittest

from test_api import ApiTestCase


class RefundTests(ApiTestCase):
    def captured_payment(self, amount):
        _, payment = self.call("POST", "/payments", {"amount": amount, "currency": "USD"})
        self.call("POST", f"/payments/{payment['id']}/capture")
        return payment["id"]

    def test_partial_refund_is_accepted(self):
        pid = self.captured_payment(100)
        status, body = self.call("POST", f"/payments/{pid}/refunds", {"amount": 30})
        self.assertEqual(status, 201)
        self.assertEqual(body["refundable_balance"], 70)

    def test_refund_above_captured_is_rejected(self):
        pid = self.captured_payment(100)
        status, _ = self.call("POST", f"/payments/{pid}/refunds", {"amount": 150})
        self.assertEqual(status, 422)


if __name__ == "__main__":
    unittest.main()
