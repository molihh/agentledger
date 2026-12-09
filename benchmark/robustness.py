"""Objective property measurements for the recording, verification and diff machinery.

Unlike the attribution benchmark, nothing here depends on a judgement call: a replay
either reproduces the bytes or it does not, a tampered run is either rejected or it is
not, and a diff either points at the mutated step or it does not.
"""

from __future__ import annotations

import argparse
import json
import random
import shutil
from collections import Counter
from pathlib import Path
from typing import Any

from agentledger.diff import OUTPUT_CHANGED, diff_runs
from agentledger.errors import LedgerError
from agentledger.manifest import load_manifest, receipt_path
from agentledger.mutation import Target, reseal
from agentledger.replay import replay_run
from agentledger.tape import TapeReader
from agentledger.verify import verify_run

from .base import base_runs

DEFAULT_SEED = 20261209
DEFAULT_TAMPERS = 200


def replay_fidelity(work_dir: Path, runs: list[Path]) -> dict[str, Any]:
    records: list[dict[str, Any]] = []
    for index, run_dir in enumerate(runs):
        out_dir = work_dir / "replay" / f"{index:03d}"
        result = replay_run(run_dir, out_dir)
        original_tape = (run_dir / "tape.jsonl").read_bytes()
        replay_tape = (out_dir / "tape.jsonl").read_bytes()
        records.append(
            {
                "run": run_dir.name,
                "status": result["status"],
                "digest_match": result["original_manifest_digest"]
                == result["replay_manifest_digest"],
                "tape_bytes_identical": original_tape == replay_tape,
            }
        )
    total = len(records)
    faithful = sum(
        1
        for record in records
        if record["status"] == "IDENTICAL"
        and record["digest_match"]
        and record["tape_bytes_identical"]
    )
    return {
        "runs": total,
        "faithful": faithful,
        "rate": faithful / total if total else 0.0,
        "records": records,
    }


def _mutate_bytes(path: Path, rng: random.Random) -> bool:
    data = bytearray(path.read_bytes())
    if not data:
        return False
    index = rng.randrange(len(data))
    data[index] = (data[index] + 1) % 256
    path.write_bytes(bytes(data))
    return True


def _tamper(run_dir: Path, strategy: str, rng: random.Random) -> bool:
    if strategy == "edit_run_json":
        return _mutate_bytes(run_dir / "run.json", rng)
    if strategy == "edit_inputs_json":
        return _mutate_bytes(run_dir / "inputs.json", rng)
    if strategy == "edit_tape":
        return _mutate_bytes(run_dir / "tape.jsonl", rng)
    if strategy == "edit_artifact":
        blobs = sorted((run_dir / "artifacts").rglob("*"))
        blobs = [path for path in blobs if path.is_file()]
        if not blobs:
            return False
        return _mutate_bytes(rng.choice(blobs), rng)
    if strategy == "delete_tape_line":
        path = run_dir / "tape.jsonl"
        lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        if len(lines) < 2:
            return False
        del lines[rng.randrange(len(lines))]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return True
    if strategy == "swap_tape_lines":
        path = run_dir / "tape.jsonl"
        lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        if len(lines) < 2:
            return False
        first, second = rng.sample(range(len(lines)), 2)
        lines[first], lines[second] = lines[second], lines[first]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return True
    if strategy == "truncate_tape":
        path = run_dir / "tape.jsonl"
        lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        if len(lines) < 2:
            return False
        path.write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
        return True
    if strategy == "delete_artifact":
        blobs = [path for path in (run_dir / "artifacts").rglob("*") if path.is_file()]
        if not blobs:
            return False
        rng.choice(blobs).unlink()
        return True
    raise ValueError(f"unknown tamper strategy {strategy!r}")


STRATEGIES = (
    "edit_run_json",
    "edit_inputs_json",
    "edit_tape",
    "edit_artifact",
    "delete_tape_line",
    "swap_tape_lines",
    "truncate_tape",
    "delete_artifact",
)


def tamper_detection(
    work_dir: Path,
    runs: list[Path],
    attempts: int = DEFAULT_TAMPERS,
    seed: int = DEFAULT_SEED,
    with_receipt: bool = True,
) -> dict[str, Any]:
    rng = random.Random(seed)
    codes: Counter[str] = Counter()
    per_strategy: dict[str, dict[str, int]] = {}
    undetected: list[dict[str, str]] = []
    applied = 0
    # The receipt lives beside the run directory, so the two variants need separate
    # parents or the second pass would inherit the first pass's receipts.
    bucket_dir = work_dir / ("tamper" if with_receipt else "tamper-no-receipt")

    for attempt in range(attempts):
        run_dir = runs[attempt % len(runs)]
        strategy = STRATEGIES[attempt % len(STRATEGIES)]
        target = bucket_dir / f"{attempt:04d}"
        if target.exists():
            shutil.rmtree(target)
        stale = receipt_path(target)
        if stale.exists():
            stale.unlink()
        shutil.copytree(run_dir, target)
        receipt = receipt_path(run_dir)
        if with_receipt and receipt.is_file():
            shutil.copy2(receipt, receipt_path(target))
        if not _tamper(target, strategy, rng):
            continue
        applied += 1
        bucket = per_strategy.setdefault(strategy, {"detected": 0, "total": 0})
        bucket["total"] += 1
        try:
            verify_run(target)
        except LedgerError as exc:
            codes[exc.code] += 1
            bucket["detected"] += 1
        except Exception as exc:  # malformed JSON and the like still reject the run
            codes[type(exc).__name__] += 1
            bucket["detected"] += 1
        else:
            undetected.append({"attempt": f"{attempt:04d}", "strategy": strategy})

    return {
        "attempts": applied,
        "detected": applied - len(undetected),
        "rate": (applied - len(undetected)) / applied if applied else 0.0,
        "per_strategy": per_strategy,
        "codes": dict(sorted(codes.items())),
        "undetected": undetected,
    }


def diff_localisation(work_dir: Path, runs: list[Path]) -> dict[str, Any]:
    records: list[dict[str, Any]] = []
    for run_index, run_dir in enumerate(runs):
        length = len(TapeReader(run_dir / "tape.jsonl").verify())
        for step in range(length):
            target = Target.load(run_dir)
            target.steps[step]["output"] = {**target.steps[step]["output"], "mutated": step}
            mutated = work_dir / "diff" / f"{run_index:02d}-{step:02d}"
            reseal(mutated, target, load_manifest(run_dir).usage)
            result = diff_runs(run_dir, mutated)
            divergence = result["first_divergence"]
            records.append(
                {
                    "run": run_dir.name,
                    "injected_step": step,
                    "reported_step": divergence["seq"] if divergence else None,
                    "reason": divergence["reason"] if divergence else None,
                }
            )

    correct = sum(1 for record in records if record["reported_step"] == record["injected_step"])
    reasons = Counter(record["reason"] for record in records)
    return {
        "cases": len(records),
        "correct": correct,
        "rate": correct / len(records) if records else 0.0,
        "reasons": dict(sorted(reasons.items())),
        "expected_reason": OUTPUT_CHANGED,
        "mismatches": [r for r in records if r["reported_step"] != r["injected_step"]],
    }


def evaluate(
    work_dir: Path, attempts: int = DEFAULT_TAMPERS, seed: int = DEFAULT_SEED
) -> dict[str, Any]:
    work_dir = Path(work_dir)
    runs = base_runs(work_dir)
    return {
        "replay_fidelity": replay_fidelity(work_dir, runs),
        "tamper_detection": tamper_detection(work_dir, runs, attempts, seed, with_receipt=True),
        "tamper_detection_without_receipt": tamper_detection(
            work_dir, runs, attempts, seed, with_receipt=False
        ),
        "diff_localisation": diff_localisation(work_dir, runs),
    }


def main() -> int:
    parser = argparse.ArgumentParser(prog="robustness")
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--attempts", type=int, default=DEFAULT_TAMPERS)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = parser.parse_args()
    report = evaluate(args.work, args.attempts, args.seed)
    report["diff_localisation"].pop("mismatches", None)
    report["replay_fidelity"].pop("records", None)
    print(json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
