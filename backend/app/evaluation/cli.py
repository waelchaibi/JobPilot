"""Command-line entry points for the evaluation laboratory."""

from __future__ import annotations

import argparse
import json
import sys

from app.evaluation.dataset import seed_dataset
from app.evaluation.db import EvalSessionLocal, reset_eval_engine
from app.evaluation.isolation import (
    ensure_eval_database,
    migrate_eval_database,
    prove_isolation,
    reset_eval_database,
)
from app.evaluation.runner import run_evaluation
from app.evaluation.service import export_latest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="JobPilot isolated evaluation laboratory")
    parser.add_argument(
        "command",
        choices=["start", "stop", "reset", "run", "export", "prove-isolation", "status"],
    )
    args = parser.parse_args(argv)

    if args.command == "start":
        ensure_eval_database()
        migrate_eval_database()
        reset_eval_engine()
        db = EvalSessionLocal()
        try:
            result = seed_dataset(db)
        finally:
            db.close()
        print(json.dumps({"status": "started", **result}, indent=2))
        return 0
    if args.command == "stop":
        reset_eval_engine()
        print(
            json.dumps(
                {
                    "status": "stopped",
                    "note": "Evaluation engine disposed. Databases were not dropped.",
                }
            )
        )
        return 0
    if args.command == "reset":
        print(json.dumps(reset_eval_database(), indent=2))
        return 0
    if args.command == "run":
        ensure_eval_database()
        migrate_eval_database()
        db = EvalSessionLocal()
        try:
            report = run_evaluation(db)
        finally:
            db.close()
        print(json.dumps({"run_id": report["run_id"], "metrics": report["metrics"]}, indent=2))
        return 0
    if args.command == "export":
        print(json.dumps(export_latest(), indent=2, default=str))
        return 0
    if args.command == "prove-isolation":
        print(json.dumps(prove_isolation(), indent=2, default=str))
        return 0
    print(
        json.dumps(
            {
                "eval": "jobpilot_eval",
                "commands": ["start", "stop", "reset", "run", "export"],
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
