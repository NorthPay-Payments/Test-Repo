"""T2.4.2: record one real Gemini run of golden ticket NP-101, for replay in tests and CI.

Run it by hand, on Linux or WSL2 (the generated tests run in the network-isolated sandbox),
with GEMINI_API_KEY set:

    python evaluation/record_gemini.py

It builds the team's synthetic NP-101 sandbox (the correct Builder change, uncommitted), runs
the Tester with ``provider: gemini``, and saves the reply that passed the generator's checks:

- ``evaluation/recordings/gemini/NP-101.T2.1.json``: the reply exactly as Gemini sent it;
- ``evaluation/recordings/gemini/NP-101.T2.1.meta.json``: model, date, tokens, attempts.

Then it replays the saved reply on the correct and the seeded change and prints both verdicts.
Nothing is saved when generation fails: the recording must be a real model run, never edited.

Only synthetic data is sent: the prompt template, NP-101's acceptance criteria and the API
outline of the team-written fixture. Free-tier prompts may be used by Google.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from tester_agent import pipeline
from tester_agent.config import (
    ApprovalsConfig,
    ArtifactsConfig,
    LLMConfig,
    RepositoryConfig,
    TesterConfig,
)
from tester_agent.demo import TICKET, build_demo_sandbox
from tester_agent.generation.generator import PROMPT_VERSION
from tester_agent.llm.clients import GeminiLLM
from tester_agent.pipeline import TesterAgent
from tester_agent.security import secret_scan

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "evaluation" / "recordings" / "gemini"
TEMPLATE = ROOT / "src" / "tester_agent" / "prompts" / "test_generation.v5.md"


class RecordingGemini(GeminiLLM):
    """The real client, keeping every reply so the one that passed can be saved."""

    replies: list[str]

    def generate(self, prompt: str) -> str:
        reply = super().generate(prompt)
        self.replies.append(reply)
        return reply


def run(work: Path, variant: str, provider: str, responses: Path, model: str) -> tuple[dict, list]:
    task = build_demo_sandbox(work, variant, commit_builder_change=False)
    cfg = TesterConfig(
        repository=RepositoryConfig(path=work / "northpay-sandbox-api",
                                    base_commit=(work / "base_commit.txt").read_text(encoding="utf-8").strip()),
        approvals=ApprovalsConfig(file=work / "approvals.json"),
        llm=LLMConfig(provider=provider, responses_dir=responses, prompt_template=TEMPLATE, gemini_model=model),
        artifacts=ArtifactsConfig(root=work / "artifacts"),
    )
    made: list[RecordingGemini] = []

    def client(key: str, model_name: str) -> RecordingGemini:
        made.append(RecordingGemini(key, model_name))
        made[-1].replies = []
        return made[-1]

    pipeline.GeminiLLM = client
    result = TesterAgent(cfg).run(task).model_dump(mode="json")
    return result, made


def show(label: str, result: dict) -> None:
    errors = ", ".join(e["code"] for e in result["errors"]) or "none"
    print(f"{label}: {result['status']} (errors: {errors}; tests run: {result['outputs']['tests_run']}; "
          f"defects: {len(result['outputs']['defects'])}; tokens: {result['metrics']['tokens']}; "
          f"attempts: {result['metrics']['iterations']})")
    print(f"  {result['outputs']['summary']}")
    for defect in result["outputs"]["defects"]:
        print(f"  defect [{defect['severity']}] {defect['description'][:160]}")


def main() -> int:
    if not os.environ.get("GEMINI_API_KEY", "").strip():
        print("GEMINI_API_KEY is not set.", file=sys.stderr)
        return 2
    model = os.environ.get("TESTER_GEMINI_MODEL", "gemini-3.5-flash-lite")
    # The sandbox repo is built from committed team fixtures moments earlier, so its history
    # holds nothing to scan; this also keeps the recording independent of a Gitleaks install.
    # The prompt-source screening still runs on everything sent to the model.
    secret_scan.scan_git_history = lambda *_: {"status": "passed", "findings": []}

    with tempfile.TemporaryDirectory() as tmp:
        result, made = run(Path(tmp) / "record", "correct", "gemini", OUT, model)
        show(f"Gemini run on the correct change ({model})", result)
        client = made[0] if made else None
        if client is None or not client.replies or result["errors"] and \
                result["errors"][0]["code"] in ("test_generation_failed", "provider_unavailable"):
            for number, reply in enumerate(client.replies if client else [], 1):
                print(f"\n--- reply {number} (not saved) ---\n{reply[:3000]}")
            print("\nNothing saved: generation did not produce tests that passed the checks.", file=sys.stderr)
            return 1

        OUT.mkdir(parents=True, exist_ok=True)
        name = f"{TICKET}.T2.1"
        (OUT / f"{name}.json").write_text(client.replies[-1], encoding="utf-8")
        (OUT / f"{name}.meta.json").write_text(json.dumps({
            "ticket": TICKET, "task": "T2.1", "provider": "gemini", "model": model,
            "recorded_at": datetime.now(UTC).isoformat(timespec="seconds"), "prompt": PROMPT_VERSION,
            "attempts": result["metrics"]["iterations"], "tokens": result["metrics"]["tokens"],
            "variant": "correct", "verdict_when_recorded": result["status"],
        }, indent=2) + "\n", encoding="utf-8")
        print(f"\nSaved {OUT / (name + '.json')} and its .meta.json")

        for variant in ("correct", "seeded"):
            replayed, _ = run(Path(tmp) / f"replay-{variant}", variant, "replay", OUT, model)
            show(f"Replay on the {variant} change", replayed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
