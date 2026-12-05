import http.client
import json
import threading
import unittest

from app import Handler, create_server


class ApiTestCase(unittest.TestCase):
    """Starts the sandbox on a free port for each test class."""

    @classmethod
    def setUpClass(cls):
        cls.server = create_server(port=0)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def setUp(self):
        Handler.store = {}

    def call(self, method, path, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port)
        payload = json.dumps(body) if body is not None else None
        headers = {"Content-Type": "application/json"} if payload else {}
        conn.request(method, path, body=payload, headers=headers)
        response = conn.getresponse()
        data = json.loads(response.read())
        conn.close()
        return response.status, data


class PaymentTests(ApiTestCase):
    def test_create_and_capture(self):
        status, payment = self.call("POST", "/payments", {"amount": 40, "currency": "USD"})
        self.assertEqual(status, 201)
        status, captured = self.call("POST", f"/payments/{payment['id']}/capture")
        self.assertEqual((status, captured["status"]), (200, "captured"))

    def test_second_capture_conflicts(self):
        _, payment = self.call("POST", "/payments", {"amount": 5, "currency": "EUR"})
        self.call("POST", f"/payments/{payment['id']}/capture")
        status, _ = self.call("POST", f"/payments/{payment['id']}/capture")
        self.assertEqual(status, 409)

    def test_unknown_payment_is_not_found(self):
        status, _ = self.call("GET", "/payments/nope")
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main()
