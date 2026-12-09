"""Mutation-based evaluation of the attribution engine.

Every case starts from a clean, passing run, injects one to three faults at random
positions, re-seals the run so that it verifies, and asks the engine to name the cause.
The expected label comes from the injection, not from the engine.
"""

from __future__ import annotations

import argparse
import itertools
import json
import random
from pathlib import Path
from typing import Any

from agentledger.mutation import FAULTS, mutate_run
from agentledger.verify import verify_run

from .base import base_runs

DEFAULT_CASES = 400
DEFAULT_SEED = 20261209


def _case_plan(cases: int, rng: random.Random) -> list[tuple[str, ...]]:
    plan: list[tuple[str, ...]] = [()] + [(fault,) for fault in FAULTS]
    plan += list(itertools.combinations(FAULTS, 2))
    while len(plan) < cases:
        size = rng.randint(1, 3)
        plan.append(tuple(sorted(rng.sample(FAULTS, size))))
    return plan[:cases]


def evaluate(
    work_dir: Path, cases: int = DEFAULT_CASES, seed: int = DEFAULT_SEED
) -> dict[str, Any]:
    work_dir = Path(work_dir)
    rng = random.Random(seed)
    bases = base_runs(work_dir)

    records: list[dict[str, Any]] = []
    unverified: list[str] = []
    for index, faults in enumerate(_case_plan(cases, rng)):
        base = bases[index % len(bases)]
        name = f"case-{index:04d}"
        result = mutate_run(base, work_dir / "cases" / name, list(faults), rng)
        try:
            verify_run(work_dir / "cases" / name)
        except Exception as exc:  # a re-sealed run must verify; anything else is a bug
            unverified.append(f"{name}: {exc}")
        records.append({"name": name, **result})

    total = len(records)
    correct = sum(1 for record in records if record["predicted"] == record["expected"])

    per_cause: dict[str, dict[str, int]] = {}
    for record in records:
        bucket = per_cause.setdefault(record["expected"], {"correct": 0, "total": 0})
        bucket["total"] += 1
        bucket["correct"] += int(record["predicted"] == record["expected"])

    per_width: dict[str, dict[str, int]] = {}
    for record in records:
        bucket = per_width.setdefault(str(len(record["faults"])), {"correct": 0, "total": 0})
        bucket["total"] += 1
        bucket["correct"] += int(record["predicted"] == record["expected"])

    return {
        "cases": total,
        "accuracy": correct / total if total else 0.0,
        "per_expected_cause": per_cause,
        "per_fault_count": per_width,
        "unverified_runs": unverified,
        "mismatches": [
            {
                "name": r["name"],
                "faults": r["faults"],
                "surviving": r["surviving"],
                "expected": r["expected"],
                "predicted": r["predicted"],
            }
            for r in records
            if r["predicted"] != r["expected"]
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(prog="mutation-eval")
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--cases", type=int, default=DEFAULT_CASES)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = parser.parse_args()
    report = evaluate(args.work, args.cases, args.seed)
    print(json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
