"""Command line for the Tester.

    tester-agent validate --task task.json
    tester-agent run --task task.json [--config config.yaml]

Exit codes for `validate`:
  0  the envelope is valid (a one-line JSON summary on stdout)
  1  the file could not be read
  2  the envelope was rejected (the rejection as JSON on stderr: rejected, code, message, run_id, task_id)

`run` uses the same codes: 0 means a result was returned (inspect its status),
1 means a file, configuration, or provider error, and 2 means the task was rejected.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import ConfigError, load_config
from .contract import EnvelopeRejected, parse_task
from .pipeline import TesterAgent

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


def _run(args: argparse.Namespace) -> int:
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
    try:
        result = TesterAgent(load_config(args.config)).run(task)
    except (ConfigError, NotImplementedError, OSError) as e:
        print(json.dumps({"error": str(e)}), file=sys.stderr)
        return EXIT_IO
    print(json.dumps(result.to_dict()))
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="tester-agent", description="Team 3 Tester Agent")
    sub = parser.add_subparsers(dest="command", required=True)
    v = sub.add_parser("validate", help="check a task envelope without running anything")
    v.add_argument("--task", required=True, help="path to a task envelope (JSON)")
    v.set_defaults(func=_validate)
    run = sub.add_parser("run", help="run the Tester on a task envelope")
    run.add_argument("--task", required=True, help="path to a task envelope (JSON)")
    run.add_argument("--config", default=None,
                     help="path to trusted configuration (YAML); default: TESTER_CONFIG, then "
                          "config/tester.config.yaml in a checkout, then the copy in the package")
    run.set_defaults(func=_run)
    args = parser.parse_args(argv)
    return args.func(args)
