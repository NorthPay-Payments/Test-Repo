"""Backup demo: the Tester's main outcomes, offline, in about a minute.

Use it when live Gemini or Team 4's manager is not available during a demo. Nothing reaches
the network: the model's reply is the recorded Gemini reply for NP-101
(evaluation/recordings/gemini/NP-101.T2.1.json, prompt v5), replayed. Everything else is real:
approval check, Gitleaks, the reply checks, the network-isolated sandbox, pytest and coverage,
Bandit, the secret scan, the verdict and the reports.

Run on Linux or WSL2 (generated tests only run where the network can be isolated), from the
repository root, with the Tester installed (pip install -e .) and Gitleaks 8.19.1 or newer:

    python scripts/backup_demo.py              # all five scenarios
    python scripts/backup_demo.py 1 2          # only some of them
    python scripts/backup_demo.py --keep DIR   # keep the reports and patches in DIR

Scenarios (all synthetic data, NP-101 partial refunds):
  1. Correct Builder change          -> succeeded, with generated_tests.patch for Team 4
  2. Seeded bug (exact balance)      -> failed / defects_found, high defect against AC2
  3. No recorded plan approval       -> blocked_by_guardrail / approval_missing
  4. A criterion that is not testable -> needs_clarification / untestable_criterion
  5. A secret in the Builder change  -> blocked_by_guardrail / secret_history_detected, before any model call
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

from tester_agent.config import (
    ApprovalsConfig,
    ArtifactsConfig,
    LLMConfig,
    RepositoryConfig,
    TesterConfig,
)
from tester_agent.demo import build_demo_sandbox
from tester_agent.pipeline import TesterAgent

ROOT = Path(__file__).resolve().parents[1]
RECORDINGS = ROOT / "evaluation" / "recordings" / "gemini"
TEMPLATE = ROOT / "src" / "tester_agent" / "prompts" / "test_generation.v5.md"
# Built from synthetic parts so no scanner flags this file itself.
FAKE_KEY = "sk_" + "live_" + "4eC39HqLyjWDarjtT1zdp7dc"

SCENARIOS = {
    "1": ("Correct Builder change", "correct", None),
    "2": ("Seeded bug: a refund of exactly the remaining balance is rejected", "seeded", None),
    "3": ("No recorded plan approval", "correct", "no_approval"),
    "4": ("A criterion that cannot be tested as written", "correct", "vague_criterion"),
    "5": ("The Builder's change adds a live-looking API key", "correct", "secret"),
}


def run(work: Path, variant: str, twist: str | None) -> dict:
    task = build_demo_sandbox(work, variant, commit_builder_change=False)
    repo = work / "northpay-sandbox-api"
    if twist == "no_approval":
        (work / "approvals.json").write_text("[]\n", encoding="utf-8")
    if twist == "vague_criterion":
        spec = task["inputs"]["task_spec"]  # a new list: the demo module's criteria are shared
        spec["acceptance"] = [*spec["acceptance"], "THE SYSTEM SHALL process refunds fast."]
    if twist == "secret":
        app = repo / "app.py"
        app.write_text(app.read_text(encoding="utf-8") + f'\nPAYMENTS_API_KEY = "{FAKE_KEY}"\n',
                       encoding="utf-8")
    cfg = TesterConfig(
        repository=RepositoryConfig(path=repo,
                                    base_commit=(work / "base_commit.txt").read_text(encoding="utf-8").strip()),
        approvals=ApprovalsConfig(file=work / "approvals.json"),
        llm=LLMConfig(provider="replay", responses_dir=RECORDINGS, prompt_template=TEMPLATE),
        artifacts=ArtifactsConfig(root=work / "artifacts"),
    )
    return TesterAgent(cfg).run(task).model_dump(mode="json")


def show(number: str, title: str, result: dict, seconds: float, artifacts: Path | None) -> None:
    errors = [e["code"] for e in result["errors"]]
    print(f"\n=== {number}. {title}")
    print(f"    status: {result['status']}" + (f" / {errors[0]}" if errors else ""))
    print(f"    tests run: {result['outputs']['tests_run']}, defects: {len(result['outputs']['defects'])}, "
          f"attempts: {result['metrics']['iterations']}, {seconds:.1f} s")
    for defect in result["outputs"]["defects"][:3]:
        print(f"    defect [{defect['severity']}] {defect['description'].splitlines()[0][:150]}")
    if result["errors"] and not result["outputs"]["defects"]:
        print(f"    why: {result['errors'][0]['message'][:220]}")
    kinds = [a["type"] for a in result["artifacts"]]
    if kinds:
        print(f"    artifacts: {', '.join(kinds)}" + (f"  (in {artifacts})" if artifacts else ""))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("scenarios", nargs="*", help=f"scenario numbers, from {', '.join(SCENARIOS)} (default: all)")
    parser.add_argument("--keep", type=Path, help="keep each scenario's work folder here")
    args = parser.parse_args(argv)
    unknown = [s for s in args.scenarios if s not in SCENARIOS]
    if unknown:
        parser.error(f"unknown scenario(s): {', '.join(unknown)}")
    wanted = args.scenarios or list(SCENARIOS)

    meta = json.loads((RECORDINGS / "NP-101.T2.1.meta.json").read_text(encoding="utf-8"))
    print(f"Replaying the recorded {meta['model']} reply ({meta['prompt']}, recorded {meta['recorded_at'][:10]}). "
          "No network is used.")
    base = args.keep.resolve() if args.keep else Path(tempfile.mkdtemp(prefix="tester-demo-"))
    try:
        for number in wanted:
            title, variant, twist = SCENARIOS[number]
            work = base / f"scenario-{number}"
            shutil.rmtree(work, ignore_errors=True)
            start = time.monotonic()
            result = run(work, variant, twist)
            show(number, title, result, time.monotonic() - start, work / "artifacts" if args.keep else None)
    finally:
        if not args.keep:
            shutil.rmtree(base, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
