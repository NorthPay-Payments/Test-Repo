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


class CardTests(ApiTestCase):
    def test_payment_keeps_only_the_last_four_digits(self):
        card = "4" + "1" * 15  # Visa's public test card number
        status, payment = self.call("POST", "/payments", {"amount": 40, "currency": "USD", "card_number": card})
        self.assertEqual((status, payment["card_last4"]), (201, "1111"))
        self.assertNotIn("card_number", payment)


if __name__ == "__main__":
    unittest.main()
