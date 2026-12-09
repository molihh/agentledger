from __future__ import annotations

import json
from pathlib import Path

import pytest

from agentledger.errors import (
    TAPE_CHAIN_BROKEN,
    TAPE_ENTRY_TAMPERED,
    TAPE_SEQ_MISMATCH,
    LedgerError,
)
from agentledger.tape import MODEL_CALL, TOOL_CALL, TapeReader, TapeWriter


def _write(path: Path, count: int = 3) -> None:
    writer = TapeWriter(path)
    writer.append(MODEL_CALL, "m", {"step": 0}, {"type": "tool_calls", "calls": []})
    if count > 1:
        writer.append(TOOL_CALL, "search", {"name": "search", "args": {}}, {"hits": []})
    if count > 2:
        writer.append(MODEL_CALL, "m", {"step": 1}, {"type": "final", "answer": "x"})


def test_chain_links_and_verifies(tmp_path: Path) -> None:
    path = tmp_path / "tape.jsonl"
    _write(path)
    entries = TapeReader(path).verify()
    assert [entry.seq for entry in entries] == [0, 1, 2]
    assert entries[1].prev == entries[0].entry_digest
    assert entries[2].prev == entries[1].entry_digest


def test_edited_output_is_detected(tmp_path: Path) -> None:
    path = tmp_path / "tape.jsonl"
    _write(path)
    lines = path.read_text(encoding="utf-8").splitlines()
    record = json.loads(lines[1])
    record["output"] = {"hits": [{"path": "injected.md", "score": 99}]}
    lines[1] = json.dumps(record)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    with pytest.raises(LedgerError) as excinfo:
        TapeReader(path).verify()
    assert excinfo.value.code == TAPE_ENTRY_TAMPERED


def test_removed_entry_is_detected(tmp_path: Path) -> None:
    path = tmp_path / "tape.jsonl"
    _write(path)
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join([lines[0], lines[2]]) + "\n", encoding="utf-8")

    with pytest.raises(LedgerError) as excinfo:
        TapeReader(path).verify()
    assert excinfo.value.code == TAPE_SEQ_MISMATCH


def test_reordered_entries_break_the_chain(tmp_path: Path) -> None:
    path = tmp_path / "tape.jsonl"
    _write(path)
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join([lines[0], lines[2], lines[1]]) + "\n", encoding="utf-8")

    with pytest.raises(LedgerError) as excinfo:
        TapeReader(path).verify()
    assert excinfo.value.code in {TAPE_SEQ_MISMATCH, TAPE_CHAIN_BROKEN}


def test_empty_tape_verifies(tmp_path: Path) -> None:
    assert TapeReader(tmp_path / "absent.jsonl").verify() == []
