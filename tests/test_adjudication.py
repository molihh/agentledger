from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from agentledger.adjudication import (
    ACCEPT_MACHINE,
    OVERRIDE,
    adjudicate,
    effective_cause,
    journal_path,
    read_journal,
)
from agentledger.attribution import Attribution
from agentledger.errors import ADJUDICATION_INVALID, LedgerError
from agentledger.manifest import load_manifest
from agentledger.runner import execute_run


@pytest.fixture
def run_dir(tmp_path: Path, workspace: Path, config: dict[str, Any]) -> Path:
    execute_run(config, tmp_path / "run", base_dir=tmp_path)
    return tmp_path / "run"


def test_override_replaces_the_machine_cause(run_dir: Path) -> None:
    machine = Attribution("NONE", "HIGH", (), "")
    adjudicate(
        run_dir,
        task_id="q1",
        decision=OVERRIDE,
        cause="SOURCE_DEFECT",
        reviewer="alice",
        rationale="The oracle expected the wrong revision of the manual.",
    )

    effective = effective_cause(run_dir, "q1", machine)
    assert effective["source"] == "HUMAN"
    assert effective["cause"] == "SOURCE_DEFECT"


def test_accepting_the_machine_cause_keeps_it(run_dir: Path) -> None:
    machine = Attribution("RETRIEVAL_MISS", "MEDIUM", (1,), "")
    adjudicate(
        run_dir,
        task_id="q1",
        decision=ACCEPT_MACHINE,
        reviewer="bob",
        rationale="Confirmed: the corpus genuinely lacks the section.",
    )

    effective = effective_cause(run_dir, "q1", machine)
    assert effective["source"] == "HUMAN"
    assert effective["cause"] == "RETRIEVAL_MISS"


def test_adjudication_does_not_change_the_recorded_run(run_dir: Path) -> None:
    before = load_manifest(run_dir).manifest_digest()
    adjudicate(
        run_dir,
        task_id="q1",
        decision=OVERRIDE,
        cause="SOURCE_DEFECT",
        reviewer="alice",
        rationale="Oracle defect.",
    )
    assert load_manifest(run_dir).manifest_digest() == before


def test_journal_is_hash_chained(run_dir: Path) -> None:
    adjudicate(run_dir, task_id="q1", decision=ACCEPT_MACHINE, reviewer="a", rationale="r1")
    adjudicate(
        run_dir, task_id="q1", decision=OVERRIDE, cause="MODEL_ERROR", reviewer="b", rationale="r2"
    )

    entries = read_journal(run_dir)
    assert [entry.seq for entry in entries] == [0, 1]
    assert entries[1].prev == entries[0].entry_digest


def test_tampered_journal_is_detected(run_dir: Path) -> None:
    adjudicate(run_dir, task_id="q1", decision=ACCEPT_MACHINE, reviewer="a", rationale="r1")
    path = journal_path(run_dir)
    lines = path.read_text(encoding="utf-8").splitlines()
    record = json.loads(lines[0])
    record["reviewer"] = "mallory"
    lines[0] = json.dumps(record)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    with pytest.raises(LedgerError) as excinfo:
        read_journal(run_dir)
    assert excinfo.value.code == ADJUDICATION_INVALID


@pytest.mark.parametrize(
    "kwargs",
    [
        {"decision": OVERRIDE, "reviewer": "a", "rationale": "r"},
        {"decision": OVERRIDE, "cause": "NOT_A_CAUSE", "reviewer": "a", "rationale": "r"},
        {"decision": ACCEPT_MACHINE, "cause": "MODEL_ERROR", "reviewer": "a", "rationale": "r"},
        {"decision": ACCEPT_MACHINE, "reviewer": " ", "rationale": "r"},
        {"decision": "MAYBE", "reviewer": "a", "rationale": "r"},
    ],
)
def test_invalid_decisions_are_refused(run_dir: Path, kwargs: dict[str, Any]) -> None:
    with pytest.raises(LedgerError) as excinfo:
        adjudicate(run_dir, task_id="q1", **kwargs)
    assert excinfo.value.code == ADJUDICATION_INVALID
