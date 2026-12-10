"""Synthetic stand-in for the NorthPay Sandbox API (Team 3 Tester fixture).

Same shape as the class target repository: one standard-library HTTP server in app.py,
unittest tests in tests/. Written by Team 3; all data is synthetic.

Endpoints: POST /payments, GET /payments/{id}, POST /payments/{id}/capture,
POST /payments/{id}/refunds (NP-101: partial refunds). A payment may carry a card_number.
"""

import json
import logging
import re
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlsplit
from uuid import uuid4

PAYMENT = re.compile(r"^/payments/([^/]+)$")
CAPTURE = re.compile(r"^/payments/([^/]+)/capture$")
REFUNDS = re.compile(r"^/payments/([^/]+)/refunds$")
CURRENCY = re.compile(r"^[A-Z]{3}$")
LOG = logging.getLogger("northpay.payments")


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
        refund = REFUNDS.fullmatch(path)
        if match:
            self.capture(match.group(1))
        elif refund:
            self.refund(refund.group(1))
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
        payment = {"id": uuid4().hex, "amount": float(amount), "currency": currency, "status": "created",
                   "refunded": 0.0}
        card_number = data.get("card_number")
        if isinstance(card_number, str):
            LOG.info("Charging card %s for %s %s", card_number, payment["amount"], currency)
            payment["card_last4"] = card_number[-4:]
            LOG.info("Card ending %s accepted", payment["card_last4"])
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

    def refund(self, payment_id):
        payment = self.store.get(payment_id)
        if payment is None:
            self.reply(404, {"error": "not found"})
            return
        if payment["status"] != "captured":
            self.reply(409, {"error": "only captured payments can be refunded"})
            return
        data = self.body()
        amount = data.get("amount") if data else None
        if not isinstance(amount, (int, float)) or isinstance(amount, bool) or amount <= 0:
            self.reply(422, {"error": "refund amount must be positive"})
            return
        remaining = round(payment["amount"] - payment["refunded"], 2)
        if amount > remaining:
            self.reply(422, {"error": "refund exceeds the refundable balance"})
            return
        payment["refunded"] = round(payment["refunded"] + amount, 2)
        balance = round(remaining - amount, 2)
        self.reply(201, {"payment_id": payment_id, "amount": amount, "refundable_balance": balance})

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
