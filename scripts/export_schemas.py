"""Regenerate contracts/schemas/*.json from the Pydantic contract models.

    python scripts/export_schemas.py          # write files
    python scripts/export_schemas.py --check  # exit 1 if committed schemas are stale
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from tester_agent.contract import ResultEnvelope, TaskEnvelope

OUT = Path(__file__).resolve().parents[1] / "contracts" / "schemas"
SCHEMAS = {
    "tester_task.v0.1.schema.json": (TaskEnvelope, "Tester task envelope (Orchestrator to Tester)"),
    "tester_result.v0.1.schema.json": (ResultEnvelope, "Tester result envelope (Tester to Orchestrator)"),
}


def render() -> dict[str, str]:
    out = {}
    for name, (model, title) in SCHEMAS.items():
        schema = model.model_json_schema()
        schema = {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "$id": f"https://northpay.invalid/contracts/{name}",
            **schema,
            "title": title,
        }
        out[name] = json.dumps(schema, indent=2, sort_keys=True) + "\n"
    return out


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    rendered = render()
    stale = [n for n, text in rendered.items() if not (OUT / n).exists() or (OUT / n).read_text() != text]
    if args.check:
        if stale:
            print("stale schemas (run scripts/export_schemas.py): " + ", ".join(stale), file=sys.stderr)
            return 1
        return 0
    OUT.mkdir(parents=True, exist_ok=True)
    for name, text in rendered.items():
        (OUT / name).write_text(text, encoding="utf-8")
        print(f"wrote {OUT / name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
