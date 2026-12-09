from __future__ import annotations

from pathlib import Path
from typing import Any

from agentledger.diff import INPUT_CHANGED, LENGTH_CHANGED, diff_runs
from agentledger.runner import execute_run


def test_identical_runs_report_no_divergence(
    tmp_path: Path, workspace: Path, config: dict[str, Any]
) -> None:
    execute_run(config, tmp_path / "a", base_dir=tmp_path)
    execute_run(config, tmp_path / "b", base_dir=tmp_path)

    report = diff_runs(tmp_path / "a", tmp_path / "b")
    assert report["identical"] is True
    assert report["first_divergence"] is None
    assert report["inputs_changed"] == []


def test_changed_prompt_diverges_at_the_first_model_call(
    tmp_path: Path, workspace: Path, config: dict[str, Any]
) -> None:
    execute_run(config, tmp_path / "a", base_dir=tmp_path)
    changed = {**config, "agent": {**config["agent"], "system_prompt": "Be terse."}}
    execute_run(changed, tmp_path / "b", base_dir=tmp_path)

    report = diff_runs(tmp_path / "a", tmp_path / "b")
    assert report["identical"] is False
    assert report["first_divergence"]["seq"] == 0
    assert report["first_divergence"]["reason"] == INPUT_CHANGED
    assert report["inputs_changed"] == ["agent"]


def test_changed_corpus_diverges_at_the_first_tool_result(
    tmp_path: Path, workspace: Path, config: dict[str, Any]
) -> None:
    execute_run(config, tmp_path / "a", base_dir=tmp_path)
    (workspace / "retry.md").write_text("# Retry\nRetries are immediate.\n", encoding="utf-8")
    execute_run(config, tmp_path / "b", base_dir=tmp_path)

    report = diff_runs(tmp_path / "a", tmp_path / "b")
    assert report["identical"] is False
    assert "workspace" in report["inputs_changed"]


def test_shorter_run_is_reported_as_a_length_change(
    tmp_path: Path, workspace: Path, config: dict[str, Any]
) -> None:
    execute_run(config, tmp_path / "a", base_dir=tmp_path)
    truncated = {**config, "agent": {**config["agent"], "max_steps": 1}}
    execute_run(truncated, tmp_path / "b", base_dir=tmp_path)

    report = diff_runs(tmp_path / "a", tmp_path / "b")
    assert report["first_divergence"]["reason"] == LENGTH_CHANGED
    assert report["outcome_changed"] is True
