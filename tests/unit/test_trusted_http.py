"""The Tester's own request helper, and criteria the model says it cannot test.

On 2026-12-10 Team 4's live run of NP-102 stopped at test_generation_failed on every attempt:
each NP-102 criterion needs an Idempotency-Key header, Target_Repo's only test helper
(request(method, path, payload)) cannot send headers, and generated tests may not import
http.client. The Tester now ships tests/tester_http.py (written by us, loopback only) into the
sandbox. Criteria it still cannot reach (10 concurrent requests, keys older than 24 hours) are
listed by the model as untestable, which makes the run inconclusive for a person to check.
"""

import importlib.util
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from tester_agent import pipeline
from tester_agent.execution.runner import run_tests
from tester_agent.generation.generator import (
    GeneratedFile,
    check_source,
    criteria_by_test,
    generate_tests,
    parse_reply,
    parse_response,
    traceability_problems,
)
from tester_agent.guardrails.dependency_policy import local_test_imports
from tester_agent.pipeline import NETWORK_HINT, TRUSTED_HELPER_PATH, TesterAgent, _trusted_helper
from tester_agent.tools.sandbox import Sandbox, SandboxUnavailable
from tests.conftest import ROOT

HELPER_FILE = ROOT / "src" / "tester_agent" / "support" / "tester_http.py"
FIXTURE = ROOT / "tests" / "fixtures" / "sandbox_base"


def _load_helper():
    spec = importlib.util.spec_from_file_location("tester_http", HELPER_FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tester_http = _load_helper()


class _Echo(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _answer(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length).decode() if length else None
        if self.path == "/text":
            data, kind = b"plain words", "text/plain"
        else:
            data = json.dumps({"method": self.command, "path": self.path, "body": body,
                               "headers": {k.lower(): v for k, v in self.headers.items()}}).encode()
            kind = "application/json"
        self.send_response(201 if self.command == "POST" else 200)
        self.send_header("Content-Type", kind)
        self.send_header("Retry-After", "5")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = do_PUT = _answer


@pytest.fixture
def server():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Echo)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield srv.server_address[1]
    srv.shutdown()
    srv.server_close()
    thread.join()


# --------------------------------------------------------------------------- the helper itself

def test_send_passes_headers_and_json_and_returns_the_reply(server):
    status, headers, body = tester_http.send(server, "POST", "/payments", {"amount": 10},
                                             headers={"Idempotency-Key": "key-1"})
    assert status == 201
    assert headers["retry-after"] == "5"  # reply headers, lower-case names
    assert body["headers"]["idempotency-key"] == "key-1"
    assert body["headers"]["content-type"] == "application/json"
    assert json.loads(body["body"]) == {"amount": 10}
    assert body["headers"]["host"].startswith("127.0.0.1:")


def test_send_without_payload_sends_no_body_and_text_comes_back_as_text(server):
    status, _, body = tester_http.send(server, "GET", "/payments/1")
    assert status == 200 and body["body"] is None and "content-type" not in body["headers"]
    assert tester_http.send(server, "GET", "/text")[2] == "plain words"


def test_the_host_is_always_loopback(monkeypatch):
    seen = []

    class Stop(Exception):
        pass

    class Fake:
        def __init__(self, host, port, timeout):
            seen.append((host, port, timeout))
            raise Stop

    monkeypatch.setattr(tester_http._http_client, "HTTPConnection", Fake)
    with pytest.raises(Stop):
        tester_http.send(8080, "GET", "/")
    assert seen == [("127.0.0.1", 8080, 10)]


@pytest.mark.parametrize("port", [True, 0, 65536, "8080", 80.0, None])
def test_send_refuses_a_bad_port(port):
    with pytest.raises(ValueError, match="port"):
        tester_http.send(port, "GET", "/")


@pytest.mark.parametrize("method", ["get", "CONNECT", "TRACE", "", None])
def test_send_refuses_other_methods(method):
    with pytest.raises(ValueError, match="method"):
        tester_http.send(8080, method, "/")


@pytest.mark.parametrize("path", ["payments", "", "//evil.example/x", "http://evil.example/", "/a b",
                                  "/a\r\nX: 1", "/a\tb", None, "/\x7f"])
def test_send_refuses_a_path_that_is_not_a_plain_local_path(path):
    with pytest.raises(ValueError, match="path"):
        tester_http.send(8080, "GET", path)


@pytest.mark.parametrize("headers", [
    {"X-A": "1\r\nX-Injected: 1"}, {"X-A": "1\n"}, {"X-A": "\x00"}, {"Bad Name": "1"}, {"": "1"},
    {"X-A\r\n": "1"}, {"X-A": 1}, {1: "1"}, {"Host": "evil.example"}, {"host": "evil.example"},
    {"X-A": "a" * 8193}, {f"X-{i}": "1" for i in range(21)}, [("X-A", "1")],
])
def test_send_refuses_unsafe_headers(headers):
    with pytest.raises(ValueError, match="header"):
        tester_http.send(8080, "GET", "/", headers=headers)


def test_send_accepts_the_limits(server):
    headers = {f"X-{i}": "v" for i in range(19)} | {"X-Long": "a" * 8192}
    assert tester_http.send(server, "GET", "/", headers=headers)[0] == 200
    assert tester_http.send(server, "GET", "/", headers={"x!#$%&'*+.^_`|~-1": "v"})[0] == 200


def test_the_package_ships_the_helper():
    assert _trusted_helper() == HELPER_FILE.read_text(encoding="utf-8")
    assert '"support/*.py"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")


# --------------------------------------------------------------------------- the import rules

def _check(source):
    return check_source("tests/test_x.py", source, local_modules={"tester_http", "test_api"})


def test_generated_tests_may_use_the_helper():
    assert _check("from tester_http import send\n\ndef test_a():\n    assert send(1, 'GET', '/')\n") == []


@pytest.mark.parametrize("source", [
    "import tester_http\n\ndef test_a():\n    assert tester_http._http_client\n",
    "from tester_http import _http_client\n\ndef test_a():\n    assert _http_client\n",
    "from tester_http import send\n\ndef test_a():\n    assert send.__globals__\n",
    "from tester_http import _HOST\n\ndef test_a():\n    assert _HOST\n",
    "import http.client\n\ndef test_a():\n    assert http.client\n",
])
def test_the_helper_does_not_open_a_way_to_the_network_modules(source):
    assert _check(source) != []


# --------------------------------------------------------------------------- untestable criteria

TEST = "# AC1: ok\ndef test_a():\n    assert 1 == 1\n"


def test_a_reply_may_list_untestable_criteria_with_reasons():
    files, untestable = parse_reply(json.dumps({
        "files": [{"path": "tests/test_a.py", "content": TEST}],
        "untestable": [{"criterion": "AC2", "reason": "needs  10 requests\nat once"}]}))
    assert [f.path for f in files] == ["tests/test_a.py"]
    assert untestable == {"AC2": "needs 10 requests at once"}
    assert parse_reply(json.dumps({"untestable": [{"criterion": "AC1", "reason": "x"}]})) == ([], {"AC1": "x"})
    assert parse_reply(json.dumps({"files": [{"path": "tests/test_a.py", "content": TEST}]}))[1] == {}


def test_a_long_reason_is_cut():
    _, untestable = parse_reply(json.dumps({"untestable": [{"criterion": "AC1", "reason": "x" * 400}]}))
    assert untestable == {"AC1": "x" * 300}


@pytest.mark.parametrize("reply", [
    {}, {"files": []}, {"files": [], "untestable": []}, {"files": {}}, {"untestable": {}},
    {"untestable": ["AC1"]}, {"untestable": [{"criterion": "AC1"}]},
    {"untestable": [{"criterion": "AC1", "reason": "  "}]}, {"untestable": [{"criterion": "", "reason": "x"}]},
    {"untestable": [{"criterion": 1, "reason": "x"}]}, {"untestable": [{"reason": "x"}]},
    {"untestable": [{"criterion": "AC1", "reason": 5}]},
])
def test_a_bad_untestable_list_is_invalid_output(reply):
    with pytest.raises(ValueError):
        parse_reply(json.dumps(reply))


def test_parse_response_still_needs_files():
    with pytest.raises(ValueError, match="non-empty"):
        parse_response(json.dumps({"untestable": [{"criterion": "AC1", "reason": "x"}]}))


def test_an_untestable_criterion_needs_no_test_but_an_unknown_one_is_a_problem():
    files = [GeneratedFile("tests/test_a.py", TEST, ["AC1"])]
    assert traceability_problems(files, ["AC1", "AC2"]) == ["no test covers ['AC2']"]
    assert traceability_problems(files, ["AC1", "AC2"], {"AC2": "x"}) == []
    assert traceability_problems(files, ["AC1"], {"AC9": "x"}) == ["untestable names unknown criteria ['AC9']"]
    assert traceability_problems([], ["AC1"], {"AC1": "x"}) == []


class _Scripted:
    def __init__(self, replies):
        self.replies, self.prompts, self.tokens_used = list(replies), [], 0

    def generate(self, prompt):
        self.prompts.append(prompt)
        return self.replies.pop(0)


def _gen(tmp_path, replies, ids=("AC1", "AC2"), **kwargs):
    (tmp_path / "tests").mkdir(exist_ok=True)
    client = _Scripted(replies)
    result = generate_tests(client, lambda feedback: "\n".join(feedback), repo=tmp_path, write_roots=["tests/"],
                            criterion_ids=list(ids), max_iterations=1, **kwargs)
    return result, client


def _files(content=TEST, path="tests/test_a.py", untestable=None):
    return json.dumps({"files": [{"path": path, "content": content}] if content else [],
                       "untestable": [{"criterion": c, "reason": r} for c, r in (untestable or {}).items()]})


def test_generation_succeeds_with_tests_for_some_criteria_and_the_rest_untestable(tmp_path):
    result, _ = _gen(tmp_path, [_files(untestable={"AC2": "needs 24 hours"})])
    assert result.ok and result.untestable == {"AC2": "needs 24 hours"} and len(result.files) == 1


def test_generation_succeeds_when_every_criterion_is_untestable(tmp_path):
    result, _ = _gen(tmp_path, [_files(None, untestable={"AC1": "a", "AC2": "b"})])
    assert result.ok and result.files == [] and result.untestable == {"AC1": "a", "AC2": "b"}


def test_a_reply_with_only_untestable_criteria_is_still_checked(tmp_path):
    result, _ = _gen(tmp_path, [_files(None, untestable={"AC1": "a"})] * 2)
    assert not result.ok and result.problems == ["no test covers ['AC2']"]
    result, _ = _gen(tmp_path, [_files(None, untestable={"AC1": "a", "AC2": "b", "AC9": "c"})] * 2)
    assert not result.ok and result.problems == ["untestable names unknown criteria ['AC9']"]


def test_a_criterion_the_model_cannot_test_stays_untestable_even_with_a_test(tmp_path):
    # NP-102 on 2026-12-10: "keys expire after 24 hours" was listed as untestable and also got a
    # test of a fresh key. That test is partial, so the criterion still goes to a person.
    both = "# AC1: ok\ndef test_a():\n    assert 1 == 1\n\n# AC2: ok\ndef test_b():\n    assert 2 == 2\n"
    result, _ = _gen(tmp_path, [_files(both, untestable={"AC2": "x"})])
    assert result.ok and result.untestable == {"AC2": "x"}


def test_an_untestable_list_from_a_failed_attempt_is_dropped(tmp_path):
    result, client = _gen(tmp_path, [_files("def test_a():\n    pass\n", untestable={"AC2": "x"}),
                                      _files(untestable={"AC2": "y"})])
    assert result.ok and result.untestable == {"AC2": "y"} and len(client.prompts) == 2


def test_a_generated_file_can_never_take_the_helpers_path(tmp_path):
    # The write scope allows only test_*.py and *_test.py, so the model cannot replace the helper.
    result, _ = _gen(tmp_path, [_files(path=TRUSTED_HELPER_PATH, untestable={"AC2": "x"})] * 2)
    assert not result.ok
    assert any("tests/tester_http.py is outside the write scope or not a test module" in p for p in result.problems)


NETWORK = "import http.client\n\n# AC1: ok\ndef test_a():\n    assert http.client\n"


def test_a_network_import_points_the_model_at_the_helper(tmp_path):
    result, client = _gen(tmp_path, [_files(NETWORK, untestable={"AC2": "x"}), _files(untestable={"AC2": "x"})],
                          network_hint="USE THE HELPER")
    assert result.ok
    assert "imports forbidden module 'http.client'" in client.prompts[1]
    assert client.prompts[1].endswith("USE THE HELPER")
    assert result.problems == []


@pytest.mark.parametrize("module", ["urllib.request", "socket", "requests", "httpx", "urllib3", "aiohttp"])
def test_every_network_module_gets_the_hint(tmp_path, module):
    source = f"import {module}\n\n# AC1: ok\ndef test_a():\n    assert 1\n"
    _, client = _gen(tmp_path, [_files(source, untestable={"AC2": "x"})] * 2, network_hint="HINT")
    assert client.prompts[1].endswith("HINT")


def test_other_problems_get_no_hint(tmp_path):
    _, client = _gen(tmp_path, [_files("import os\n\n# AC1: ok\ndef test_a():\n    assert os\n",
                                       untestable={"AC2": "x"})] * 2, network_hint="HINT")
    assert "HINT" not in client.prompts[1]
    _, client = _gen(tmp_path, [_files(NETWORK, untestable={"AC2": "x"})] * 2)  # no helper, no hint
    assert "imports forbidden module 'http.client'" in client.prompts[1] and "HINT" not in client.prompts[1]


# --------------------------------------------------------------------------- the pipeline

def _np102_reply(content, untestable=None):
    return json.dumps({"files": [{"path": "tests/test_idempotency_generated.py", "content": content}],
                       "untestable": [{"criterion": c, "reason": r} for c, r in (untestable or {}).items()]})


WITH_HELPER = (
    "from tester_http import send\nfrom test_api import ApiTestCase\n\n\nclass T(ApiTestCase):\n"
    "    # AC1: a refund above the balance returns 422.\n    def test_a(self):\n"
    "        status, headers, body = send(self.port, 'POST', '/payments/1/refunds', {'amount': 101},\n"
    "                                     headers={'Idempotency-Key': 'k1'})\n"
    "        self.assertEqual(status, 422)\n\n"
    "    # AC2: ok\n    def test_b(self):\n        self.assertEqual(send(self.port, 'GET', '/x')[0], 404)\n"
)


def test_the_pipeline_shows_and_ships_the_helper_and_reports_untestable_criteria(make_env, monkeypatch,
                                                                              fake_test_run):
    env = make_env("correct", commit_builder_change=False)
    client = _Scripted([_np102_reply(WITH_HELPER, {"AC3": "needs 10 requests at the same time"})])
    monkeypatch.setattr(pipeline, "_client", lambda *_: client)
    given = fake_test_run([("tests/test_idempotency_generated.py::T::test_a", "passed"),
                           ("tests/test_idempotency_generated.py::T::test_b", "passed")],
                          {"files": {}})
    result = TesterAgent(env.cfg).run(env.envelope())

    outline = client.prompts[0][client.prompts[0].index("<api_shape>"):client.prompts[0].index("</api_shape>")]
    assert ("# tests/tester_http.py\n# Provided by the Tester, not by the project: sends one request to the "
            "local test server (127.0.0.1) with optional headers.\n"
            "def send(port, method, path, payload=None, headers=None): ...  # returns (status, reply_headers, data)"
            in outline)
    assert "_http_client" not in outline  # signatures only
    assert [f.path for f in given] == ["tests/test_idempotency_generated.py"]
    assert fake_test_run.support == {TRUSTED_HELPER_PATH: _trusted_helper()}
    assert result.status == "needs_clarification", result.outputs.summary
    assert "covering AC1, AC2 (prompt" in result.outputs.summary
    assert "Not testable here, for a person to check: AC3 (needs 10 requests at the same time)." \
        in result.outputs.summary
    assert [e.code for e in result.errors] == ["untestable_criterion", "inconclusive"]
    assert result.errors[0].message == "Not testable here, for a person to check: AC3: needs 10 requests at the same time"
    assert "no test for AC3" in result.errors[1].message


def test_the_network_hint_reaches_the_model_in_the_pipeline(make_env, monkeypatch, sandbox_off):
    env = make_env("correct", commit_builder_change=False)
    bad = WITH_HELPER.replace("from tester_http import send\n", "import http.client\nfrom tester_http import send\n")
    client = _Scripted([_np102_reply(bad, {"AC3": "x"})] * 10)
    monkeypatch.setattr(pipeline, "_client", lambda *_: client)
    result = TesterAgent(env.cfg).run(env.envelope())
    assert result.status == "failed" and {e.code for e in result.errors} == {"test_generation_failed"}
    assert NETWORK_HINT not in client.prompts[0] and f"- {NETWORK_HINT}" in client.prompts[1]


def test_a_criterion_with_a_test_but_listed_untestable_is_inconclusive(make_env, monkeypatch, fake_test_run):
    env = make_env("correct", commit_builder_change=False)
    client = _Scripted([_np102_reply(WITH_HELPER, {"AC2": "needs 24 hours", "AC3": "x"})])
    monkeypatch.setattr(pipeline, "_client", lambda *_: client)
    fake_test_run([("tests/test_idempotency_generated.py::T::test_a", "passed"),
                   ("tests/test_idempotency_generated.py::T::test_b", "passed")], {"files": {}})
    result = TesterAgent(env.cfg).run(env.envelope())
    assert result.status == "needs_clarification"
    assert result.errors[0].code == "untestable_criterion" and "AC2: needs 24 hours; AC3: x" in result.errors[0].message
    assert "no test for AC2, AC3" in result.errors[1].message
    assert "AC2 (needs 24 hours)" in result.outputs.summary


def test_a_failing_test_still_leads_with_defects_found_when_a_criterion_is_untestable(make_env, monkeypatch,
                                                                                       fake_test_run):
    # Team 4 retries the Builder only when defects_found comes first.
    env = make_env("correct", commit_builder_change=False)
    client = _Scripted([_np102_reply(WITH_HELPER, {"AC3": "x"})])
    monkeypatch.setattr(pipeline, "_client", lambda *_: client)
    fake_test_run([("tests/test_idempotency_generated.py::T::test_a", "failed"),
                   ("tests/test_idempotency_generated.py::T::test_b", "passed")], {"files": {}})
    result = TesterAgent(env.cfg).run(env.envelope())
    assert result.status == "failed" and [e.code for e in result.errors] == ["defects_found"]


def test_a_project_file_with_the_helpers_name_is_used_instead(make_env, monkeypatch, fake_test_run):
    env = make_env("correct", commit_builder_change=False)
    (env.repo / "tests" / "tester_http.py").write_text("def ours(port): ...\n", encoding="utf-8")
    client = _Scripted([_np102_reply(WITH_HELPER.replace("send(self.port, 'GET', '/x')[0]", "404"),
                                     {"AC3": "x"})])
    monkeypatch.setattr(pipeline, "_client", lambda *_: client)
    fake_test_run([("tests/test_idempotency_generated.py::T::test_a", "passed")], {"files": {}})
    TesterAgent(env.cfg).run(env.envelope())
    assert fake_test_run.support == {}
    assert "Provided by the Tester" not in client.prompts[0]
    assert "# tests/tester_http.py\ndef ours(port): ..." in client.prompts[0]


# --------------------------------------------------------------------------- the sandbox

def test_add_trusted_file_writes_only_into_the_copy(tmp_path):
    (tmp_path / "ws" / "tests").mkdir(parents=True)
    (tmp_path / "ws" / "tests" / "test_api.py").write_text("x = 1\n", encoding="utf-8")
    with Sandbox(tmp_path / "ws", allow_unisolated=True) as box:
        target = box.add_trusted_file("tests/tester_http.py", "y = 2\n")
        assert target.read_text(encoding="utf-8") == "y = 2\n" and box.root in target.parents
        assert box.add_trusted_file("new/dir/x.py", "z\n").is_file()
        with pytest.raises(SandboxUnavailable, match="already exists"):
            box.add_trusted_file("tests/test_api.py", "replaced\n")
        with pytest.raises(SandboxUnavailable, match="already exists"):
            box.add_trusted_file("tests/tester_http.py", "again\n")
        with pytest.raises(SandboxUnavailable, match="outside"):
            box.add_trusted_file("../escape.py", "x\n")
        with pytest.raises(SandboxUnavailable, match="outside"):
            box.add_trusted_file(".", "x\n")
    assert not (tmp_path / "ws" / "tests" / "tester_http.py").exists()
    assert not (tmp_path / "escape.py").exists()


GENERATED_WITH_HEADERS = (
    "from tester_http import send\nfrom test_api import ApiTestCase\n\n\nclass T(ApiTestCase):\n"
    "    # AC1: create with a header\n    def test_create_with_header(self):\n"
    "        status, headers, body = send(self.port, 'POST', '/payments', {'amount': 5, 'currency': 'USD'},\n"
    "                                     headers={'Idempotency-Key': 'k1'})\n"
    "        self.assertEqual(status, 201)\n        self.assertEqual(body['amount'], 5.0)\n"
    "        self.assertEqual(headers['content-type'], 'application/json')\n"
)


def test_a_generated_test_reaches_the_api_through_the_helper_in_the_sandbox(tmp_path):
    """End to end on the fixture API: the helper is copied in, imported and used, and the
    workspace never gets it."""
    import shutil
    ws = tmp_path / "ws"
    shutil.copytree(FIXTURE, ws)
    with Sandbox(ws, allow_unisolated=True) as box:
        box.add_trusted_file(TRUSTED_HELPER_PATH, _trusted_helper())
        box.add_test("tests/test_headers_generated.py", GENERATED_WITH_HEADERS, ["tests/"])
        run = run_tests(box, flaky_reruns=0, timeout=120)
    outcomes = {c.nodeid: c.outcome for c in run.cases}
    assert outcomes["tests/test_headers_generated.py::T::test_create_with_header"] == "passed", outcomes
    assert not (ws / TRUSTED_HELPER_PATH).exists()
    assert not any(n.startswith("tests/tester_http.py") for n in outcomes)  # never collected as tests
    paths = {path.relative_to(ws).as_posix() for path in ws.rglob("*.py")}
    assert check_source("tests/test_headers_generated.py", GENERATED_WITH_HEADERS,
                        local_modules=local_test_imports(paths) | {"tester_http"}) == []


def test_the_pipelines_sandbox_run_copies_the_helper_in(tmp_path):
    import shutil
    from types import SimpleNamespace
    ws = tmp_path / "ws"
    shutil.copytree(FIXTURE, ws)
    config = SimpleNamespace(sandbox=SimpleNamespace(allow_unisolated=True), checks=SimpleNamespace(flaky_reruns=0))
    generated = [GeneratedFile("tests/test_headers_generated.py", GENERATED_WITH_HEADERS, ["AC1"])]
    run, _ = pipeline._run_in_sandbox(ws, generated, ["tests/"], config, {TRUSTED_HELPER_PATH: _trusted_helper()})
    outcomes = {c.nodeid: c.outcome for c in run.cases}
    assert outcomes["tests/test_headers_generated.py::T::test_create_with_header"] == "passed", outcomes
    assert not (ws / TRUSTED_HELPER_PATH).exists()


def test_the_helper_file_is_plain_trusted_code():
    source = Path(HELPER_FILE).read_text(encoding="utf-8")
    assert "127.0.0.1" in source and "_HOST = " in source
    # The module exposes one public name; everything else is private, so generated tests,
    # which may not touch private names, can reach only send().
    public = [n for n in vars(tester_http) if not n.startswith("_")]
    assert public == ["send"]


# --------------------------------------------------------------------------- where the AC comment goes

# The shape of half of Gemini's NP-101 replies on 2026-12-10 (Team 4's live run and ours): the
# criterion comment opens the test body instead of sitting above it.
INSIDE = (
    "class RefundValidationTests(PaymentApiTests):\n"
    "    def test_refund_amount_exceeding_refundable_balance_is_rejected(self):\n"
    "        # AC1: IF the refund amount exceeds the refundable balance, THEN return 422.\n"
    "        status, _ = self.request('POST', '/payments/1/refunds', {'amount': 11})\n"
    "        # AC9: a comment later in the body is not a label\n"
    "        self.assertEqual(status, 422)\n\n"
    "    def test_refund_amount_within_refundable_balance_is_accepted(self):\n"
    "        # Set up a captured payment first.\n"
    "        # AC1, AC2: both labels in the opening comments count\n"
    "        self.assertTrue(True)\n\n"
    "    # AC3: above\n"
    "    def test_above(self):\n"
    "        # AC4: and inside\n"
    "        self.assertTrue(True)\n\n"
    "    def test_unlabelled(self):\n"
    "        self.assertTrue(True)\n\n"
    "    def test_multi_line_signature(\n"
    "            self):\n"
    "        self.assertTrue(True)\n"
)


def test_a_criterion_comment_opening_the_test_body_counts():
    assert criteria_by_test(INSIDE) == {
        "test_refund_amount_exceeding_refundable_balance_is_rejected": ["AC1"],
        "test_refund_amount_within_refundable_balance_is_accepted": ["AC1", "AC2"],
        "test_above": ["AC3", "AC4"],
        "test_unlabelled": [],
        "test_multi_line_signature": [],
    }


def test_the_problem_says_where_the_comment_goes():
    files = [GeneratedFile("tests/test_a.py", "def test_x():\n    assert 1\n", [])]
    assert traceability_problems(files, ["AC1"]) == [
        ('tests/test_a.py: test_x does not say which criterion it covers: put a comment such as '
        '"# AC1: ..." on the line right above "def test_x"'),
        "no test covers ['AC1']",
    ]


def test_a_syntax_error_quotes_the_broken_line():
    # Gemini wrote "----)" where a ")" belonged; told only "line 10", it repeated it on every retry.
    source = "def test_a():\n    x = f(\n        1\n        ----)\n    assert x\n"
    assert check_source("tests/test_a.py", source) == [
        'tests/test_a.py: syntax error on line 4: "----)": invalid syntax']
    assert check_source("tests/test_a.py", "x = 1\n\n  y = 2\n") == [
        'tests/test_a.py: syntax error on line 3: "y = 2": unexpected indent']
    # No line to quote (a blank one, or none at all): the message stays as before.
    assert check_source("tests/test_a.py", "def test_a():\n\x0c\n") == [
        "tests/test_a.py: syntax error on line 2: expected an indented block after function definition on line 1"]
    assert check_source("tests/test_a.py", "x = 1\x00\n") == [
        "tests/test_a.py: syntax error on line None: source code string cannot contain null bytes"]
