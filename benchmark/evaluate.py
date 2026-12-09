"""Run the attribution benchmark and compare against naive baselines."""

from __future__ import annotations

import argparse
import json
import random
from collections import Counter
from pathlib import Path
from typing import Any

from agentledger.attribution import (
    BUDGET_EXCEEDED,
    GATE_REFUSED,
    MODEL_ERROR,
    TOOL_ERROR,
    UNKNOWN,
)
from agentledger.manifest import load_manifest
from agentledger.runner import execute_run
from agentledger.tape import CONTROL, TOOL_CALL, TapeEntry, TapeReader

from .scenarios import SCENARIOS, materialise


def last_step_baseline(entries: list[TapeEntry]) -> str:
    """What a team would try first: blame whatever happened last."""
    if not entries:
        return UNKNOWN
    last = entries[-1]
    if last.kind == CONTROL:
        return BUDGET_EXCEEDED if last.name == "budget" else GATE_REFUSED
    if last.kind == TOOL_CALL:
        return TOOL_ERROR
    return MODEL_ERROR


def majority_baseline(labels: list[str]) -> str:
    return Counter(labels).most_common(1)[0][0]


def evaluate(work_dir: Path, seed: int = 20261209) -> dict[str, Any]:
    work_dir = Path(work_dir)
    records: list[dict[str, Any]] = []
    for scenario in SCENARIOS:
        config, model = materialise(scenario, work_dir)
        run_dir = work_dir / scenario.name / "run"
        execute_run(config, run_dir, base_dir=work_dir / scenario.name, model=model)
        manifest = load_manifest(run_dir)
        entries = TapeReader(run_dir / "tape.jsonl").verify()
        records.append(
            {
                "name": scenario.name,
                "expected": scenario.cause,
                "predicted": manifest.attribution["cause"],
                "last_step": last_step_baseline(entries),
                "verdict": manifest.verdict["status"],
            }
        )

    labels = [record["expected"] for record in records]
    majority = majority_baseline(labels)
    rng = random.Random(seed)
    causes = sorted(set(labels))
    for record in records:
        record["majority"] = majority
        record["random"] = rng.choice(causes)

    total = len(records)
    accuracy = {
        key: sum(1 for record in records if record[key] == record["expected"]) / total
        for key in ("predicted", "last_step", "majority", "random")
    }
    per_cause: dict[str, dict[str, int]] = {}
    for record in records:
        bucket = per_cause.setdefault(record["expected"], {"correct": 0, "total": 0})
        bucket["total"] += 1
        bucket["correct"] += int(record["predicted"] == record["expected"])

    return {
        "scenarios": total,
        "accuracy": accuracy,
        "per_cause": per_cause,
        "mismatches": [
            {"name": r["name"], "expected": r["expected"], "predicted": r["predicted"]}
            for r in records
            if r["predicted"] != r["expected"]
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(prog="benchmark")
    parser.add_argument("--work", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(evaluate(args.work), ensure_ascii=False, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
