"""T2.4.2: the real Gemini run of NP-101, replayed, gives the same verdicts (issue #53).

The reply in evaluation/recordings/gemini/ was recorded once by evaluation/record_gemini.py and
never edited. Replaying it needs no key and no network, so CI checks it on every push.
"""

import json
import re

import pytest

from tester_agent.generation.generator import PROMPT_VERSION
from tester_agent.pipeline import TesterAgent
from tests.conftest import ROOT

pytestmark = pytest.mark.integration

RECORDINGS = ROOT / "evaluation" / "recordings" / "gemini"


def test_the_recording_says_where_it_came_from():
    meta = json.loads((RECORDINGS / "NP-101.T2.1.meta.json").read_text(encoding="utf-8"))
    assert meta["provider"] == "gemini" and meta["model"].startswith("gemini-")
    assert meta["prompt"] == PROMPT_VERSION  # re-record when the prompt version changes
    assert meta["tokens"] > 0 and meta["verdict_when_recorded"] == "succeeded"


@pytest.fixture
def replay(make_env, isolated_sandbox):
    def run(variant):
        env = make_env(variant, commit_builder_change=False)
        env.cfg.llm.provider = "replay"
        env.cfg.llm.responses_dir = RECORDINGS
        return TesterAgent(env.cfg).run(env.envelope())

    return run


def test_replayed_gemini_tests_pass_the_correct_change(replay):
    result = replay("correct")

    assert result.status == "succeeded", result.outputs.summary
    assert result.errors == [] and result.outputs.defects == []
    assert result.metrics.tokens == 0  # replay never calls the model


def test_replayed_gemini_tests_catch_the_seeded_bug(replay):
    result = replay("seeded")

    assert result.status == "failed", result.outputs.summary
    assert [e.code for e in result.errors] == ["defects_found"]
    blocking = [d for d in result.outputs.defects if d.severity in ("critical", "high")]
    assert blocking and all("AC2" in d.description for d in blocking)
    # The exact-balance boundary test (prompt rule 2) is the one that catches `>=` for `>`.
    # (Its name changes with each recording: test_refund_equal_to_captured_is_accepted_and_returns_balance in v4.)
    assert any(re.search(r"::test_refund_equal_to_\w+", d.description) for d in blocking)
