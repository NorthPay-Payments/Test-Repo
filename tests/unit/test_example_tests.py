"""Prompt v3: the existing tests the Builder did not change are shown in full, as examples.

On 2026-12-10, running Team 4's setup on the real Target_Repo, Gemini refunded payments it
never created (POST /payments/1/refunds ...), got 404 and reported a correct change as failed.
The only example of creating and capturing a payment was inside an existing test, which the
outline (signatures only) never showed.
"""

import pytest

from tester_agent import pipeline
from tester_agent.execution.diffparse import FileChange
from tester_agent.generation.generator import PROMPT_VERSION, build_prompt
from tester_agent.pipeline import (
    EXAMPLE_TESTS_MAX_CHARS,
    TesterAgent,
    _example_tests,
    _prompt_template,
)

_SYNTHETIC_SECRET = "ghp_" + "A1b2C3d4" * 4 + "Wxyz"


def _tests(tmp_path, files):
    (tmp_path / "tests").mkdir(exist_ok=True)
    for name, text in files.items():
        (tmp_path / "tests" / name).write_text(text, encoding="utf-8")


def test_unchanged_tests_are_examples_and_changed_ones_are_not(tmp_path):
    _tests(tmp_path, {"test_api.py": "# base\n", "test_refunds.py": "# the Builder's\n"})
    changes = {"app.py": FileChange("app.py"), "tests/test_refunds.py": FileChange("tests/test_refunds.py")}
    assert _example_tests(tmp_path, changes) == {"tests/test_api.py": "# base\n"}


def test_no_examples_when_the_change_cannot_be_read(tmp_path):
    _tests(tmp_path, {"test_api.py": "# base\n"})
    assert _example_tests(tmp_path, None) == {}


def test_no_tests_folder_means_no_examples(tmp_path):
    assert _example_tests(tmp_path, {}) == {}


def test_examples_stop_at_the_size_cap_but_smaller_files_still_fit(tmp_path):
    big = "#" * (EXAMPLE_TESTS_MAX_CHARS - 10) + "\n"
    _tests(tmp_path, {"test_a.py": big, "test_b.py": "x" * 50 + "\n", "test_c.py": "# small\n"})
    examples = _example_tests(tmp_path, {})
    assert list(examples) == ["tests/test_a.py", "tests/test_c.py"]
    assert sum(map(len, examples.values())) <= EXAMPLE_TESTS_MAX_CHARS


def test_a_file_exactly_at_the_cap_fits(tmp_path):
    _tests(tmp_path, {"test_a.py": "#" * (EXAMPLE_TESTS_MAX_CHARS - 1) + "\n"})
    assert list(_example_tests(tmp_path, {})) == ["tests/test_a.py"]


def test_the_cap_is_12000_characters():
    assert EXAMPLE_TESTS_MAX_CHARS == 12_000


def test_prompt_v3_shows_the_examples_and_asks_for_set_up():
    assert PROMPT_VERSION == "test_generation.v4"
    template = _prompt_template(pipeline.Path("missing.md"))
    assert template.startswith("<!-- test_generation.v4")
    assert "create a\n   payment and capture it before refunding it" in template
    assert "Never assume that any data already exists" in template
    prompt = build_prompt(template, ticket_id="NP-1", task_title="Refunds", criteria=[("AC1", "x")],
                          api={}, write_roots=["tests/"], feedback=[],
                          examples={"tests/test_api.py": "def test_a():\n    assert 1\n\n",
                                    "tests/test_b.py": "def test_b():\n    assert 2\n"})
    assert ("<example_tests>\n# tests/test_api.py\ndef test_a():\n    assert 1\n\n"
            "# tests/test_b.py\ndef test_b():\n    assert 2\n</example_tests>") in prompt
    assert "{examples}" not in prompt


def test_without_examples_the_prompt_says_so():
    template = _prompt_template(pipeline.Path("missing.md"))
    for examples in (None, {}):
        prompt = build_prompt(template, ticket_id="NP-1", task_title="Refunds", criteria=[("AC1", "x")],
                              api={}, write_roots=["tests/"], feedback=[], examples=examples)
        assert "<example_tests>\n(no existing tests)\n</example_tests>" in prompt


@pytest.fixture
def capture(monkeypatch):
    prompts = []

    class Client:
        tokens_used = 0

        def generate(self, prompt):
            prompts.append(prompt)
            return "not json"

    monkeypatch.setattr(pipeline, "_client", lambda *_: Client())
    return prompts


def test_the_pipeline_sends_the_base_tests_as_examples(make_env, capture, sandbox_off):
    env = make_env("correct", commit_builder_change=False)  # the change arrives uncommitted, as from Team 4
    TesterAgent(env.cfg).run(env.envelope())

    examples = capture[0][capture[0].index("<example_tests>"):capture[0].index("</example_tests>")]
    assert "# tests/test_api.py\n" in examples and "def test_create_and_capture(self):" in examples
    assert "tests/test_refunds.py" not in examples  # the Builder's tests stay out


def test_a_secret_in_an_example_test_stops_the_run(make_env, capture):
    env = make_env("correct", commit_builder_change=False)
    (env.repo / ".gitignore").write_text("tests/test_local_*.py\n", encoding="utf-8")  # unchanged, not in git
    (env.repo / "tests" / "test_local_settings.py").write_text(f'TOKEN = "{_SYNTHETIC_SECRET}"\n', encoding="utf-8")
    result = TesterAgent(env.cfg).run(env.envelope())

    assert (result.status, result.errors[0].code) == ("blocked_by_guardrail", "prompt_source_secret_detected")
    assert capture == [] and _SYNTHETIC_SECRET not in result.model_dump_json()


def test_the_outline_shows_class_attributes_such_as_routes():
    from tester_agent.generation.generator import api_shape

    source = ('import re\n\n\nclass PaymentHandler:\n    payments = {}\n'
              '    refund_path = re.compile(r"^/payments/([^/]+)/refunds$")\n    LIMIT = 500\n'
              '    def do_POST(self):\n        if amount > remaining:\n            pass\n')
    assert api_shape(source).splitlines() == [
        "class PaymentHandler:",
        "    refund_path = re.compile('^/payments/([^/]+)/refunds$')",
        "    LIMIT = 500",
        "    def do_POST(self): ...",
    ]
