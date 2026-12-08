import json
import os
import shutil
import subprocess

import pytest

from tester_agent.security import luhn_ok, mask, scan_git_history, scan_line, scan_lines

# All values below are synthetic. 4111... is a well-known public test card number.
TEST_PAN = "4111111111111111"

# Tests that run the real gitleaks binary. Skipped locally if it is missing; in CI
# (REQUIRE_GITLEAKS=1) they run and fail instead, so they can never be skipped silently.
needs_gitleaks = pytest.mark.skipif(
    shutil.which("gitleaks") is None and not os.environ.get("REQUIRE_GITLEAKS"),
    reason="actual gitleaks binary is not installed",
)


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


def test_card_with_multiple_spaces_is_found():
    assert scan_line("f.py", 1, "pan = '4111  1111 1111  1111'", set())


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


def test_allowlist_is_exact_match(tmp_path):
    fixture = tmp_path / "tests" / "fixtures" / "example.py"
    fixture.parent.mkdir(parents=True)
    fixture.write_text("", encoding="utf-8")
    assert scan_line("tests/fixtures/example.py", 1, f"x = '{TEST_PAN}'", {TEST_PAN}, repo_root=tmp_path) == []
    assert scan_line("tests/fixtures/example.py", 1, f"x = '{TEST_PAN}'", {TEST_PAN[:-1]}, repo_root=tmp_path)


@pytest.mark.parametrize("path", ["src/f.py", "logs/f.log", "tests/fixtures_evil/f.py", "tests/fixtures/../app.py", "../tests/fixtures/f.py", "/tests/fixtures/f.py", "tests/fixtures/output.log", "tests/fixtures/logs/run.txt"])
def test_allowlisted_card_outside_fixtures_is_flagged(path):
    assert scan_line(path, 1, f"x = '{TEST_PAN}'", {TEST_PAN})


def test_credential_findings_are_fully_masked():
    secret = "SyntheticSecretValue123456"
    found = scan_line("src/a.py", 9, f'password = "{secret}"', set())
    assert len(found) == 1 and found[0].severity == "critical"
    assert found[0].rule == "hardcoded_credential" and found[0].masked == "*" * len(secret)
    assert secret not in repr(found) and found[0].file == "src/a.py" and found[0].line == 9


@pytest.mark.parametrize("template", ['{{"password": "{}"}}', "{{'api_key': '{}'}}"])
def test_quoted_credential_keys_are_detected(template):
    secret = "SyntheticSecretValue123456"
    findings = scan_line("src/config.py", 5, template.format(secret), set())
    assert len(findings) == 1 and findings[0].masked == "*" * len(secret)
    assert secret not in repr(findings)


@pytest.mark.parametrize("name", ["client_secret", "db_password", "access_token", "MY_SERVICE_API_KEY"])
def test_prefixed_credential_names_are_detected(name):
    value = "SyntheticValue123456"
    assert scan_line("app.py", 1, f'{name}="{value}"', set())


def test_unquoted_configuration_literal_not_variable_reference():
    assert scan_line("config.env", 1, "CLIENT_SECRET=synthetic-value-123", set())
    assert not scan_line("app.py", 1, "client_secret = os.environ.get('CLIENT_SECRET')", set())
    assert not scan_line("app.py", 1, "client_secret = other_variable", set())


def test_local_finding_metadata_redacts_detected_value():
    secret = "SyntheticSecretValue123456"
    result = scan_lines({f"tests/{secret}.py": {1: f'password="{secret}"'}}, [])
    assert secret not in repr(result)


def test_local_finding_path_redacts_aws_key_unrelated_to_line():
    synthetic_key = "AKIAABCDEFGHIJKLMNOP"
    report = scan_lines({f"src/{synthetic_key}/app.py": {1: f"card={TEST_PAN}"}}, [])
    assert report["status"] == "findings" and synthetic_key not in repr(report)


def test_credential_allowlist_is_fixture_only(tmp_path):
    secret = "SyntheticSecretValue123456"
    line = f'api_key = "{secret}"'
    fixture = tmp_path / "tests" / "fixtures" / "case.py"
    fixture.parent.mkdir(parents=True)
    fixture.write_text("", encoding="utf-8")
    assert not scan_line("tests/fixtures/case.py", 1, line, {secret}, repo_root=tmp_path)
    assert scan_line("src/app.py", 1, line, {secret}, repo_root=tmp_path)


def test_allowlist_without_verified_repository_fails_closed():
    assert scan_line("tests/fixtures/example.py", 1, f"x = '{TEST_PAN}'", {TEST_PAN})


def test_symlinked_fixture_is_not_allowlisted(tmp_path):
    fixture = tmp_path / "tests" / "fixtures" / "example.py"
    fixture.parent.mkdir(parents=True)
    target = tmp_path / "source.py"
    target.write_text("", encoding="utf-8")
    try:
        fixture.symlink_to(target)
    except OSError:
        pytest.skip("symlink creation unavailable")
    assert scan_line("tests/fixtures/example.py", 1, f"x = '{TEST_PAN}'", {TEST_PAN}, repo_root=tmp_path)


def test_allowlist_does_not_apply_to_log_lines_in_fixtures():
    assert scan_line("tests/fixtures/example.py", 1, f'logger.info("{TEST_PAN}")', {TEST_PAN})
    assert scan_line("tests/fixtures/example.txt", 1, f"INFO card={TEST_PAN}", {TEST_PAN})


def test_scan_lines_never_contains_raw_credentials():
    secret = "SyntheticSecretValue123456"
    report = scan_lines({"app.py": {4: f'password = "{secret}"'}}, [])
    assert report["status"] == "findings" and secret not in repr(report)
    assert report["findings"][0]["line"] == 4


def test_gitleaks_missing_is_not_passed(tmp_path, monkeypatch):
    monkeypatch.setattr("tester_agent.security.secret_scan.shutil.which", lambda _: None)
    report = scan_git_history(tmp_path, "a" * 40)
    assert report["status"] == "not_run"


def test_gitleaks_failure_does_not_leak_subprocess_output(tmp_path, monkeypatch):
    secret = "SyntheticSecretValue123456"
    monkeypatch.setattr("tester_agent.security.secret_scan.shutil.which", lambda name: name)
    def fail(*args, **kwargs):
        raise subprocess.CalledProcessError(2, args[0], output=secret, stderr=secret)
    monkeypatch.setattr("tester_agent.security.secret_scan.subprocess.run", fail)
    report = scan_git_history(tmp_path, "a" * 40)
    assert report["status"] == "error" and secret not in repr(report)


def test_gitleaks_redacted_report_is_sanitized(tmp_path, monkeypatch):
    secret = "SyntheticSecretValue123456"
    monkeypatch.setattr("tester_agent.security.secret_scan.shutil.which", lambda name: name)
    def run(args, **kwargs):
        if args[0] == "git":
            if "rev-parse" in args:
                return subprocess.CompletedProcess(args, 0, stdout="b" * 40 + "\n")
            return subprocess.CompletedProcess(args, 0)
        assert "--redact=100" in args
        assert "--ignore-gitleaks-allow" in args
        assert "GITLEAKS_CONFIG" not in kwargs["env"]
        assert "GIT_CONFIG_COUNT" not in kwargs["env"]
        assert kwargs["env"]["GIT_NO_REPLACE_OBJECTS"] == "1"
        with open(args[args.index("--config") + 1], encoding="utf-8") as config:
            assert config.read() == "[extend]\nuseDefault = true\n"
        assert args[-1] != str(tmp_path)
        assert "--diff-merges=first-parent" in next(x for x in args if x.startswith("--log-opts="))
        assert "--no-ext-diff" in next(x for x in args if x.startswith("--log-opts="))
        assert "--no-textconv" in next(x for x in args if x.startswith("--log-opts="))
        assert "--text" in next(x for x in args if x.startswith("--log-opts="))
        assert "a" * 40 + ".." + "b" * 40 in next(x for x in args if x.startswith("--log-opts="))
        report_path = args[args.index("--report-path") + 1]
        with open(report_path, "w", encoding="utf-8") as report:
            json.dump([{"RuleID": secret, "File": f"src/{secret}.py", "StartLine": 2,
                        "Secret": "[redacted]", "Match": "[redacted]", "Line": "[redacted]"}], report)
        return subprocess.CompletedProcess(args, 10)
    monkeypatch.setattr("tester_agent.security.secret_scan.subprocess.run", run)
    monkeypatch.setenv("GITLEAKS_CONFIG", "untrusted.toml")
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    report = scan_git_history(tmp_path, "a" * 40)
    assert report["status"] == "findings" and report["findings"][0]["line"] == 2
    assert secret not in repr(report)


def test_gitleaks_nonzero_exit_is_error_without_output(tmp_path, monkeypatch):
    secret = "SyntheticSecretValue123456"
    monkeypatch.setattr("tester_agent.security.secret_scan.shutil.which", lambda name: name)
    def run(args, **kwargs):
        if args[0] == "git":
            return subprocess.CompletedProcess(args, 0, stdout="b" * 40 + "\n")
        return subprocess.CompletedProcess(args, 2, stdout=secret, stderr=secret)
    monkeypatch.setattr("tester_agent.security.secret_scan.subprocess.run", run)
    report = scan_git_history(tmp_path, "a" * 40)
    assert report["status"] == "error" and secret not in repr(report)


def test_gitleaks_clean_scan_is_passed(tmp_path, monkeypatch):
    monkeypatch.setattr("tester_agent.security.secret_scan.shutil.which", lambda name: name)
    def run(args, **kwargs):
        if args[0] == "git":
            return subprocess.CompletedProcess(args, 0, stdout="b" * 40 + "\n")
        with open(args[args.index("--report-path") + 1], "w", encoding="utf-8") as report:
            json.dump([], report)
        return subprocess.CompletedProcess(args, 0)
    monkeypatch.setattr("tester_agent.security.secret_scan.subprocess.run", run)
    assert scan_git_history(tmp_path, "a" * 40) == {"status": "passed", "findings": []}


@pytest.mark.parametrize("report_text", [None, "", "{broken", "{}", "null"])
def test_missing_or_malformed_gitleaks_report_is_error(tmp_path, monkeypatch, report_text):
    monkeypatch.setattr("tester_agent.security.secret_scan.shutil.which", lambda name: name)
    def run(args, **kwargs):
        if args[0] == "git":
            return subprocess.CompletedProcess(args, 0, stdout="b" * 40 + "\n")
        if report_text is not None:
            with open(args[args.index("--report-path") + 1], "w", encoding="utf-8") as report:
                report.write(report_text)
        return subprocess.CompletedProcess(args, 0)
    monkeypatch.setattr("tester_agent.security.secret_scan.subprocess.run", run)
    assert scan_git_history(tmp_path, "a" * 40)["status"] == "error"


def test_mocked_gitleaks_scans_history_of_temporary_git_repo(tmp_path, monkeypatch):
    def git(*args):
        return subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True, text=True).stdout.strip()
    git("init", "-q")
    git("config", "user.name", "Synthetic Test")
    git("config", "user.email", "synthetic@example.invalid")
    target = tmp_path / "app.py"
    target.write_text("safe = True\n", encoding="utf-8")
    git("add", "app.py")
    git("commit", "-qm", "base")
    base = git("rev-parse", "HEAD")
    secret = "SyntheticSecretValue123456"
    target.write_text(f'password = "{secret}"\n', encoding="utf-8")
    git("add", "app.py")
    git("commit", "-qm", "add synthetic secret")
    target.write_text("safe = True\n", encoding="utf-8")
    git("add", "app.py")
    git("commit", "-qm", "remove synthetic secret")
    head = git("rev-parse", "HEAD")
    real_run, real_which = subprocess.run, shutil.which
    monkeypatch.setattr("tester_agent.security.secret_scan.shutil.which",
                        lambda name: "mock-gitleaks" if name == "gitleaks" else real_which(name))
    def run(args, **kwargs):
        if args[0] != "mock-gitleaks":
            return real_run(args, **kwargs)
        assert any(f"{base}..{head}" in arg for arg in args)
        with open(args[args.index("--report-path") + 1], "w", encoding="utf-8") as report:
            json.dump([{"RuleID": "generic-api-key", "File": "app.py", "StartLine": 1,
                        "Secret": secret}], report)
        return subprocess.CompletedProcess(args, 10)
    monkeypatch.setattr("tester_agent.security.secret_scan.subprocess.run", run)
    result = scan_git_history(tmp_path, base)
    assert result["status"] == "findings" and secret not in repr(result)


def test_git_history_options_include_branch_and_merge_changes(tmp_path):
    def git(*args):
        return subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True, text=True).stdout.strip()
    git("init", "-q")
    git("config", "user.name", "Synthetic Test")
    git("config", "user.email", "synthetic@example.invalid")
    (tmp_path / "base.txt").write_text("base\n", encoding="utf-8")
    git("add", ".")
    git("commit", "-qm", "base")
    base = git("rev-parse", "HEAD")
    main = git("branch", "--show-current")
    git("checkout", "-qb", "other")
    (tmp_path / "other.txt").write_text("BRANCH_MARKER\n", encoding="utf-8")
    git("add", ".")
    git("commit", "-qm", "branch")
    git("checkout", "-q", main)
    (tmp_path / "main.txt").write_text("MAIN_MARKER\n", encoding="utf-8")
    git("add", ".")
    git("commit", "-qm", "main")
    git("merge", "--no-ff", "--no-commit", "other")
    (tmp_path / "merge.txt").write_text("MERGE_MARKER\n", encoding="utf-8")
    git("add", ".")
    git("commit", "-qm", "merge")
    history = git("log", "-p", "--diff-merges=first-parent", f"{base}..HEAD")
    assert "BRANCH_MARKER" in history and "MAIN_MARKER" in history and "MERGE_MARKER" in history


@needs_gitleaks
def test_secret_deleted_in_later_commit_is_found(tmp_path):
    def git(*args):
        return subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True, text=True).stdout.strip()
    git("init", "-q")
    git("config", "user.name", "Synthetic Test")
    git("config", "user.email", "synthetic@example.invalid")
    target = tmp_path / "app.py"
    target.write_text("safe = True\n", encoding="utf-8")
    git("add", "app.py")
    git("commit", "-qm", "base")
    base = git("rev-parse", "HEAD")
    synthetic = "ghp_" + "A1b2C3d4" * 4 + "Wxyz"
    target.write_text(f'token = "{synthetic}"\n', encoding="utf-8")
    git("add", "app.py")
    git("commit", "-qm", "add synthetic secret")
    target.write_text("safe = True\n", encoding="utf-8")
    git("add", "app.py")
    git("commit", "-qm", "remove synthetic secret")
    report = scan_git_history(tmp_path, base)
    assert report["status"] == "findings" and report["findings"]
    assert synthetic not in repr(report)


def test_scan_lines_report_status():
    clean = scan_lines({"a.py": {1: "x = 1"}}, [])
    assert clean["status"] == "passed" and clean["scope"] == "changed_lines_only"
    rep = scan_lines({"a.py": {3: f"x = '{TEST_PAN}'"}}, [])
    assert rep["status"] == "findings" and rep["findings"][0]["line"] == 3


def test_mask_short_values():
    assert mask("abc") == "***"


@pytest.mark.parametrize("value", [None, "", " ", "4111-1111-1111-1111", "4111a11111111111", "１２３４", "000000000000"])
def test_luhn_rejects_invalid_input(value):
    assert not luhn_ok(value)


@pytest.mark.parametrize("value", ["411111111111", "4111111111111111111"])
def test_card_digit_count_boundaries(value):
    # Build synthetic Luhn-valid numbers at the supported length boundaries.
    prefix = value[:-1]
    valid = next(prefix + str(digit) for digit in range(10) if luhn_ok(prefix + str(digit)))
    assert scan_line("synthetic.py", 19, f"pan='{valid}'", set())
    assert not scan_line("synthetic.py", 19, f"pan='9{valid}9'", set())


@pytest.mark.parametrize("text", [
    'amount = Decimal("4111111111111111.00")',
    'amount = "$4111111111111111"',
    'amount = "4111111111111111.00"',
    'amount = Decimal("4111111111111111")',
    'amount = "USD 4111111111111111"',
])
def test_money_values_are_not_reported_as_cards(text):
    assert scan_line("synthetic.py", 3, text, set()) == []


def test_finding_preserves_location_and_never_contains_raw_card():
    spaced = "4111 1111 1111 1111"
    found = scan_line("src/synthetic.py", 23, f"pan = '{spaced}'", set())
    assert len(found) == 1
    assert found[0].file == "src/synthetic.py" and found[0].line == 23
    assert spaced not in repr(found[0]) and TEST_PAN not in repr(found[0])


@pytest.mark.parametrize("value", ["", "1", "12345678", "12345678901"])
def test_short_sensitive_values_are_fully_masked(value):
    assert mask(value) == "*" * len(value)


def test_card_in_misleading_amount_variable_is_detected():
    assert len(scan_line("f.py", 1, f'amount = "{TEST_PAN}"', set())) == 1


@pytest.mark.parametrize("value", ["long-synthetic-api-key-123456", "abcdefghijklmnop", "42"])
def test_general_credential_mask_is_always_full(value):
    assert mask(value) == "*" * len(value)


@pytest.mark.parametrize("separator", [", ", " "])
def test_multiple_plain_cards_on_one_line(separator):
    cards = [TEST_PAN, "5555555555554444"]
    found = scan_line("f.py", 1, separator.join(cards), set())
    assert len(found) == 2
    assert all(card not in repr(found) for card in cards)


@pytest.mark.parametrize("text", [
    f"prefix{TEST_PAN}suffix",
    f"({TEST_PAN});",
    f"count=3, card={TEST_PAN}, status=200",
])
def test_card_adjacent_to_letters_punctuation_and_other_numbers(text):
    assert len(scan_line("f.py", 1, text, set())) == 1


def test_long_unbroken_number_is_not_split_into_cards():
    assert not scan_line("f.py", 1, TEST_PAN + "5555555555554444", set())


def test_comma_separated_spaced_cards_are_both_found():
    assert len(scan_line("f.py", 1, "4111 1111 1111 1111, 5555 5555 5555 4444", set())) == 2


def test_ambiguous_long_spaced_run_is_not_split():
    assert not scan_line("f.py", 1, "4111 1111 1111 1111 5555 5555 5555 4444", set())


# --- Team 4 hands over the Builder's patch applied but NOT committed (contract section 1) ---

def _committed_repo(tmp_path):
    def git(*args):
        return subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True, text=True).stdout.strip()
    git("init", "-q")
    git("config", "user.name", "Synthetic Test")
    git("config", "user.email", "synthetic@example.invalid")
    (tmp_path / "app.py").write_text("safe = True\n", encoding="utf-8")
    git("add", "app.py")
    git("commit", "-qm", "base")
    return git, git("rev-parse", "HEAD")


_SYNTHETIC_TOKEN = "ghp_" + "A1b2C3d4" * 4 + "Wxyz"


@needs_gitleaks
@pytest.mark.parametrize("where", ["modified_file", "new_untracked_file"])
def test_uncommitted_secret_is_found(tmp_path, where):
    git, base = _committed_repo(tmp_path)
    target = tmp_path / ("app.py" if where == "modified_file" else "refunds.py")
    target.write_text(f'token = "{_SYNTHETIC_TOKEN}"\n', encoding="utf-8")
    status_before = git("status", "--porcelain", "--untracked-files=all")
    report = scan_git_history(tmp_path, base)
    assert report["status"] == "findings" and report["findings"]
    assert report["findings"][0]["file"] == target.name  # the Builder can see which file to fix
    assert _SYNTHETIC_TOKEN not in repr(report)
    # The workspace is never changed: same HEAD, nothing staged, same files.
    assert git("rev-parse", "HEAD") == base
    assert git("status", "--porcelain", "--untracked-files=all") == status_before


@needs_gitleaks
def test_uncommitted_clean_change_passes(tmp_path):
    _git, base = _committed_repo(tmp_path)
    (tmp_path / "app.py").write_text("safe = True\nrefunds = []\n", encoding="utf-8")
    assert scan_git_history(tmp_path, base) == {"status": "passed", "findings": []}


@pytest.mark.parametrize("path, shown", [
    ("app/refunds.py", "app/refunds.py"),
    ("src/SyntheticSecretValue123456.py", "src/[redacted]"),
    ("AKIAABCDEFGHIJKLMNOP/x.py", "[redacted]/x.py"),
])
def test_finding_paths_are_shown_but_secret_like_parts_redacted(path, shown):
    from tester_agent.security.secret_scan import _safe_path
    assert _safe_path(path) == shown


# --- Pinned by mutation testing (cosmic-ray run on PR #17: these rules had no exact test) ---------

def _luhn_complete(body: str) -> str:
    """Append the Luhn check digit to a synthetic body (computed independently of luhn_ok)."""
    total = 0
    for index, char in enumerate(reversed(body)):
        digit = int(char) * (1 if index % 2 else 2)   # the check digit will shift positions by one
        total += digit - 9 if digit > 9 else digit
    return body + str((10 - total % 10) % 10)


@pytest.mark.parametrize("pan", [
    TEST_PAN, "4012888888881881", "5555555555554444", "378282246310005", "6011111111111117",
    _luhn_complete("41111111111"), _luhn_complete("411111111111111111"),   # 12 and 19 digits
])
def test_known_valid_card_numbers_pass_luhn(pan):
    assert luhn_ok(pan)
    last = pan[-1]
    assert not luhn_ok(pan[:-1] + str((int(last) + 1) % 10))   # one wrong digit fails


@pytest.mark.parametrize("value", [
    "79927398713",                              # Luhn-valid, but 11 digits
    _luhn_complete("4111111111111111111"),      # Luhn-valid, but 20 digits
    "000000000000",                             # all zeros
    "4111-1111-1111-1111", " 4111111111111111", "", None,
])
def test_luhn_rejects_wrong_lengths_zeros_and_non_digits(value):
    assert not luhn_ok(value)


@pytest.mark.parametrize("pan, masked", [
    (TEST_PAN, "4111********1111"),
    (_luhn_complete("41111111111"), "4111****" + _luhn_complete("41111111111")[-4:]),
    (_luhn_complete("411111111111111111"), "4111" + "*" * 11 + _luhn_complete("411111111111111111")[-4:]),
])
def test_cards_are_masked_to_first_and_last_four(pan, masked):
    found = scan_line("src/app.py", 1, f"pan = '{pan}'", set())
    assert [f.masked for f in found] == [masked]


def test_spaced_card_is_masked_without_spaces():
    found = scan_line("src/app.py", 1, "pan = '4111 1111 1111 1111'", set())
    assert [f.masked for f in found] == ["4111********1111"]


def test_only_the_card_after_a_currency_sign_is_skipped():
    """Each card's own context is checked: the plain card is found, the $-prefixed one is an amount."""
    found = scan_line("src/app.py", 1, "ids 4111111111111111 $5555555555554444", set())
    assert [f.masked for f in found] == ["4111********1111"]


def test_two_cards_in_one_run_are_both_found():
    found = scan_line("src/app.py", 1, "pans 4111111111111111 5555555555554444", set())
    assert sorted(f.masked for f in found) == ["4111********1111", "5555********4444"]


@pytest.mark.parametrize("text", [
    f"price = ${TEST_PAN}", f"total = USD {TEST_PAN}", f"x = {TEST_PAN}.00",
    f"x = 1.{TEST_PAN}", f'x = Decimal("{TEST_PAN}")',
])
def test_amounts_are_not_cards(text):
    assert scan_line("src/app.py", 1, text, set()) == []


# Allow-list: only an exact value, assigned on its own line, in a real file under tests/fixtures/.

@pytest.fixture
def fixture_repo(tmp_path):
    for rel in ["tests/fixtures/data.py", "tests/fixtures/logs/data.py", "tests/fixtures/data.log",
                "tests/fixtures/data.jsonl", "tests/data.py", "src/fixtures/data.py"]:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(f'card = "{TEST_PAN}"\n', encoding="utf-8")
    return tmp_path


def _allowed(repo, file, text=f'card = "{TEST_PAN}"', allow=frozenset({TEST_PAN}), root=True):
    return scan_line(file, 1, text, set(allow), repo_root=repo if root else None) == []


def test_exact_value_in_a_fixture_file_is_allowed(fixture_repo):
    assert _allowed(fixture_repo, "tests/fixtures/data.py")


@pytest.mark.parametrize("file", [
    "tests/fixtures/logs/data.py", "tests/fixtures/data.log", "tests/fixtures/data.jsonl",
    "tests/data.py", "src/fixtures/data.py", "tests/fixtures/../fixtures/data.py",
    "/tests/fixtures/data.py", "C:tests/fixtures/data.py", "tests/fixtures/missing.py",
])
def test_allow_list_only_applies_inside_real_fixture_files(fixture_repo, file):
    assert not _allowed(fixture_repo, file)


def test_allow_list_needs_the_exact_value_a_plain_assignment_and_a_repo(fixture_repo):
    assert not _allowed(fixture_repo, "tests/fixtures/data.py", allow={"5555555555554444"})
    assert not _allowed(fixture_repo, "tests/fixtures/data.py", text=f'check(card="{TEST_PAN}")')
    assert not _allowed(fixture_repo, "tests/fixtures/data.py", root=False)


@pytest.mark.parametrize("text", [f'print("{TEST_PAN}")', f"INFO card {TEST_PAN}", f'logger.debug("{TEST_PAN}")'])
def test_logging_lines_are_never_allow_listed(fixture_repo, text):
    assert not _allowed(fixture_repo, "tests/fixtures/data.py", text=text)


@pytest.mark.parametrize("line, found", [("API_KEY=abcdefghij", False), ("API_KEY=abc/defghij", True)])
def test_unquoted_env_value_needs_a_special_character(line, found):
    assert bool(scan_line("config/app.env", 1, line, set())) is found


def test_card_number_in_a_file_name_is_redacted():
    found = scan_line(f"src/data_{TEST_PAN}.py", 1, "key = 'AKIAABCDEFGHIJKLMNOP'", set())
    assert found and TEST_PAN not in found[0].file and "[redacted]" in found[0].file


# History scan: inputs and gitleaks' report are checked before anything is trusted.

@pytest.mark.parametrize("base", ["z" * 40, "A" * 40, "a" * 39, None])
def test_invalid_base_commit_is_rejected_before_any_git_call(tmp_path, monkeypatch, base):
    monkeypatch.setattr("tester_agent.security.secret_scan.shutil.which", lambda name: name)
    def run(*args, **kwargs):
        raise AssertionError("git must not run")
    monkeypatch.setattr("tester_agent.security.secret_scan.subprocess.run", run)
    assert scan_git_history(tmp_path, base) == {"status": "error", "findings": [], "error": "invalid_base_commit"}


@needs_gitleaks
def test_base_that_is_not_an_ancestor_is_an_error(tmp_path):
    git, _base = _committed_repo(tmp_path)
    git("checkout", "-q", "-b", "side")
    (tmp_path / "side.py").write_text("x = 1\n", encoding="utf-8")
    git("add", "side.py")
    git("commit", "-qm", "side")
    side = git("rev-parse", "HEAD")
    git("checkout", "-q", "-")
    assert scan_git_history(tmp_path, side)["status"] == "error"


def _mock_report(monkeypatch, code, report):
    monkeypatch.setattr("tester_agent.security.secret_scan.shutil.which", lambda name: name)
    def run(args, **kwargs):
        if args[0] == "git":
            return subprocess.CompletedProcess(args, 0, stdout="b" * 40 + "\n")
        with open(args[args.index("--report-path") + 1], "w", encoding="utf-8") as out:
            json.dump(report, out)
        return subprocess.CompletedProcess(args, code)
    monkeypatch.setattr("tester_agent.security.secret_scan.subprocess.run", run)


GOOD_FINDING = {"RuleID": "generic-api-key", "File": "app.py", "StartLine": 1}


@pytest.mark.parametrize("code, report", [(10, []), (0, [GOOD_FINDING]), (1, [])])
def test_exit_code_must_agree_with_the_report(tmp_path, monkeypatch, code, report):
    _mock_report(monkeypatch, code, report)
    assert scan_git_history(tmp_path, "a" * 40)["status"] == "error"


@pytest.mark.parametrize("change", [
    {"StartLine": 0}, {"StartLine": True}, {"StartLine": "1"}, {"File": 5}, {"RuleID": "bad rule"}, {"RuleID": 3},
])
def test_each_gitleaks_finding_field_is_checked(tmp_path, monkeypatch, change):
    _mock_report(monkeypatch, 10, [{**GOOD_FINDING, **change}])
    assert scan_git_history(tmp_path, "a" * 40)["status"] == "error"


def test_a_valid_gitleaks_finding_is_reported(tmp_path, monkeypatch):
    _mock_report(monkeypatch, 10, [GOOD_FINDING])
    report = scan_git_history(tmp_path, "a" * 40)
    assert report["status"] == "findings"
    assert report["findings"] == [{"file": "app.py", "line": 1, "rule": "gitleaks",
                                   "severity": "critical", "masked": "[redacted]"}]


def test_a_folder_under_fixtures_is_not_an_allowed_file(fixture_repo):
    (fixture_repo / "tests" / "fixtures" / "cards").mkdir()
    assert not _allowed(fixture_repo, "tests/fixtures/cards")


def test_a_log_level_line_is_never_allow_listed_even_as_an_assignment(fixture_repo):
    assert _allowed(fixture_repo, "tests/fixtures/data.py", text=f'CARD = "{TEST_PAN}"')
    assert not _allowed(fixture_repo, "tests/fixtures/data.py", text=f'INFO = "{TEST_PAN}"')


def test_each_card_in_a_spaced_run_gets_its_own_context():
    # The second card's context is the text right before *it*, not an offset from the run's start:
    # a "$" 17 characters before the run must not turn the second card into an "amount".
    text = "$" + "x" * 17 + "4111111111111111 5555555555554444"
    found = scan_line("src/app.py", 1, text, set())
    assert sorted(f.masked for f in found) == ["4111********1111", "5555********4444"]


@pytest.mark.parametrize("spaced, masked", [
    ("3782 822463 10005", "3782*******0005"),    # Amex test card, 4-6-5
    ("3056 930902 5904", "3056******5904"),      # Diners test card, 4-6-4
])
def test_standard_card_layouts_are_found(spaced, masked):
    assert [f.masked for f in scan_line("src/app.py", 1, f"pan = '{spaced}'", set())] == [masked]


# --- Cards written with "-" or "." (review of #17/#29) ----------------------------------------

@pytest.mark.parametrize("written, masked", [
    ("4111-1111-1111-1111", "4111********1111"),
    ("4111.1111.1111.1111", "4111********1111"),
    ("5555-5555-5555-4444", "5555********4444"),
    ("3782-822463-10005", "3782*******0005"),      # Amex 4-6-5
    ("3056-930902-5904", "3056******5904"),         # Diners 4-6-4
])
def test_cards_with_dashes_or_dots_are_found(written, masked):
    for text in (f"pan = '{written}'", f"card: {written}", f'log("card {written}")'):
        assert [f.masked for f in scan_line("src/app.py", 1, text, set())] == [masked], text


def test_nineteen_digit_card_with_dashes_is_found():
    pan = _luhn_complete("411111111111111111")
    written = "-".join([pan[0:4], pan[4:8], pan[8:12], pan[12:16], pan[16:]])
    assert len(scan_line("src/app.py", 1, f"pan = '{written}'", set())) == 1


@pytest.mark.parametrize("text", [
    "created = '2026-12-08'",                 # date
    "at = '2026-12-08T10:30:00.123Z'",        # timestamp
    "host = '192.168.100.200'",               # IP address
    "version = '1.2.3.4'",                    # version
    "phone = '555-123-4567'",                 # phone number
    "isbn = '978-3-16-148410-0'",             # ISBN
    "amount = '1.234.567.890.123'",           # European thousands separators
    "amount = 1,234.56",
    "id = '41111-11111-111111'",              # 16 digits, but no card layout
    "pan = '4111-1111.1111-1111'",            # mixed separators
    "pan = '4111-1111-1111-1112'",            # card layout, fails Luhn
    "price = $4111-1111-1111-1111",           # money context
    "ref = 'x4111-1111-1111-1111'",           # inside a longer token
    "ref = '4111-1111-1111-1111-9'",          # extra group
])
def test_separated_numbers_that_are_not_cards_are_ignored(text):
    assert scan_line("src/app.py", 1, text, set()) == []


def test_separated_card_is_redacted_from_the_file_name_too():
    found = scan_line("src/app.py", 1, "pan = '4111-1111-1111-1111'", set())
    assert found and "4111-1111-1111-1111" not in repr(found)


# --- Git hardening: the workspace's own config must not start a monitor or run hooks ---------

def test_every_workspace_git_call_disables_fsmonitor_and_hooks(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr("tester_agent.security.secret_scan.shutil.which", lambda name: name)
    def run(args, **kwargs):
        calls.append(args)
        if args[0] == "git":
            if "rev-parse" in args:
                return subprocess.CompletedProcess(args, 0, stdout="b" * 40 + "\n")
            return subprocess.CompletedProcess(args, 0, stdout="")
        with open(args[args.index("--report-path") + 1], "w", encoding="utf-8") as out:
            json.dump([], out)
        return subprocess.CompletedProcess(args, 0)
    monkeypatch.setattr("tester_agent.security.secret_scan.subprocess.run", run)
    assert scan_git_history(tmp_path, "a" * 40)["status"] == "passed"
    workspace_calls = [a for a in calls if a[0] == "git" and "config" not in a[1:2]]
    assert workspace_calls
    for args in workspace_calls:
        assert "core.fsmonitor=false" in args and any(str(a).startswith("core.hooksPath=") for a in args), args


def test_separated_card_at_the_end_of_a_sentence_is_found():
    found = scan_line("src/app.py", 1, "# card used: 4111-1111-1111-1111.", set())
    assert [f.masked for f in found] == ["4111********1111"]


# --- Tokens and unquoted config secrets (review of #17/#29) ----------------------------------

@pytest.mark.parametrize("text", [
    f'token = "{_SYNTHETIC_TOKEN}"',
    f'headers = {{"Authorization": "Bearer {_SYNTHETIC_TOKEN}"}}',
    f"requests.get(url, auth=('me', '{_SYNTHETIC_TOKEN}'))",
    'pat = "github_pat_' + "A1b2C3d4E5f6" * 3 + '"',
])
def test_github_tokens_are_found_anywhere_once(text):
    found = scan_line("src/app.py", 1, text, set())
    assert [f.rule for f in found] == ["github_token"]
    assert _SYNTHETIC_TOKEN not in repr(found)


@pytest.mark.parametrize("text, found", [
    ('auth_token = "x9Kd8s7Fq2Lm4Np6"', True),
    ('bearer = "x9Kd8s7Fq2Lm4Np6"', True),
    ('access_token = "x9Kd8s7Fq2Lm4Np6"', True),   # also a credential keyword: reported once
    ('token = "your-token-here"', False),          # placeholder, no digits
    ('token = "abc123"', False),                   # too short for a token
    ('token = "x9Kd8s7F q2Lm4Np6"', False),        # contains a space: prose, not a token
    ('token_name = "x9Kd8s7Fq2Lm4Np6"', False),    # the key is not a token
])
def test_token_assignments_need_a_real_looking_value(text, found):
    rules = [f.rule for f in scan_line("src/app.py", 1, text, set())]
    assert rules == (["hardcoded_credential"] if found else [])


@pytest.mark.parametrize("line, found", [
    ("password: hunter2secret", True),
    ("api_token: x9Kd8s7Fq2Lm4Np6", True),
    ("password: changeme", False),        # plain word: a placeholder
    ("password: abc123", False),          # shorter than 8
    ("password: ${DB_PASSWORD}", False),  # an environment reference
])
def test_unquoted_yaml_secrets(line, found):
    assert bool(scan_line("config/app.yaml", 1, line, set())) is found


def test_unquoted_rule_only_applies_to_config_files():
    assert scan_line("src/app.py", 1, "password: hunter2secret", set()) == []


# --- One status vocabulary for every security check -----------------------------------------

def test_security_checks_only_use_the_shared_statuses():
    import re
    from pathlib import Path

    from tester_agent.security import status as status_module
    package = Path(status_module.__file__).parent
    for module in ("secret_scan.py", "static_analysis.py"):
        source = (package / module).read_text(encoding="utf-8")
        assert not re.search(r'"status":\s*"', source), f"{module} uses a raw status string"
    assert status_module.STATUSES == {"passed", "findings", "not_run", "not_applicable", "error"}


def test_line_and_history_scans_report_findings_not_a_verdict(tmp_path, monkeypatch):
    assert scan_lines({"a.py": {1: f"x = '{TEST_PAN}'"}}, [])["status"] == "findings"
    _mock_report(monkeypatch, 10, [GOOD_FINDING])
    assert scan_git_history(tmp_path, "a" * 40)["status"] == "findings"


# --- History scan: each failure has its own code ---------------------------------------------

def _mock_git(monkeypatch, fail_on=None, gitleaks_code=0, report="[]", timeout_on=None, head="b" * 40):
    monkeypatch.setattr("tester_agent.security.secret_scan.shutil.which", lambda name: name)
    def run(args, **kwargs):
        if timeout_on and timeout_on in args:
            raise subprocess.TimeoutExpired(args, 1)
        if fail_on and fail_on in args:
            if kwargs.get("check"):
                raise subprocess.CalledProcessError(1, args)
            return subprocess.CompletedProcess(args, 1, stdout="")
        if args[0] == "git":
            return subprocess.CompletedProcess(args, 0, stdout=head + "\n" if "rev-parse" in args else "")
        with open(args[args.index("--report-path") + 1], "w", encoding="utf-8") as out:
            out.write(report)
        return subprocess.CompletedProcess(args, gitleaks_code)
    monkeypatch.setattr("tester_agent.security.secret_scan.subprocess.run", run)


@pytest.mark.parametrize("setup, code", [
    ({"fail_on": "rev-parse"}, "head_unreadable"),
    ({"head": "not-a-commit"}, "head_unreadable"),
    ({"fail_on": "merge-base"}, "base_not_ancestor"),
    ({"fail_on": "clone"}, "clone_failed"),
    ({"fail_on": "status"}, "snapshot_failed"),
    ({"gitleaks_code": 2}, "gitleaks_failed"),
    ({"report": "{broken"}, "invalid_report"),
    ({"gitleaks_code": 10, "report": "[]"}, "invalid_report"),
    ({"timeout_on": "clone"}, "timeout"),
])
def test_each_history_scan_failure_has_its_own_code(tmp_path, monkeypatch, setup, code):
    _mock_git(monkeypatch, **setup)
    assert scan_git_history(tmp_path, "a" * 40) == {"status": "error", "findings": [], "error": code}


def test_the_same_token_twice_on_a_line_is_one_finding():
    found = scan_line("src/app.py", 1, f'a = "{_SYNTHETIC_TOKEN}"; b = "{_SYNTHETIC_TOKEN}"', set())
    assert [f.rule for f in found] == ["github_token"]
