import json
import shutil
import subprocess

import pytest

from tester_agent.security import luhn_ok, mask, scan_git_history, scan_line, scan_lines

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
    assert report["status"] == "failed" and synthetic_key not in repr(report)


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
    assert report["status"] == "failed" and secret not in repr(report)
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
    assert report["status"] == "failed" and report["findings"][0]["line"] == 2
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
    assert result["status"] == "failed" and secret not in repr(result)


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


@pytest.mark.skipif(shutil.which("gitleaks") is None, reason="actual gitleaks binary is not installed")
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
    assert report["status"] == "failed" and report["findings"]
    assert synthetic not in repr(report)


def test_scan_lines_report_status():
    clean = scan_lines({"a.py": {1: "x = 1"}}, [])
    assert clean["status"] == "passed" and clean["scope"] == "changed_lines_only"
    rep = scan_lines({"a.py": {3: f"x = '{TEST_PAN}'"}}, [])
    assert rep["status"] == "failed" and rep["findings"][0]["line"] == 3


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


@pytest.mark.skipif(shutil.which("gitleaks") is None, reason="actual gitleaks binary is not installed")
@pytest.mark.parametrize("where", ["modified_file", "new_untracked_file"])
def test_uncommitted_secret_is_found(tmp_path, where):
    git, base = _committed_repo(tmp_path)
    target = tmp_path / ("app.py" if where == "modified_file" else "refunds.py")
    target.write_text(f'token = "{_SYNTHETIC_TOKEN}"\n', encoding="utf-8")
    status_before = git("status", "--porcelain", "--untracked-files=all")
    report = scan_git_history(tmp_path, base)
    assert report["status"] == "failed" and report["findings"]
    assert report["findings"][0]["file"] == target.name  # the Builder can see which file to fix
    assert _SYNTHETIC_TOKEN not in repr(report)
    # The workspace is never changed: same HEAD, nothing staged, same files.
    assert git("rev-parse", "HEAD") == base
    assert git("status", "--porcelain", "--untracked-files=all") == status_before


@pytest.mark.skipif(shutil.which("gitleaks") is None, reason="actual gitleaks binary is not installed")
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
