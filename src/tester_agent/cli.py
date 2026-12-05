"""Command line for the Tester.

    tester-agent validate --task task.json

Exit codes for `validate`:
  0  the envelope is valid (a one-line JSON summary on stdout)
  1  the file could not be read
  2  the envelope was rejected (the rejection as JSON on stderr: rejected, code, message, run_id, task_id)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .contract import EnvelopeRejected, parse_task

EXIT_OK, EXIT_IO, EXIT_REJECTED = 0, 1, 2


def _validate(args: argparse.Namespace) -> int:
    try:
        raw = Path(args.task).read_bytes()
    except OSError as e:
        print(json.dumps({"error": f"cannot read {args.task}: {e.strerror or e}"}), file=sys.stderr)
        return EXIT_IO
    try:
        task = parse_task(raw)
    except EnvelopeRejected as e:
        print(json.dumps(e.to_dict()), file=sys.stderr)
        return EXIT_REJECTED
    print(json.dumps({"valid": True, "run_id": task.run_id, "task_id": task.task_id}))
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="tester-agent", description="Team 3 Tester Agent")
    sub = parser.add_subparsers(dest="command", required=True)
    v = sub.add_parser("validate", help="check a task envelope without running anything")
    v.add_argument("--task", required=True, help="path to a task envelope (JSON)")
    v.set_defaults(func=_validate)
    args = parser.parse_args(argv)
    return args.func(args)
