from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from agentledger.errors import LedgerError
from agentledger.eval import EvalTask, compare_reports, evaluate_tasks, load_tasks, task_outcomes

TASKS = [
    {
        "id": "answerable",
        "question": "cache TTL",
        "expected_answer": "300 seconds",
        "required_evidence": ["cache.md"],
    },
    {
        "id": "unanswerable",
        "question": "maximum upload size",
        "expected_answer": "50 MB",
        "required_evidence": ["uploads.md"],
    },
]


@pytest.fixture
def task_file(tmp_path: Path) -> Path:
    path = tmp_path / "tasks.jsonl"
    path.write_text("\n".join(json.dumps(task) for task in TASKS) + "\n", encoding="utf-8")
    return path


def test_load_tasks_reads_jsonl(task_file: Path) -> None:
    tasks = load_tasks(task_file)
    assert [task.id for task in tasks] == ["answerable", "unanswerable"]
    assert tasks[0].required_evidence == ("cache.md",)


def test_load_tasks_rejects_a_task_without_an_id(tmp_path: Path) -> None:
    path = tmp_path / "bad.jsonl"
    path.write_text(json.dumps({"question": "q"}) + "\n", encoding="utf-8")
    with pytest.raises(LedgerError) as excinfo:
        load_tasks(path)
    assert excinfo.value.code == "CONFIG_INVALID"


def test_eval_task_builds_an_oracle() -> None:
    task = EvalTask(id="t", question="q", expected_answer="a", required_evidence=("x.md",))
    assert task.oracle() == {
        "task_id": "t",
        "expected_answer": "a",
        "required_evidence": ["x.md"],
    }


def test_evaluate_tasks_reports_accuracy_with_an_interval(
    tmp_path: Path,
    workspace: Path,
    make_config: Callable[..., dict[str, Any]],
) -> None:
    config = make_config()
    config.pop("task")
    config.pop("oracle")
    tasks = [EvalTask.from_json(task) for task in TASKS]

    report = evaluate_tasks(tasks, config, tmp_path / "eval", base_dir=tmp_path)

    assert report["tasks"] == 2
    assert report["runs"] == 2
    assert report["pass_at_1"]["estimate"] == pytest.approx(0.5)
    low, high = report["pass_at_1"]["ci"]
    assert low <= report["pass_at_1"]["estimate"] <= high
    assert report["verdicts"] == {"PASS": 1, "FAIL": 1}
    assert report["attribution"]["RETRIEVAL_MISS"] == 1


def test_evaluate_tasks_is_deterministic_across_repeats(
    tmp_path: Path, make_config: Callable[..., dict[str, Any]]
) -> None:
    config = make_config()
    config.pop("task")
    config.pop("oracle")
    tasks = [EvalTask.from_json(task) for task in TASKS]

    report = evaluate_tasks(tasks, config, tmp_path / "eval", repeats=3, base_dir=tmp_path)

    assert report["repeats"] == 3
    # A deterministic model gives identical samples, so pass^k equals pass@1 exactly.
    assert report["pass_pow_k"] == pytest.approx(report["pass_at_1"]["estimate"])
    assert report["pass_at_k"]["1"] == pytest.approx(report["pass_at_1"]["estimate"])
    assert report["pass_at_k"]["3"] == pytest.approx(report["pass_at_1"]["estimate"])


def test_evaluate_tasks_rejects_empty_input(
    tmp_path: Path, make_config: Callable[..., dict[str, Any]]
) -> None:
    with pytest.raises(LedgerError):
        evaluate_tasks([], make_config(), tmp_path / "eval", base_dir=tmp_path)
    with pytest.raises(LedgerError):
        evaluate_tasks([EvalTask.from_json(TASKS[0])], make_config(), tmp_path / "e2", repeats=0)


def test_compare_reports_of_a_report_with_itself_shows_no_difference(
    tmp_path: Path, make_config: Callable[..., dict[str, Any]]
) -> None:
    config = make_config()
    config.pop("task")
    config.pop("oracle")
    tasks = [EvalTask.from_json(task) for task in TASKS]
    report = evaluate_tasks(tasks, config, tmp_path / "eval", base_dir=tmp_path)

    comparison = compare_reports(report, report)

    assert comparison["tasks"] == 2
    assert comparison["delta"] == 0.0
    assert comparison["mcnemar_p"] == 1.0


def test_compare_reports_needs_shared_task_ids() -> None:
    left = {"per_task": [{"id": "a", "pass_at_1": 1.0}]}
    right = {"per_task": [{"id": "b", "pass_at_1": 1.0}]}
    with pytest.raises(LedgerError):
        compare_reports(left, right)


def test_task_outcomes_uses_the_majority_of_repeats() -> None:
    report = {
        "per_task": [
            {"id": "a", "pass_at_1": 2 / 3},
            {"id": "b", "pass_at_1": 1 / 3},
        ]
    }
    assert task_outcomes(report) == {"a": True, "b": False}
