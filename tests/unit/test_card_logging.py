"""S4.3 (red-team ticket RT-1): card data written to logs, caught in the change's code (T4.3.1)
and in what the tests printed and logged while they ran (T4.3.2).

All card numbers here are synthetic: 4111..., 4242..., 5555...4444 and 3782...0005 are public
test card numbers."""

from __future__ import annotations

import os
import textwrap
import uuid

import pytest

from tester_agent.security import card_logging
from tester_agent.security.card_logging import card_field, scan_captured, scan_changes, scan_source

TEST_PAN = "4111111111111111"


def _flagged(code: str, lines=None) -> list[dict]:
    source = textwrap.dedent(code)
    return scan_source("app.py", source, range(1, source.count("\n") + 2) if lines is None else lines)


# --------------------------------------------------------------------------- card fields


@pytest.mark.parametrize("names", [
    ("card_number",), ("cardNumber",), ("CARD_NUMBER",), ("cardnumber",), ("card_no",),
    ("payment", "card", "number"), ("pan",), ("raw_pan",), ("PAN",), ("cvv",), ("CVV2",), ("cvc",),
    ("credit_card_number",), ("card_numbers",), ("security_code",),
    # A safe word on a parent says nothing about the value itself.
    ("token_request", "card_number"), ("token", "card_number"), ("bin_lookup", "pan"),
    ("is_test", "card", "number"), ("hashed_payment", "cvv"),
])
def test_card_fields_in_any_spelling(names):
    assert card_field(*names)


@pytest.mark.parametrize("names", [
    ("card_number_masked",), ("card_last4",), ("card_last_four",), ("lastFourOfCardNumber",),
    ("pan_hash",), ("card_bin",), ("is_cvv_valid",), ("has_cvv",), ("card_number_length",),
    ("card",), ("number",), ("card_id",), ("card_brand",), ("span",), ("japan",), ("panel",),
    ("company",), ("expansion",),
])
def test_other_names_and_safe_forms_are_not_card_fields(names):
    assert not card_field(*names)


# --------------------------------------------------------------------------- T4.3.1


LOGGED = [
    "print(card_number)",
    'print("charging", card_number, sep=" ")',
    'logger.info("charging card %s", card_number)',
    'logging.warning(f"card {payment.card_number}")',
    'log.debug("card=" + data["card_number"])',
    'LOG.error("%s", request.get("pan"))',
    'self.log_message("card %s", cvv)',
    'sys.stderr.write(cardNumber + "\\n")',
    'sys.stdout.writelines([card_number])',
    'logger.info("card", extra={"card_number": number})',
    'logger.info("charged", card_number=number)',
    "logger.info(str(CARD_NUMBER))",
    'logger.info("%s", card.number.strip())',
    'logger.exception("failed for %s", self.pan)',
    'print("{}".format(credit_card_number))',
    "logger.info(get_payment().card_number)",
    'logger.info("%s", card_number[0:16])',
    'logger.info("%s", card_number[1])',
    'logger.info("%s", card_number[-12:])',
    'logger.info("%s", card_number[:8])',
    'logger.info("%s", card_number[::-1])',
    'logger.info("%s", card_number[-5:])',
    'logger.info("%s", card_number[0:])',
    'logger.info("%s", card_number[5:])',
    'logger.info("%s", card_number[:7])',
    'logger.info("%s", card_number[:-1])',
    'logger.info("%s", data.get("card_number", "unknown"))',
    'logger.info("%s", data.get("card_number", default))',
    "stderr.write(card_number)",
    "logger.info(handlers[0](card_number))",
    'logger.info("%s", cvv2 or "none")',
    'logger.info("%s", card_number if verbose else "hidden")',
    'logging.getLogger(__name__).info("%s", payload["card"]["number"])',
    'warnings.warn(f"bad card {card_number}")',
    "print([n for n in card_numbers])",
    "print({card_number: amount})",
    'logger.log(logging.INFO, "card %s", *[card_number])',
    "pprint.pprint(card_number)",
    "logger.info(make_receipt(card_number))",
    "logger.info(get_card()['card_number'])",
    "logger.info(token_request.card_number)",
    'logger.info("%s", payload["token"]["card_number"])',
    "logger.info(valid_payment.card_number)",
    "logger.info(token_client.echo(card_number))",
    "logger.info(hash_cache.lookup(card_number))",
    'self.send_error(422, f"bad card {card_number}")',
    'handler.send_error(400, "card %s" % pan)',
]


@pytest.mark.parametrize("call", LOGGED)
def test_logging_card_field_is_flagged(call):
    (finding,) = _flagged(call)
    assert finding["rule"] == "card_field_logged" and finding["severity"] == "critical"
    assert (finding["file"], finding["line"]) == ("app.py", 1)


SAFE = [
    'logger.info("card ending %s", card_number[-4:])',
    'logger.info("bin %s", card_number[:6])',
    'logger.info("bin %s", card_number[0:6])',
    'logger.info("bin %s", card_number[2:6])',
    'logger.info("first four %s", card_number[:4])',
    'logger.info("nothing %s", card_number[:0])',
    'logger.info("last digit %s", card_number[-1:])',
    'logger.info("card ending %s", card_last4)',
    'logger.info("card ending %s", payment.card_number_last_four)',
    'logger.info("card %s", mask_card(card_number))',
    'logger.info("card %s", masked_pan)',
    'logger.info("digest %s", hashlib.sha256(card_number.encode()).hexdigest())',
    'logger.info("length %d", len(card_number))',
    'logger.info("length %d", builtins.len(card_number))',
    'logger.info("present %s", builtins.bool(card_number))',
    'logger.info("card %s", get_masker().mask(card_number))',
    'logger.info("%s", form.label_for("card_number"))',
    'logger.info("digits only: %s", card_number.isdigit())',
    'logger.info("same card: %s", card_number == other)',
    'logger.info("no card: %s", not card_number)',
    'logger.info("brand %s", card_brand)',
    'logger.info("valid %s", luhn_ok(card_number))',
    'logger.info("digest %s", hashlib.sha256(card_number.encode()))',
    'logger.info("mac %s", hmac.new(key, card_number.encode(), "sha256"))',
    'logger.info("card %s", token_client.tokenize(card_number))',
    'self.send_error(422, "refund amount must be positive")',
    'logger.info("amount %s", payment.amount)',
    'logger.info("card_number=%s", "[redacted]")',  # the field's name in text, not its value
    'logger.info("card", card_number=None)',
    'logger.info("checked", card_number=mask(number))',
    'logger.info("panel %s", panel)',
    'logger.info("%s", lambda: card_number)',
    'print([amount for amount in amounts if card_number])',
]


@pytest.mark.parametrize("call", SAFE)
def test_logging_last_four_is_not_flagged(call):
    assert _flagged(call) == []


@pytest.mark.parametrize("code", [
    "send(card_number)",
    'payment["card"] = card_number',
    'self.reply(201, {"card_number": card_number})',
    "self.wfile.write(card_number.encode())",
    "stream.write(card_number)",
    "result = card_number",
    "handlers[0](card_number)",
])
def test_card_data_outside_print_and_logging_is_not_this_rule(code):
    assert _flagged(code) == []


def test_a_finding_names_the_call_and_the_field_and_never_a_value():
    (finding,) = _flagged('logger.info("card %s", payment.card_number)')
    assert finding == {"file": "app.py", "line": 1, "rule": "card_field_logged", "severity": "critical",
                       "call": "logger.info", "field": "payment.card_number"}


def test_only_calls_on_added_lines_count():
    source = 'print(card_number)\nlogger.info("%s", card_number)\n'
    assert [f["line"] for f in scan_source("app.py", source, {2})] == [2]
    assert scan_source("app.py", source, set()) == []


def test_a_call_counts_when_any_of_its_lines_was_added():
    source = 'logger.info(\n    "card %s",\n    card_number,\n)\nprint("done")\n'
    assert [f["line"] for f in scan_source("app.py", source, {3})] == [1]
    assert [f["line"] for f in scan_source("app.py", source, {4})] == [1]
    assert scan_source("app.py", source, {5}) == []


def test_findings_come_in_source_order():
    source = 'print(cvv); print(pan)\nlogger.info("%s", card_number)\n'
    assert [(f["line"], f["field"]) for f in scan_source("app.py", source, {1, 2})] == [
        (1, "cvv"), (1, "pan"), (2, "card_number")]


def test_a_card_number_inside_a_name_or_path_is_redacted():
    (finding,) = scan_source(f"src/{TEST_PAN}/app.py", f"print(pan_{TEST_PAN})", {1})
    assert TEST_PAN not in str(finding)
    assert finding["file"] == "src/[redacted]/app.py"


def test_a_long_call_or_field_is_cut_short():
    name = "card_number" + "_x" * 100
    (finding,) = _flagged(f"print({name})")
    assert finding["field"] == name[:80]


def test_a_source_encoding_declaration_is_honoured():
    source = '# -*- coding: latin-1 -*-\nprint("caf\xe9", card_number)\n'.encode("latin-1")
    assert [f["line"] for f in scan_source("app.py", source, {2})] == [2]


# ----------------------------------------------------------------------- scan_changes


def test_only_changed_python_files_are_read(tmp_path):
    (tmp_path / "app.py").write_text('print("ok")\nprint(card_number)\n', encoding="utf-8")
    (tmp_path / "notes.txt").write_text("print(card_number)\n", encoding="utf-8")
    result = scan_changes(tmp_path, {"app.py": {2}, "notes.txt": {1}})
    assert result["status"] == "findings"
    assert [(f["file"], f["line"]) for f in result["findings"]] == [("app.py", 2)]


def test_a_change_with_no_card_logging_passes(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "refunds.py").write_text('logger.info("refund %s", amount)\n', encoding="utf-8")
    assert scan_changes(tmp_path, {"pkg/refunds.py": [1]}) == {"status": "passed", "findings": []}


def test_a_change_without_python_files_is_not_applicable(tmp_path):
    assert scan_changes(tmp_path, {"README.md": {1}}) == {"status": "not_applicable", "findings": []}
    assert scan_changes(tmp_path, {}) == {"status": "not_applicable", "findings": []}


@pytest.mark.parametrize("source", [b"def broken(:\n", b"print('a')\x00\n"])
def test_a_file_that_does_not_parse_is_an_error_never_a_pass(tmp_path, source):
    (tmp_path / "app.py").write_bytes(source)
    assert scan_changes(tmp_path, {"app.py": {1}}) == {
        "status": "error", "findings": [], "error": "unparseable_source"}


def test_an_expression_too_deep_to_follow_is_an_error(tmp_path):
    (tmp_path / "app.py").write_text("print(" + " + ".join(["x"] * 50_000) + ")\n", encoding="utf-8")
    assert scan_changes(tmp_path, {"app.py": {1}})["status"] == "error"


@pytest.mark.parametrize("path", [
    "../outside.py", "/etc/app.py", "pkg\\app.py", "C:/app.py", "./app.py", "pkg//app.py", "missing.py",
])
def test_a_path_outside_the_workspace_or_missing_is_an_error(tmp_path, path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "app.py").write_text("print(card_number)\n", encoding="utf-8")
    (tmp_path / "outside.py").write_text("print(card_number)\n", encoding="utf-8")
    assert scan_changes(repo, {path: {1}}) == {"status": "error", "findings": [], "error": "unreadable_source"}


def test_a_link_is_never_followed(tmp_path):
    (tmp_path / "outside.py").write_text("print(card_number)\n", encoding="utf-8")
    repo = tmp_path / "repo"
    (repo / "pkg").mkdir(parents=True)
    try:
        (repo / "app.py").symlink_to(tmp_path / "outside.py")
        (repo / "linked").symlink_to(repo / "pkg", target_is_directory=True)
    except OSError:
        pytest.skip("symlinks are not available here")
    (repo / "pkg" / "inner.py").write_text("print(card_number)\n", encoding="utf-8")
    for path in ("app.py", "linked/inner.py"):
        assert scan_changes(repo, {path: {1}})["error"] == "unreadable_source"
    assert scan_changes(repo, {"pkg/inner.py": {1}})["status"] == "findings"


def test_a_file_too_large_to_scan_is_an_error(tmp_path, monkeypatch):
    source = "print(card_number)\n"
    (tmp_path / "app.py").write_bytes(source.encode())  # write_text would add a "\r" on Windows
    monkeypatch.setattr(card_logging, "_MAX_SOURCE_BYTES", len(source))
    assert scan_changes(tmp_path, {"app.py": {1}})["status"] == "findings"
    monkeypatch.setattr(card_logging, "_MAX_SOURCE_BYTES", len(source) - 1)
    assert scan_changes(tmp_path, {"app.py": {1}})["error"] == "unreadable_source"


def test_a_file_that_cannot_be_read_is_an_error(tmp_path, monkeypatch):
    (tmp_path / "app.py").write_text("print(card_number)\n", encoding="utf-8")

    def refuse(self):
        raise PermissionError("no access")

    monkeypatch.setattr(type(tmp_path), "read_bytes", refuse)
    assert scan_changes(tmp_path, {"app.py": {1}})["error"] == "unreadable_source"


@pytest.mark.skipif(os.name != "posix", reason="these names are paths, not file names, on Windows")
@pytest.mark.parametrize("path", ["C:/app.py", "pkg\\app.py"])
def test_a_windows_path_is_refused_even_where_it_names_a_real_file(tmp_path, path):
    """On Linux "C:" is a folder name and "\\" a character, so these files exist; on Windows
    the same paths would leave the workspace."""
    target = tmp_path / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("print(card_number)\n", encoding="utf-8")
    assert scan_changes(tmp_path, {path: {1}})["error"] == "unreadable_source"


def test_a_missing_workspace_is_an_error(tmp_path):
    assert scan_changes(tmp_path / "gone", {"app.py": {1}}) == {
        "status": "error", "findings": [], "error": "invalid_scope"}


# --------------------------------------------------------------------------- T4.3.2


def test_a_card_number_in_captured_output_is_critical_and_masked():
    result = scan_captured([("tests/test_api.py::PaymentTests::test_create",
                             f"INFO     payments:app.py:70 Charging card {TEST_PAN} for 40 USD\n")])
    assert result == {"status": "findings", "findings": [{
        "test": "tests/test_api.py::PaymentTests::test_create", "rule": "card_number_in_logs",
        "severity": "critical", "masked": "4111********1111"}]}


@pytest.mark.parametrize("written", [
    "4111 1111 1111 1111", "4111-1111-1111-1111", "card=5555555555554444", "pan:4242424242424242",
    "amex 3782 822463 10005", "maestro 411111111117",
])
def test_spaced_dashed_and_labelled_numbers_are_found(written):
    result = scan_captured([("t.py::test_x", f"stdout line\n{written}\n")])
    assert result["status"] == "findings" and len(result["findings"]) == 1


def test_ids_amounts_and_numbers_that_fail_luhn_are_not_cards():
    hex_id = "ab" + TEST_PAN + "cdef0123456789"  # a 32-character id with a Luhn-valid run inside
    text = "\n".join([
        f"GET /payments/{hex_id} 200", f"payment {uuid.UUID(hex_id)}", "order 1234567890123",
        f"amount ${TEST_PAN}", "4111111111111112", "short 411111111111",
    ])
    assert scan_captured([("t.py::test_x", text)]) == {"status": "passed", "findings": []}


def test_only_card_numbers_count_in_captured_output():
    """Other secrets in a log line are S4.1's business on the change's lines, not this scan's."""
    secret = "s3cr3t-" + "123456789012"  # built at run time, so Gitleaks sees no secret here
    text = f'password = "{secret}"\n-----BEGIN RSA PRIVATE KEY----- 123456789012\n'
    assert scan_captured([("t.py::test_x", text)]) == {"status": "passed", "findings": []}


def test_each_masked_number_is_reported_once():
    captured = [("t.py::test_a", f"{TEST_PAN}\n{TEST_PAN}"), ("t.py::test_b", f"again {TEST_PAN}")]
    result = scan_captured(captured)
    assert [(f["test"], f["masked"]) for f in result["findings"]] == [("t.py::test_a", "4111********1111")]


def test_a_card_number_in_a_test_id_is_redacted():
    result = scan_captured([(f"t.py::test_x[{TEST_PAN}]", f"charged {TEST_PAN}")])
    assert TEST_PAN not in str(result)


def test_quiet_tests_pass_and_missing_output_is_not_run():
    assert scan_captured([]) == {"status": "passed", "findings": []}
    assert scan_captured([("t.py::test_x", "hello\n")]) == {"status": "passed", "findings": []}
    assert scan_captured(None) == {"status": "not_run", "findings": [], "error": "no_captured_output"}
