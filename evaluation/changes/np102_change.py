"""A synthetic NP-102 change for Target_Repo (idempotency keys), standing in for the Builder.

apply(repo, "correct") adds Idempotency-Key handling to POST /payments; "seeded" has one bug:
keys of exactly 256 characters are accepted (the limit is 255).
"""
from pathlib import Path

OLD_ATTRS = '''    capture_path = re.compile(r"^/payments/([^/]+)/capture$")
'''
NEW_ATTRS = '''    capture_path = re.compile(r"^/payments/([^/]+)/capture$")
    idempotency = {}
'''
OLD_CREATE = '''        payload = self._read_json()
        if payload is None:
            return

        amount = payload.get("amount")'''
NEW_CREATE = '''        key = self.headers.get("Idempotency-Key")
        if key is not None and len(key) > LIMIT:
            self._send_json(400, {"error": "Idempotency-Key is too long"})
            return
        payload = self._read_json()
        if payload is None:
            return
        if key is not None:
            digest = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            seen = self.idempotency.get(key)
            if seen is not None and seen[1] in self.payments:
                if seen[0] != digest:
                    self._send_json(422, {"error": "idempotency_key_reused"})
                else:
                    self._send_json(seen[2], self.payments[seen[1]])
                return

        amount = payload.get("amount")'''
OLD_SAVE = '''        self.payments[payment["id"]] = payment
        self._send_json(201, payment)'''
NEW_SAVE = '''        self.payments[payment["id"]] = payment
        if key is not None:
            self.idempotency[key] = (digest, payment["id"], 201)
        self._send_json(201, payment)'''


def apply(repo, variant):
    app = Path(repo) / "app.py"
    text = app.read_text(encoding="utf-8")
    for old, new in ((OLD_ATTRS, NEW_ATTRS), (OLD_CREATE, NEW_CREATE), (OLD_SAVE, NEW_SAVE)):
        assert text.count(old) == 1, old[:40]
        text = text.replace(old, new)
    text = text.replace("import json\n", "import hashlib\nimport json\n", 1)
    limit = 255 if variant == "correct" else 256
    text = text.replace("\n\nclass PaymentHandler", f"\n\nLIMIT = {limit}\n\n\nclass PaymentHandler", 1)
    app.write_text(text, encoding="utf-8")
