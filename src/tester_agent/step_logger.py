import json
from pathlib import Path


class StepLogger:
    """Write structured JSONL logs for pipeline steps."""

    def __init__(
        self, log_file: Path, run_id: str, task_id: str
    ) -> None:
        self.log_file = Path(log_file)
        self.run_id = run_id
        self.task_id = task_id

    def log_step(self, step: str, outcome: str) -> None:
        entry = {
            "run_id": self.run_id,
            "task_id": self.task_id,
            "step": step,
            "outcome": outcome,
        }

        self.log_file.parent.mkdir(parents=True, exist_ok=True)

        with self.log_file.open("a", encoding="utf-8") as file:
            file.write(json.dumps(entry) + "\n")