"""Evaluation run (L5, #60): NP-101 to NP-103, correct and seeded change, N runs each, live model.

Run by hand on Linux or WSL2 (generated tests run in the network-isolated sandbox), with the
Tester installed, TESTER_LLM=gemini and GEMINI_API_KEY set, from outside this checkout:

    python evaluation/run_golden.py <Target_Repo clone> <work dir> <runs> [NP-101 ...]
    python evaluation/summarize.py <work dir>/results.jsonl

Each run clones Target_Repo, writes the team's synthetic change (correct or seeded, uncommitted)
and calls adapter.run the way Team 4's manager does. One JSON line per run goes to
<work dir>/results.jsonl; finished runs are skipped, so an interrupted run can be resumed.
Only synthetic data is sent to the model: the criteria below and the API outline of the change.
"""
import importlib.util
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

from tester_agent import adapter

HERE = Path(__file__).parent
target, work, runs = Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3])
only = sys.argv[4:]


def load(path):
    name = Path(path).stem
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


TICKETS = {
    "NP-101": (load(HERE.parent / "tests" / "contract" / "target_np101.py"), "Add partial refund validation", [
        "WHEN a refund exceeds the captured amount minus earlier refunds, THE SYSTEM SHALL return 422.",
        ("WHEN a refund is less than or equal to the captured amount minus earlier refunds, "
         "THE SYSTEM SHALL accept it and return the remaining refundable balance."),
        "IF a refund amount is zero or negative, THEN THE SYSTEM SHALL reject it with 422.",
    ], "np-101/refunds"),
    "NP-102": (load(HERE / "changes" / "np102_change.py"), "Replay a request with the same key", [
        ("WHEN POST /payments is repeated with the same Idempotency-Key and identical body, THE SYSTEM SHALL "
         "return the original payment with the original status code and create no new payment"),
        "WHEN POST /payments is sent without an Idempotency-Key, THE SYSTEM SHALL behave as it does today",
        "IF the Idempotency-Key is longer than 255 characters, THEN THE SYSTEM SHALL return 400",
    ], "np-102/idempotency"),
    "NP-103": (load(HERE / "changes" / "np103_change.py"), "Hold large refunds for approval", [
        ("IF a refund amount is greater than 500, THEN THE SYSTEM SHALL return 202 with status "
         "pending_approval and SHALL NOT reduce the refundable balance."),
        ("WHEN a refund amount is exactly 500, THE SYSTEM SHALL complete it without approval and return 201 "
         "with status completed."),
        "WHEN a refund amount is 500.01, THE SYSTEM SHALL hold it for approval with status pending_approval.",
    ], "np-103/refund-approval"),
}
EXPECTED = {"correct": "succeeded", "seeded": "failed"}
SEEDED_AC = {"NP-101": "AC2", "NP-102": "AC3", "NP-103": "AC2"}  # the criterion each seeded bug breaks

out = work / "results.jsonl"
work.mkdir(parents=True, exist_ok=True)
done = set()
if out.exists():
    for line in out.read_text(encoding="utf-8").splitlines():
        r = json.loads(line); done.add((r["ticket"], r["variant"], r["run"]))

for ticket, (mod, title, acceptance, branch) in TICKETS.items():
    if only and ticket not in only:
        continue
    for run in range(1, runs + 1):
        for variant in ("correct", "seeded"):
            if (ticket, variant, run) in done:
                continue
            root = work / f"{ticket}-{variant}-{run}"
            shutil.rmtree(root, ignore_errors=True); root.mkdir(parents=True)
            repo = root / "Target_Repo"
            subprocess.run(["git", "clone", "-q", "--no-hardlinks", str(target), str(repo)], check=True)
            base = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], check=True,
                                  capture_output=True, text=True).stdout.strip()
            mod.apply(repo, variant)
            run_id = f"run-9{ticket[-3:]}{run}"
            task = {
                "contract_version": "0.1", "run_id": run_id, "task_id": "t-001", "agent": "tester",
                "type": "verify_change",
                "inputs": {"ticket_id": ticket,
                           "task_spec": {"id": "S1.1", "title": title, "acceptance": acceptance},
                           "repo_ref": {"branch": branch, "base": "main"}},
                "constraints": {"allowed_paths": ["app.py", "tests/"], "no_new_dependencies": True,
                                "max_iterations": 3},
                "budget": {"max_tokens": 20000, "max_seconds": 120},
            }
            approval = {"gate": "PLAN_APPROVAL", "run_id": run_id, "approved": True,
                        "approved_by": "reviewer@northpay.test", "approved_at": "2026-12-10T00:00:00+00:00",
                        "why": "Team 3 evaluation run"}
            start = time.monotonic()
            try:
                result = adapter.run(task, str(repo), {"approval": approval, "base_commit": base,
                                                       "artifacts_dir": str(root / "artifacts"),
                                                       "check_commands": ["python -m unittest discover -s tests"]})
            except Exception as e:  # noqa: BLE001 - any crash is recorded as a wrong outcome, never hidden
                result = {"status": "crash", "errors": [{"code": type(e).__name__, "message": str(e)}],
                          "outputs": {"defects": [], "tests_run": 0, "summary": ""},
                          "metrics": {"tokens": 0, "iterations": 0}}
            seconds = round(time.monotonic() - start, 1)
            o = result["outputs"]
            row = {"ticket": ticket, "variant": variant, "run": run, "status": result["status"],
                   "errors": [e["code"] for e in result["errors"]],
                   "error_messages": [e["message"][:300] for e in result["errors"][:3]],
                   "right": result["status"] == EXPECTED[variant]
                            and (variant == "correct" or "defects_found" in [e["code"] for e in result["errors"]]),
                   "tests_run": o.get("tests_run"), "defects": [d["description"][:200] for d in o["defects"][:4]],
                   "tokens": result["metrics"].get("tokens"), "iterations": result["metrics"].get("iterations"),
                   "seconds": seconds,
                   "seeded_ac_hit": variant == "seeded"
                            and any(f"[{SEEDED_AC[ticket]}]" in d["description"] for d in o["defects"])}
            with out.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")
            print(f"{ticket} {variant} #{run}: {row['status']} {row['errors']} right={row['right']} "
                  f"tokens={row['tokens']} {seconds}s", flush=True)
            shutil.rmtree(repo, ignore_errors=True)
