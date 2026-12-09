from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest

from agentledger.errors import (
    REPLAY_EXHAUSTED,
    REPLAY_INPUT_DIVERGED,
    REPLAY_KIND_MISMATCH,
    LedgerError,
)
from agentledger.replay import TapePlayer, replay_run
from agentledger.runner import execute_run
from agentledger.tape import MODEL_CALL, TOOL_CALL, TapeReader, TapeWriter
from agentledger.verify import verify_run


def test_replay_reproduces_the_run_byte_for_byte(
    tmp_path: Path, workspace: Path, config: dict[str, Any]
) -> None:
    execute_run(config, tmp_path / "run", base_dir=tmp_path)
    report = replay_run(tmp_path / "run", tmp_path / "replay")

    assert report["status"] == "IDENTICAL"
    assert report["tape_bytes_identical"] is True
    assert verify_run(tmp_path / "replay")["status"] == "VERIFIED"


def test_replay_needs_neither_workspace_nor_credentials(
    tmp_path: Path, workspace: Path, config: dict[str, Any]
) -> None:
    execute_run(config, tmp_path / "run", base_dir=tmp_path)
    shutil.rmtree(workspace)

    report = replay_run(tmp_path / "run", tmp_path / "replay")
    assert report["status"] == "IDENTICAL"


def _single_entry_tape(tmp_path: Path) -> list[Any]:
    path = tmp_path / "tape.jsonl"
    TapeWriter(path).append(MODEL_CALL, "m", {"step": 0}, {"type": "final", "answer": "x"})
    return TapeReader(path).verify()


def test_player_rejects_a_changed_request(tmp_path: Path) -> None:
    player = TapePlayer(_single_entry_tape(tmp_path))
    with pytest.raises(LedgerError) as excinfo:
        player.next(MODEL_CALL, "m", {"step": 1})
    assert excinfo.value.code == REPLAY_INPUT_DIVERGED


def test_player_rejects_a_changed_step_kind(tmp_path: Path) -> None:
    player = TapePlayer(_single_entry_tape(tmp_path))
    with pytest.raises(LedgerError) as excinfo:
        player.next(TOOL_CALL, "m", {"step": 0})
    assert excinfo.value.code == REPLAY_KIND_MISMATCH


def test_player_refuses_to_invent_outputs(tmp_path: Path) -> None:
    player = TapePlayer(_single_entry_tape(tmp_path))
    player.next(MODEL_CALL, "m", {"step": 0})
    with pytest.raises(LedgerError) as excinfo:
        player.next(MODEL_CALL, "m", {"step": 1})
    assert excinfo.value.code == REPLAY_EXHAUSTED
