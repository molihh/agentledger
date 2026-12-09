from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from agentledger.errors import RUN_EXISTS, TAPE_ENTRY_TAMPERED, LedgerError
from agentledger.runner import execute_run
from agentledger.verify import verify_run


def test_run_records_and_verifies(tmp_path: Path, workspace: Path, config: dict[str, Any]) -> None:
    result = execute_run(config, tmp_path / "run", base_dir=tmp_path)

    assert result["status"] == "ANSWERED"
    assert result["verdict"] == "PASS"
    assert result["attribution"] == "NONE"
    report = verify_run(tmp_path / "run")
    assert report["status"] == "VERIFIED"
    assert report["tape_length"] == 5
    assert report["receipt"] is True


def test_answer_comes_from_retrieved_evidence(
    tmp_path: Path, workspace: Path, config: dict[str, Any]
) -> None:
    execute_run(config, tmp_path / "run", base_dir=tmp_path)
    manifest = json.loads((tmp_path / "run" / "run.json").read_text(encoding="utf-8"))

    assert manifest["outcome"]["answer"] == "The cache TTL is 300 seconds."
    assert manifest["usage"]["model_calls"] == 3
    assert manifest["usage"]["tool_calls"] == 2
    assert manifest["verdict"] == {
        "status": "PASS",
        "answer_match": True,
        "missing_evidence": [],
    }


def test_same_inputs_produce_identical_bytes(
    tmp_path: Path, workspace: Path, config: dict[str, Any]
) -> None:
    first = execute_run(config, tmp_path / "a", base_dir=tmp_path)
    second = execute_run(config, tmp_path / "b", base_dir=tmp_path)

    assert first["manifest_digest"] == second["manifest_digest"]
    assert (tmp_path / "a" / "tape.jsonl").read_bytes() == (
        tmp_path / "b" / "tape.jsonl"
    ).read_bytes()


def test_tampered_tape_fails_verification(
    tmp_path: Path, workspace: Path, config: dict[str, Any]
) -> None:
    execute_run(config, tmp_path / "run", base_dir=tmp_path)
    path = tmp_path / "run" / "tape.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines()
    record = json.loads(lines[1])
    record["output"] = {"hits": [{"path": "injected.md", "score": 99}]}
    lines[1] = json.dumps(record)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    with pytest.raises(LedgerError) as excinfo:
        verify_run(tmp_path / "run")
    assert excinfo.value.code == TAPE_ENTRY_TAMPERED


def test_changed_workspace_changes_the_frozen_inputs(
    tmp_path: Path, workspace: Path, config: dict[str, Any]
) -> None:
    first = execute_run(config, tmp_path / "a", base_dir=tmp_path)
    (workspace / "cache.md").write_text("# Cache\nThe cache TTL is 60 seconds.\n", encoding="utf-8")
    second = execute_run(config, tmp_path / "b", base_dir=tmp_path)

    assert first["manifest_digest"] != second["manifest_digest"]


def test_refuses_to_overwrite_an_existing_run(
    tmp_path: Path, workspace: Path, config: dict[str, Any]
) -> None:
    execute_run(config, tmp_path / "run", base_dir=tmp_path)
    with pytest.raises(LedgerError) as excinfo:
        execute_run(config, tmp_path / "run", base_dir=tmp_path)
    assert excinfo.value.code == RUN_EXISTS


def test_run_without_an_oracle_is_not_measured(
    tmp_path: Path,
    workspace: Path,
    make_config: Callable[..., dict[str, Any]],
) -> None:
    result = execute_run(make_config(oracle=None), tmp_path / "run", base_dir=tmp_path)

    assert result["verdict"] == "NOT_MEASURED"
    assert result["attribution"] == "UNKNOWN"
