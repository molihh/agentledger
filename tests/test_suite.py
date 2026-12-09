from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from agentledger.manifest import read_json, write_json
from agentledger.runner import execute_run
from agentledger.suite import record_case, run_suite, suite_file


def test_recorded_cases_replay_cleanly(
    tmp_path: Path, workspace: Path, config: dict[str, Any]
) -> None:
    execute_run(config, tmp_path / "run", base_dir=tmp_path)
    record_case(tmp_path / "suite", "cache-ttl", tmp_path / "run")

    report = run_suite(tmp_path / "suite", tmp_path / "work")
    assert report["status"] == "PASS"
    assert report["cases"][0]["verdict"] == "PASS"
    assert report["cases"][0]["attribution"] == "NONE"


def test_suite_pins_the_manifest_digest(
    tmp_path: Path, workspace: Path, config: dict[str, Any]
) -> None:
    execute_run(config, tmp_path / "run", base_dir=tmp_path)
    record_case(tmp_path / "suite", "cache-ttl", tmp_path / "run")

    suite = read_json(suite_file(tmp_path / "suite"))
    suite["cases"][0]["manifest_digest"] = "0" * 64
    write_json(suite_file(tmp_path / "suite"), suite)

    report = run_suite(tmp_path / "suite", tmp_path / "work")
    assert report["status"] == "FAIL"
    assert report["cases"][0]["status"] == "FAIL"


def test_failing_case_keeps_its_attribution(
    tmp_path: Path,
    workspace: Path,
    make_config: Callable[..., dict[str, Any]],
) -> None:
    config = make_config(
        oracle={
            "task_id": "q1",
            "expected_answer": "999 seconds",
            "required_evidence": ["cache.md"],
        }
    )
    execute_run(config, tmp_path / "run", base_dir=tmp_path)
    record_case(tmp_path / "suite", "wrong-answer", tmp_path / "run")

    report = run_suite(tmp_path / "suite", tmp_path / "work")
    assert report["status"] == "PASS"
    assert report["cases"][0]["verdict"] == "FAIL"
    assert report["cases"][0]["attribution"] == "MODEL_ERROR"
