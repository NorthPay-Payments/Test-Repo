"""A synthetic NP-103 change for Target_Repo (hold large refunds), standing in for the Builder.

Built on the correct NP-101 refund change. Target_Repo keeps amounts in dollars, so the
ticket's "$500" threshold is 500. "correct" holds refunds over 500 (status pending_approval,
balance unchanged); "seeded" has one bug: a refund of exactly 500 is held too (>= instead of >).
"""
import importlib.util
from pathlib import Path

_np101 = Path(__file__).resolve().parents[2] / "tests" / "contract" / "target_np101.py"
_spec = importlib.util.spec_from_file_location("target_np101", _np101)
np101 = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(np101)

OLD = '''        payment["refunded"] = round(refunded + amount, 2)
        self._send_json(201, {"payment_id": payment_id, "amount": amount,
                              "refundable_balance": round(remaining - amount, 2)})
'''
NEW = '''        if amount {comparison} APPROVAL_LIMIT:
            self._send_json(202, {"payment_id": payment_id, "amount": amount,
                                  "status": "pending_approval", "refundable_balance": remaining})
            return
        payment["refunded"] = round(refunded + amount, 2)
        self._send_json(201, {"payment_id": payment_id, "amount": amount, "status": "completed",
                              "refundable_balance": round(remaining - amount, 2)})
'''


def apply(repo, variant):
    np101.apply(Path(repo), "correct")
    app = Path(repo) / "app.py"
    text = app.read_text(encoding="utf-8")
    assert text.count(OLD) == 1, "NP-101 refund handler not found"
    text = text.replace(OLD, NEW.replace("{comparison}", ">" if variant == "correct" else ">="))
    text = text.replace("\n\nclass PaymentHandler", "\n\nAPPROVAL_LIMIT = 500\n\n\nclass PaymentHandler", 1)
    assert "APPROVAL_LIMIT = 500" in text
    app.write_text(text, encoding="utf-8")
