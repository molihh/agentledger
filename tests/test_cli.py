from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from agentledger.cli import main


def _write_config(tmp_path: Path, config: dict[str, Any]) -> Path:
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    return path


def test_run_verify_replay_diff_cycle(
    tmp_path: Path, workspace: Path, config: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    config_path = _write_config(tmp_path, config)

    assert main(["run", "--config", str(config_path), "--out", str(tmp_path / "a")]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "ANSWERED"

    assert main(["verify", "--run", str(tmp_path / "a")]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "VERIFIED"

    assert main(["replay", "--run", str(tmp_path / "a"), "--out", str(tmp_path / "b")]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "IDENTICAL"

    assert main(["diff", str(tmp_path / "a"), str(tmp_path / "b")]) == 0
    assert json.loads(capsys.readouterr().out)["identical"] is True


def test_inspect_lists_the_tape(
    tmp_path: Path, workspace: Path, config: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    config_path = _write_config(tmp_path, config)
    main(["run", "--config", str(config_path), "--out", str(tmp_path / "a")])
    capsys.readouterr()

    assert main(["inspect", "--run", str(tmp_path / "a")]) == 0
    report = json.loads(capsys.readouterr().out)
    assert [entry["kind"] for entry in report["tape"]] == [
        "model_call",
        "tool_call",
        "model_call",
        "tool_call",
        "model_call",
    ]


def test_failures_exit_with_a_code_and_a_stable_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["verify", "--run", str(tmp_path / "absent")]) == 2
    assert json.loads(capsys.readouterr().err)["error"] == "IO_ERROR"
