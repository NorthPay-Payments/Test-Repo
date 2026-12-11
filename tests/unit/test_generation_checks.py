import json

import pytest

from tester_agent.generation.generator import check_source, criteria_by_test, parse_response


def test_valid_source_passes():
    assert check_source("tests/test_a.py", "def test_a():\n    assert 1 + 1 == 2\n") == []


@pytest.mark.parametrize(
    "src, fragment",
    [
        ("def test_a(:\n", "syntax error"),
        ("def helper():\n    pass\n", "no test functions"),
        ("import subprocess\ndef test_a():\n    pass\n", "forbidden module"),
        ("from urllib.request import urlopen\ndef test_a():\n    pass\n", "forbidden module"),
        ("import os\ndef test_a():\n    os.system('ls')\n", "os.system"),
    ],
)
def test_unsafe_or_broken_sources_are_rejected(src, fragment):
    problems = check_source("tests/test_a.py", src)
    assert any(fragment in p for p in problems), problems


def test_parse_response_accepts_fenced_json():
    body = json.dumps({"files": [{"path": "tests/test_a.py", "content": "x", "criteria": ["AC1"]}]})
    files = parse_response("```json\n" + body + "\n```")
    assert files[0].path == "tests/test_a.py"


@pytest.mark.parametrize("text", ["{}", '{"files": []}', '{"files": [{"path": 1}]}', "nope"])
def test_parse_response_rejects_bad_shapes(text):
    with pytest.raises((ValueError, json.JSONDecodeError)):
        parse_response(text)


def test_criteria_by_test_reads_comments_above_tests():
    src = "# AC1: x\ndef test_a():\n    pass\n\n\n# AC2 and AC3\n@decorator\ndef test_b():\n    pass\n"
    assert criteria_by_test(src) == {"test_a": ["AC1"], "test_b": ["AC2", "AC3"]}


# Undefined names (evaluation run 2026-12-11: a stray "Ref" line made pytest fail to collect a
# correct NP-103 change's tests, so the run was inconclusive instead of asking the model again).

@pytest.mark.parametrize(("src", "name", "line"), [
    ("import unittest\nRef\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertTrue(1)\n",
     "Ref", 2),
    ("def test_a():\n    data = {}\n    assert dta == {}\n", "dta", 3),
    ("import unittest\nclass T(unittest.TestCase):\n    port = PORT\n    def test_a(self):\n        self.assertTrue(1)\n",
     "PORT", 3),
    ("def test_a():\n    assert helper() == 1\n", "helper", 2),
])
def test_a_name_the_file_never_binds_is_rejected(src, name, line):
    problems = check_source("tests/test_a.py", src)
    assert f"tests/test_a.py: line {line} uses '{name}', which is not defined or imported in this file" in problems


def test_each_undefined_name_is_reported_once_at_its_first_line():
    src = "def test_a():\n    assert b == 1\n    assert b == 2\n    assert a == 3\n"
    problems = [p for p in check_source("tests/test_a.py", src) if "not defined" in p]
    assert problems == ["tests/test_a.py: line 2 uses 'b', which is not defined or imported in this file",
                        "tests/test_a.py: line 4 uses 'a', which is not defined or imported in this file"]


@pytest.mark.parametrize("src", [
    ("import unittest\nimport json as j\nfrom unittest import TestCase as TC, mock\n"
     "class T(TC):\n    def test_a(self):\n        self.assertTrue(unittest and j and mock)\n"),
    "import xml.dom\ndef test_a():\n    assert xml is not None\n",
    "def test_a():\n    f = lambda v: v * 2\n    assert [x for x in range(2)] and {k: k for k in 'a'} and f(1)\n",
    "def test_a():\n    for i in range(1):\n        pass\n    assert i == 0\n",
    "def test_a():\n    if (n := 3):\n        assert n == 3\n",
    "def test_a():\n    try:\n        int('x')\n    except ValueError as error:\n        assert error\n",
    "count = 0\ndef bump():\n    global count\n    count += 1\ndef test_a():\n    bump()\n    assert count == 1\n",
    "def test_a():\n    def inner():\n        inner_value = 1\n        return inner_value\n    assert inner() == 1\n",
    ("def test_a():\n    match {'k': 1, 'z': 2}:\n        case {'k': v, **rest}:\n            assert v == 1 and rest\n"
     "    match [1, 2]:\n        case [first, *others]:\n            assert first and others\n"),
    ("import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertTrue(len(str(T)))\n"
     "if __name__ == '__main__':\n    unittest.main()\n"),
    "x = 1\ndel x\ndef test_a():\n    assert True\n",
    "from unittest.mock import *\ndef test_a():\n    assert MagicMock\n",
])
def test_names_the_file_binds_or_python_provides_are_accepted(src):
    problems = check_source("tests/test_a.py", src)
    assert not [p for p in problems if "not defined" in p], problems


def test_the_recorded_gemini_reply_has_no_undefined_names():
    """A real model reply must not be refused by this check (no false rejections)."""
    from pathlib import Path

    from tester_agent.generation.generator import parse_reply

    recordings = Path(__file__).parents[2] / "evaluation" / "recordings"
    replies = [path for path in sorted(recordings.rglob("*.json")) if not path.name.endswith(".meta.json")]
    files = [file for path in replies for file in parse_reply(path.read_text(encoding="utf-8"))[0]]
    assert len(files) >= 3, replies  # the mock, Gemini and Target_Repo recordings
    for generated in files:
        assert not [p for p in check_source(generated.path, generated.content) if "not defined" in p]
