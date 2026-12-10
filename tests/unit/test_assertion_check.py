"""Issue #53: generated tests must check something, and the prompt shows the test helpers.

On 2026-12-10 Gemini replied to NP-101 with six tests whose bodies were only `pass`. They passed
the generation checks, ran, and passed on the seeded bug too. Two causes, both covered here:
nothing rejected a test without an assertion, and the prompt never showed the model the test
helper (test_api.ApiTestCase), the only allowed way to reach an API served over HTTP.
"""

import json

import pytest

from tester_agent import pipeline
from tester_agent.generation.generator import (
    PROMPT_VERSION,
    GeneratedFile,
    assertion_problems,
    build_prompt,
    generate_tests,
    helper_shape,
)
from tester_agent.pipeline import TesterAgent, _prompt_template, _test_helper_files

# The shape of the 2026-12-10 reply (synthetic NP-101 criteria): AC comments, empty bodies.
EMPTY_REPLY = (
    "import unittest\nfrom app import create_server\n\n\nclass TestRefundValidation(unittest.TestCase):\n"
    "    # AC1: a refund above the balance returns 422.\n    def test_refund_exceeds_balance_returns_422(self):\n"
    "        pass\n\n"
    "    # AC2: a valid refund returns the remaining balance.\n    def test_refund_valid_returns_balance(self):\n"
    "        pass\n\n"
    "    # AC3: a zero or negative refund is rejected.\n    def test_refund_zero_or_negative_rejected(self):\n"
    "        pass\n"
)
GOOD = (
    "from test_api import ApiTestCase\n\n\nclass T(ApiTestCase):\n"
    "    # AC1: a refund above the balance returns 422.\n    def test_a(self):\n"
    "        status, _ = self.call('POST', '/payments/1/refunds', {'amount': 101})\n"
    "        self.assertEqual(status, 422)\n"
)


def _file(content, path="tests/test_a.py"):
    return GeneratedFile(path, content, ["AC1"])


def _test(body):
    """One labelled test method with the given body, inside a TestCase."""
    lines = "\n".join("        " + line for line in body.splitlines())
    return f"import unittest\n\n\nclass T(unittest.TestCase):\n    # AC1: x\n    def test_a(self):\n{lines}\n"


# --- what counts as checking something ---------------------------------------------------------

@pytest.mark.parametrize("body", [
    "self.assertEqual(1, 1)",
    "self.assertIn('a', 'abc')",
    "assert 1 + 1 == 2",
    "with self.assertRaises(ValueError):\n    int('x')",
    "if True:\n    self.fail('reached')",
    "import pytest\nwith pytest.raises(ValueError):\n    int('x')",
    "for x in [1]:\n    self.assertTrue(x)",
])
def test_a_test_with_an_assertion_passes(body):
    assert assertion_problems([_file(_test(body))]) == []


@pytest.mark.parametrize("body", [
    "pass",
    "...",
    "'''Only a docstring.'''",
    "self.call('POST', '/payments')",
    "x = 1 + 1",
    "print('ran')",
])
def test_a_test_that_checks_nothing_is_rejected(body):
    problems = assertion_problems([_file(_test(body))])
    assert problems == [("tests/test_a.py: line 6 test 'test_a' has no assertion, so it can never fail; "
                         "check the result with self.assertEqual (or another assert)")]


def test_a_helper_in_the_same_file_that_asserts_counts():
    src = ("import unittest\n\n\nclass T(unittest.TestCase):\n"
           "    def check_status(self, status):\n        self.assertEqual(status, 422)\n\n"
           "    def check_twice(self, status):\n        self.check_status(status)\n\n"
           "    # AC1: direct helper\n    def test_a(self):\n        self.check_status(422)\n\n"
           "    # AC1: helper of a helper\n    def test_b(self):\n        self.check_twice(422)\n")
    assert assertion_problems([_file(src)]) == []


def test_helpers_defined_after_the_test_still_count():
    # Callers before callees, so one pass over the functions is not enough.
    src = ("import unittest\n\n\nclass T(unittest.TestCase):\n"
           "    # AC1: x\n    def test_a(self):\n        self.outer(422)\n\n"
           "    def outer(self, status):\n        self.middle(status)\n\n"
           "    def middle(self, status):\n        self.inner(status)\n\n"
           "    def inner(self, status):\n        self.assertEqual(status, 422)\n")
    assert assertion_problems([_file(src)]) == []


def test_a_module_level_helper_that_asserts_counts():
    src = ("def expect(a, b):\n    assert a == b\n\n\n"
           "# AC1: x\ndef test_a():\n    expect(1, 1)\n")
    assert assertion_problems([_file(src)]) == []


def test_a_helper_that_asserts_nothing_does_not_count():
    src = ("import unittest\n\n\nclass T(unittest.TestCase):\n"
           "    def send(self):\n        return 422\n\n"
           "    # AC1: x\n    def test_a(self):\n        self.send()\n")
    problems = assertion_problems([_file(src)])
    assert len(problems) == 1 and "test 'test_a' has no assertion" in problems[0]


def test_only_the_empty_test_is_named_and_every_file_is_checked():
    files = [_file(_test("self.assertTrue(True)")),
             _file(_test("pass"), path="tests/test_b.py"),
             _file("# AC1: x\ndef test_c():\n    pass\n\n\n# AC1: y\ndef test_d():\n    assert True\n",
                   path="tests/test_c.py")]
    problems = assertion_problems(files)
    assert len(problems) == 2
    assert problems[0].startswith("tests/test_b.py: line 6 test 'test_a'")
    assert problems[1].startswith("tests/test_c.py: line 2 test 'test_c'")


def test_a_non_test_function_without_an_assertion_is_fine():
    src = "def build():\n    return 1\n\n\n# AC1: x\ndef test_a():\n    assert build() == 1\n"
    assert assertion_problems([_file(src)]) == []


def test_a_file_that_does_not_parse_is_left_to_check_source():
    assert assertion_problems([_file("def test_a(:\n")]) == []


def test_a_file_that_does_not_parse_does_not_hide_the_next_one():
    files = [_file("def test_a(:\n"), _file(_test("pass"), path="tests/test_b.py")]
    problems = assertion_problems(files)
    assert len(problems) == 1 and problems[0].startswith("tests/test_b.py: line 6 test 'test_a'")


# --- the generation loop -----------------------------------------------------------------------

class _Scripted:
    def __init__(self, replies):
        self.replies, self.prompts, self.tokens_used = list(replies), [], 0

    def generate(self, prompt):
        self.prompts.append(prompt)
        return self.replies.pop(0)


def _reply(content):
    return json.dumps({"files": [{"path": "tests/test_refunds_generated.py", "content": content,
                                  "criteria": ["AC1", "AC2", "AC3"]}]})


def test_the_recorded_empty_reply_fails_generation(tmp_path):
    result = generate_tests(_Scripted([_reply(EMPTY_REPLY)]), lambda feedback: "", repo=tmp_path,
                            write_roots=["tests/"], criterion_ids=["AC1", "AC2", "AC3"], max_iterations=0,
                            local_modules=frozenset({"app"}))
    assert not result.ok and result.files == []
    assert len(result.problems) == 3 and all("has no assertion" in p for p in result.problems)


def test_the_problems_are_fed_back_and_a_real_test_is_accepted(tmp_path):
    model = _Scripted([_reply(EMPTY_REPLY), _reply(GOOD)])
    result = generate_tests(model, lambda feedback: "PROBLEMS: " + " | ".join(feedback), repo=tmp_path,
                            write_roots=["tests/"], criterion_ids=["AC1"], max_iterations=1,
                            local_modules=frozenset({"app", "test_api"}))
    assert result.ok and result.attempts == 2
    assert "test 'test_refund_exceeds_balance_returns_422' has no assertion" in model.prompts[1]


def test_a_file_that_already_exists_is_rejected_and_never_touched(tmp_path):
    (tmp_path / "tests").mkdir()
    existing = tmp_path / "tests" / "test_refunds_generated.py"
    existing.write_text("# the Builder's tests\n", encoding="utf-8")
    model = _Scripted([_reply(GOOD)])
    result = generate_tests(model, lambda feedback: "", repo=tmp_path, write_roots=["tests/"],
                            criterion_ids=["AC1"], max_iterations=0, local_modules=frozenset({"test_api"}))
    assert not result.ok
    assert result.problems == [("tests/test_refunds_generated.py already exists; write the tests in a new file "
                                "with another name")]
    assert existing.read_text(encoding="utf-8") == "# the Builder's tests\n"


def test_two_files_with_the_same_name_in_one_reply_are_rejected(tmp_path):
    twice = {"path": "tests/test_x.py", "content": GOOD, "criteria": ["AC1"]}
    model = _Scripted([json.dumps({"files": [twice, twice]})])
    result = generate_tests(model, lambda feedback: "", repo=tmp_path, write_roots=["tests/"],
                            criterion_ids=["AC1"], max_iterations=0, local_modules=frozenset({"test_api"}))
    assert result.problems == ["tests/test_x.py already exists; write the tests in a new file with another name"]


def test_prompt_v2_asks_for_a_new_file_name():
    template = _prompt_template(pipeline.Path("missing.md"))
    assert "must not\n   be the name of an existing file" in template


def test_traceability_and_assertion_problems_are_reported_together(tmp_path):
    unlabelled = "def test_a():\n    pass\n"
    result = generate_tests(_Scripted([_reply(unlabelled)]), lambda feedback: "", repo=tmp_path,
                            write_roots=["tests/"], criterion_ids=["AC1"], max_iterations=0)
    assert any("does not say which criterion" in p for p in result.problems)
    assert any("has no assertion" in p for p in result.problems)


# --- the helper outline in the prompt ----------------------------------------------------------

HELPER = (
    "import http.client\nimport unittest\n\nfrom app import create_server\n\nSECRET_PORT = 1\n\n\n"
    "class ApiTestCase(unittest.TestCase):\n"
    "    @classmethod\n    def setUpClass(cls):\n        cls.server = create_server(port=0)\n\n"
    "    def call(self, method, path, body=None):\n        conn = http.client.HTTPConnection('x')\n"
    "        return 200, {}\n\n"
    "    def test_inherited(self):\n        self.assertTrue(True)\n\n\n"
    "class PaymentTests(ApiTestCase):\n    def test_create(self):\n        self.assertEqual(1, 1)\n\n\n"
    "def make_payment(amount, currency='USD'):\n    return {'amount': amount}\n\n\n"
    "def test_module_level():\n    assert True\n"
)


def test_helper_shape_lists_reusable_signatures_only():
    shape = helper_shape(HELPER)
    assert shape.splitlines() == [
        "class ApiTestCase(unittest.TestCase):",
        "    def setUpClass(cls): ...",
        "    def call(self, method, path, body=None): ...  # returns (200, {})",
        "def make_payment(amount, currency='USD'): ...  # returns {'amount': amount}",
    ]
    assert "HTTPConnection" not in shape and "PaymentTests" not in shape and "test_" not in shape


def test_helper_shape_lists_every_distinct_return():
    src = ("def pick(x):\n    if x:\n        return 1\n    if x is None:\n        return\n"
           "    if x == 0:\n        return 1\n    return 'two'\n")
    assert helper_shape(src) == "def pick(x): ...  # returns 1 or 'two'"


def test_helper_shape_without_bases_or_helpers():
    assert helper_shape("class Plain:\n    def go(self): ...\n") == "class Plain:\n    def go(self): ..."
    assert helper_shape("import unittest\n\n\ndef test_x():\n    assert True\n") == ""
    assert helper_shape("def broken(:\n") == ""


def test_test_helper_files_reads_tests_folder(tmp_path):
    assert _test_helper_files(tmp_path) == {}
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_api.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "tests" / "notes.txt").write_text("not python", encoding="utf-8")
    assert _test_helper_files(tmp_path) == {"tests/test_api.py": "x = 1\n"}
    (tmp_path / "tests" / "bad.py").write_bytes(b"\xff\xfe\x00")
    with pytest.raises(pipeline.DependencyExtractionError, match="could not be safely decoded or read"):
        _test_helper_files(tmp_path)


def test_prompt_v2_asks_for_helpers_and_assertions():
    assert PROMPT_VERSION == "test_generation.v4"
    template = _prompt_template(pipeline.Path("missing.md"))
    assert template.startswith("<!-- test_generation.v4")
    assert "Reach the code through them" in template and "Never start a server" in template
    assert "Every test must check the result with an assertion" in template
    prompt = build_prompt(template, ticket_id="NP-1", task_title="Refunds", criteria=[("AC1", "x")],
                          api={"app.py": "def create_server(port=8000): ...",
                               "tests/test_api.py": helper_shape(HELPER)},
                          write_roots=["tests/"], feedback=[])
    assert "# tests/test_api.py\nclass ApiTestCase(unittest.TestCase):" in prompt
    assert "{" + "api_shape}" not in prompt


def test_the_pipeline_shows_the_helper_and_rejects_the_empty_reply(make_env, monkeypatch, sandbox_off):
    env = make_env("correct", commit_builder_change=False)
    client = _Scripted([_reply(EMPTY_REPLY)] * 10)
    monkeypatch.setattr(pipeline, "_client", lambda *_: client)
    result = TesterAgent(env.cfg).run(env.envelope())

    assert result.status == "failed", result.outputs.summary
    assert {e.code for e in result.errors} == {"test_generation_failed"}
    assert all("has no assertion" in e.message for e in result.errors)
    assert f"prompt {PROMPT_VERSION}" in result.outputs.summary
    prompt = client.prompts[0]
    assert "# tests/test_api.py\nclass ApiTestCase(unittest.TestCase):" in prompt
    assert "    def call(self, method, path, body=None): ...  # returns (response.status, data)" in prompt
    outline = prompt[prompt.index("<api_shape>"):prompt.index("</api_shape>")]
    assert "HTTPConnection" not in outline  # the outline is signatures only, never bodies
    examples = prompt[prompt.index("<example_tests>"):prompt.index("</example_tests>")]
    assert "# tests/test_api.py\nimport http.client" in examples  # unchanged tests, in full
    assert "test_refunds.py" not in examples  # the Builder changed it, so it is left out
    assert "has no assertion" in client.prompts[1]


def test_the_pipeline_accepts_a_reply_that_uses_the_helper(make_env, monkeypatch, sandbox_off):
    env = make_env("correct", commit_builder_change=False)
    recording = (env.cfg.llm.responses_dir / "NP-101.T2.1.json").read_text(encoding="utf-8")
    monkeypatch.setattr(pipeline, "_client", lambda *_: _Scripted([recording]))
    result = TesterAgent(env.cfg).run(env.envelope())

    # Generation passed; the run then stops where the sandbox is switched off.
    assert result.status == "blocked_by_guardrail", result.outputs.summary
    assert {e.code for e in result.errors} == {"sandbox_unavailable"}
