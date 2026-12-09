from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from agentledger.attribution import (
    BUDGET_EXCEEDED,
    GATE_REFUSED,
    MODEL_ERROR,
    NONE,
    PROMPT_DEFECT,
    RETRIEVAL_MISS,
    TOOL_ERROR,
    UNKNOWN,
    attribute,
)
from agentledger.oracle import FAIL, NOT_MEASURED, PASS
from agentledger.runner import execute_run
from agentledger.tape import TOOL_CALL, TapeEntry

FAILED = {"status": FAIL, "answer_match": False, "missing_evidence": []}


def _entry(seq: int, kind: str, name: str, output: dict[str, Any]) -> TapeEntry:
    return TapeEntry.create(seq=seq, kind=kind, name=name, input={}, output=output, prev="0" * 64)


def test_passed_task_is_not_attributed() -> None:
    result = attribute({"status": "ANSWERED"}, {"status": PASS}, [])
    assert result.cause == NONE


def test_unmeasured_task_stays_unknown() -> None:
    result = attribute({"status": "ANSWERED"}, {"status": NOT_MEASURED}, [])
    assert result.cause == UNKNOWN
    assert result.confidence == "LOW"


def test_tool_error_cites_the_failing_entry() -> None:
    entries = [_entry(3, TOOL_CALL, "read", {"error": "NOT_FOUND", "path": "x.md"})]
    result = attribute({"status": "ANSWERED"}, FAILED, entries)
    assert result.cause == TOOL_ERROR
    assert result.evidence == (3,)


def test_no_rule_matched_stays_unknown() -> None:
    result = attribute(
        {"status": "ANSWERED"}, {"status": FAIL, "answer_match": True, "missing_evidence": []}, []
    )
    assert result.cause == UNKNOWN


def test_missing_evidence_is_a_retrieval_miss(
    tmp_path: Path, workspace: Path, make_config: Callable[..., dict[str, Any]]
) -> None:
    config = make_config(
        oracle={
            "task_id": "q1",
            "expected_answer": "",
            "required_evidence": ["secret.md"],
        }
    )
    result = execute_run(config, tmp_path / "run", base_dir=tmp_path)

    assert result["verdict"] == "FAIL"
    assert result["attribution"] == RETRIEVAL_MISS


def test_wrong_answer_with_evidence_is_a_model_error(
    tmp_path: Path, workspace: Path, make_config: Callable[..., dict[str, Any]]
) -> None:
    config = make_config(
        oracle={
            "task_id": "q1",
            "expected_answer": "999 seconds",
            "required_evidence": ["cache.md"],
        }
    )
    result = execute_run(config, tmp_path / "run", base_dir=tmp_path)

    assert result["attribution"] == MODEL_ERROR


def test_step_limit_is_a_prompt_defect(
    tmp_path: Path, workspace: Path, make_config: Callable[..., dict[str, Any]]
) -> None:
    config = make_config(agent={**make_config()["agent"], "max_steps": 1})
    result = execute_run(config, tmp_path / "run", base_dir=tmp_path)

    assert result["status"] == "STEP_LIMIT"
    assert result["attribution"] == PROMPT_DEFECT


def test_budget_cap_is_recorded_and_attributed(
    tmp_path: Path, workspace: Path, make_config: Callable[..., dict[str, Any]]
) -> None:
    config = make_config(budget={"max_model_calls": 1})
    result = execute_run(config, tmp_path / "run", base_dir=tmp_path)

    assert result["status"] == "BUDGET_EXCEEDED"
    assert result["attribution"] == BUDGET_EXCEEDED


def test_gate_refusal_is_recorded_and_attributed(
    tmp_path: Path, workspace: Path, make_config: Callable[..., dict[str, Any]]
) -> None:
    config = make_config(policy={"allowed_tools": ["search"]})
    result = execute_run(config, tmp_path / "run", base_dir=tmp_path)

    assert result["attribution"] == GATE_REFUSED
