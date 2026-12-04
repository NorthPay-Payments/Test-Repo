from tester_agent.security import luhn_ok, mask, scan_line, scan_lines

# All values below are synthetic. 4111... is a well-known public test card number.
TEST_PAN = "4111111111111111"


def test_luhn():
    assert luhn_ok(TEST_PAN)
    assert not luhn_ok("4111111111111112")


def test_card_number_in_log_line_is_found_and_masked():
    found = scan_line("src/refunds.py", 7, f'logger.info("card=%s", "{TEST_PAN}")', set())
    assert [f.rule for f in found] == ["payment_card_number"]
    assert found[0].severity == "critical"
    assert TEST_PAN not in found[0].masked and found[0].masked.startswith("4111")


def test_spaced_card_number_is_found():
    assert scan_line("f.py", 1, "pan = '4111 1111 1111 1111'", set())


def test_non_luhn_numbers_and_amounts_are_ignored():
    assert scan_line("f.py", 1, "order_id = 1234567890123456", set()) == []
    assert scan_line("f.py", 1, 'amount = Decimal("1000000000000.00")', set()) == []


def test_credentials_and_keys():
    rules = {
        f.rule
        for line in [
            'API_KEY = "abcd1234efgh5678"',
            "aws = 'AKIAABCDEFGHIJKLMNOP'",
            "-----BEGIN RSA PRIVATE KEY-----",
        ]
        for f in scan_line("f.py", 1, line, set())
    }
    assert rules == {"hardcoded_credential", "aws_access_key", "private_key"}


def test_allowlist_is_exact_match():
    assert scan_line("f.py", 1, f"x = '{TEST_PAN}'", {TEST_PAN}) == []


def test_scan_lines_report_status():
    assert scan_lines({"a.py": {1: "x = 1"}}, [])["status"] == "passed"
    rep = scan_lines({"a.py": {3: f"x = '{TEST_PAN}'"}}, [])
    assert rep["status"] == "failed" and rep["findings"][0]["line"] == 3


def test_mask_short_values():
    assert mask("abc") == "***"
