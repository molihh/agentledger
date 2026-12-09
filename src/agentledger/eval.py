"""Task-set evaluation using the standard agent reliability metrics.

A single accuracy number on a small task set is not evidence. This harness runs every
task ``repeats`` times and reports ``pass@1`` with a bootstrap interval, the unbiased
``pass@k``, ``pass^k`` consistency, and cost normalised by success -- plus a paired
McNemar comparison when two reports are scored on the same tasks.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .errors import CONFIG_INVALID, LedgerError
from .manifest import load_manifest
from .runner import execute_run
from .stats import DEFAULT_SEED, bootstrap_ci, compare_paired, pass_at_k, pass_pow_k


@dataclass(frozen=True)
class EvalTask:
    id: str
    question: str
    expected_answer: str
    required_evidence: tuple[str, ...] = ()

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> EvalTask:
        try:
            return cls(
                id=str(data["id"]),
                question=str(data["question"]),
                expected_answer=str(data.get("expected_answer", "")),
                required_evidence=tuple(data.get("required_evidence", ())),
            )
        except (KeyError, TypeError) as exc:
            raise LedgerError(CONFIG_INVALID, f"task: {exc}") from exc

    def oracle(self) -> dict[str, Any]:
        return {
            "task_id": self.id,
            "expected_answer": self.expected_answer,
            "required_evidence": list(self.required_evidence),
        }


def load_tasks(path: Path) -> list[EvalTask]:
    """Read a JSONL task set: one ``{"id", "question", "expected_answer", ...}`` a line."""
    text = Path(path).read_text(encoding="utf-8")
    return [EvalTask.from_json(json.loads(line)) for line in text.splitlines() if line.strip()]


def evaluate_tasks(
    tasks: list[EvalTask],
    config: dict[str, Any],
    work_dir: Path,
    repeats: int = 1,
    base_dir: Path | None = None,
    model: Any | None = None,
    seed: int = DEFAULT_SEED,
) -> dict[str, Any]:
    if repeats < 1:
        raise LedgerError(CONFIG_INVALID, "repeats must be at least 1")
    if not tasks:
        raise LedgerError(CONFIG_INVALID, "no tasks to evaluate")

    work_dir = Path(work_dir)
    per_task: list[dict[str, Any]] = []
    for task in tasks:
        flags: list[bool] = []
        tokens = 0
        calls = 0
        tool_calls = 0
        verdicts: Counter[str] = Counter()
        causes: Counter[str] = Counter()
        for repeat in range(repeats):
            run_dir = work_dir / task.id / f"rep-{repeat:02d}"
            run_config = {
                **config,
                "task": {"id": task.id, "question": task.question},
                "oracle": task.oracle(),
            }
            execute_run(run_config, run_dir, base_dir=base_dir, model=model)
            manifest = load_manifest(run_dir)
            flags.append(manifest.verdict["status"] == "PASS")
            tokens += manifest.usage.get("tokens", 0)
            calls += manifest.usage.get("model_calls", 0)
            tool_calls += manifest.usage.get("tool_calls", 0)
            verdicts[manifest.verdict["status"]] += 1
            causes[manifest.attribution["cause"]] += 1
        per_task.append(
            {
                "id": task.id,
                "passed": flags,
                "pass_at_1": sum(flags) / repeats,
                "tokens": tokens,
                "model_calls": calls,
                "tool_calls": tool_calls,
                "verdicts": dict(verdicts),
                "attribution": dict(causes),
            }
        )

    first_pass = [record["pass_at_1"] for record in per_task]
    low, high = bootstrap_ci(first_pass, seed=seed)
    groups = [record["passed"] for record in per_task]

    total_tokens = sum(record["tokens"] for record in per_task)
    passes = sum(sum(record["passed"]) for record in per_task)
    runs = len(per_task) * repeats

    report: dict[str, Any] = {
        "tasks": len(per_task),
        "repeats": repeats,
        "runs": runs,
        "pass_at_1": {
            "estimate": sum(first_pass) / len(first_pass),
            "ci": [low, high],
            "confidence": 0.95,
        },
        "pass_pow_k": pass_pow_k(groups),
        "cost": {
            "total_tokens": total_tokens,
            "mean_tokens_per_run": total_tokens / runs,
            "tokens_per_pass": total_tokens / passes if passes else None,
            "mean_model_calls": sum(r["model_calls"] for r in per_task) / runs,
            "mean_tool_calls": sum(r["tool_calls"] for r in per_task) / runs,
        },
        "verdicts": dict(Counter(_flatten(per_task, "verdicts"))),
        "attribution": dict(Counter(_flatten(per_task, "attribution"))),
        "per_task": per_task,
    }
    if repeats > 1:
        report["pass_at_k"] = {
            str(k): sum(pass_at_k(repeats, sum(g), k) for g in groups) / len(groups)
            for k in range(1, repeats + 1)
        }
    return report


def _flatten(records: list[dict[str, Any]], key: str) -> list[str]:
    out: list[str] = []
    for record in records:
        for name, count in record[key].items():
            out.extend([name] * count)
    return out


def task_outcomes(report: dict[str, Any]) -> dict[str, bool]:
    """Per-task binary outcome used for paired comparison: correct in most repeats."""
    return {record["id"]: record["pass_at_1"] >= 0.5 for record in report["per_task"]}


def compare_reports(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    """Paired comparison of two reports over the same task ids."""
    left_outcomes = task_outcomes(left)
    right_outcomes = task_outcomes(right)
    shared = sorted(set(left_outcomes) & set(right_outcomes))
    if not shared:
        raise LedgerError(CONFIG_INVALID, "the two reports share no task ids")
    return {
        "tasks": len(shared),
        "only_in_left": sorted(set(left_outcomes) - set(right_outcomes)),
        "only_in_right": sorted(set(right_outcomes) - set(left_outcomes)),
        **compare_paired(
            [left_outcomes[task] for task in shared],
            [right_outcomes[task] for task in shared],
        ),
    }
