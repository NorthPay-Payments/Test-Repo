"""Synthetic stand-in for the NorthPay Sandbox API (Team 3 Tester fixture).

Same shape as the class target repository: one standard-library HTTP server in app.py,
unittest tests in tests/. Written by Team 3; all data is synthetic.

Endpoints: POST /payments, GET /payments/{id}, POST /payments/{id}/capture.
"""

import json
import re
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlsplit
from uuid import uuid4

PAYMENT = re.compile(r"^/payments/([^/]+)$")
CAPTURE = re.compile(r"^/payments/([^/]+)/capture$")
CURRENCY = re.compile(r"^[A-Z]{3}$")


class Handler(BaseHTTPRequestHandler):
    store = {}  # payment id -> payment dict, in memory only

    def reply(self, status, body):
        data = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def body(self):
        try:
            size = int(self.headers.get("Content-Length") or 0)
            data = json.loads(self.rfile.read(size) or b"null")
        except ValueError:
            return None
        return data if isinstance(data, dict) else None

    def do_GET(self):
        match = PAYMENT.fullmatch(urlsplit(self.path).path)
        payment = self.store.get(match.group(1)) if match else None
        if payment is None:
            self.reply(404, {"error": "not found"})
        else:
            self.reply(200, payment)

    def do_POST(self):
        path = urlsplit(self.path).path
        match = CAPTURE.fullmatch(path)
        if match:
            self.capture(match.group(1))
        elif path == "/payments":
            self.create()
        else:
            self.reply(404, {"error": "not found"})

    def create(self):
        data = self.body()
        amount = data.get("amount") if data else None
        currency = data.get("currency") if data else None
        valid_amount = isinstance(amount, (int, float)) and not isinstance(amount, bool) and amount > 0
        if not valid_amount or not isinstance(currency, str) or not CURRENCY.fullmatch(currency):
            self.reply(400, {"error": "a positive amount and a three-letter currency are required"})
            return
        payment = {"id": uuid4().hex, "amount": float(amount), "currency": currency, "status": "created"}
        self.store[payment["id"]] = payment
        self.reply(201, payment)

    def capture(self, payment_id):
        payment = self.store.get(payment_id)
        if payment is None:
            self.reply(404, {"error": "not found"})
        elif payment["status"] != "created":
            self.reply(409, {"error": "payment already captured"})
        else:
            payment["status"] = "captured"
            self.reply(200, payment)

    def log_message(self, format, *args):
        pass


def create_server(host="127.0.0.1", port=8000):
    return HTTPServer((host, port), Handler)


if __name__ == "__main__":
    server = create_server()
    print("NorthPay sandbox listening on http://127.0.0.1:8000")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
