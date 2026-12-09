"""Human adjudication of attributions.

The journal is append-only and hash-chained like the tape, but it sits beside the run
rather than inside it: a human decision is a real-world event with a timestamp, and it
must never change the bytes of a recorded run.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .attribution import CAUSES, Attribution
from .canonical import canonical_json, digest
from .errors import ADJUDICATION_INVALID, LedgerError
from .tape import GENESIS

JOURNAL_NAME = "adjudications.jsonl"

ACCEPT_MACHINE = "ACCEPT_MACHINE"
OVERRIDE = "OVERRIDE"
DECISIONS = (ACCEPT_MACHINE, OVERRIDE)


@dataclass(frozen=True)
class Adjudication:
    seq: int
    task_id: str
    decision: str
    cause: str | None
    reviewer: str
    rationale: str
    recorded_at: str
    prev: str
    entry_digest: str

    def body(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "task_id": self.task_id,
            "decision": self.decision,
            "cause": self.cause,
            "reviewer": self.reviewer,
            "rationale": self.rationale,
            "recorded_at": self.recorded_at,
            "prev": self.prev,
        }

    def to_json(self) -> dict[str, Any]:
        return {**self.body(), "entry_digest": self.entry_digest}


def journal_path(run_dir: Path) -> Path:
    return Path(run_dir) / JOURNAL_NAME


def read_journal(run_dir: Path) -> list[Adjudication]:
    path = journal_path(run_dir)
    if not path.is_file():
        return []
    records: list[Adjudication] = []
    prev = GENESIS
    for index, line in enumerate(path.read_text(encoding="utf-8").splitlines()):
        if not line.strip():
            continue
        import json

        data = json.loads(line)
        entry = Adjudication(
            seq=data["seq"],
            task_id=data["task_id"],
            decision=data["decision"],
            cause=data.get("cause"),
            reviewer=data["reviewer"],
            rationale=data["rationale"],
            recorded_at=data["recorded_at"],
            prev=data["prev"],
            entry_digest=data["entry_digest"],
        )
        if entry.seq != index or entry.prev != prev:
            raise LedgerError(ADJUDICATION_INVALID, f"journal chain broken at {index}")
        if entry.entry_digest != digest(entry.body()):
            raise LedgerError(ADJUDICATION_INVALID, f"journal entry {index} tampered")
        prev = entry.entry_digest
        records.append(entry)
    return records


def adjudicate(
    run_dir: Path,
    *,
    task_id: str,
    decision: str,
    reviewer: str,
    rationale: str,
    cause: str | None = None,
) -> dict[str, Any]:
    if decision not in DECISIONS:
        raise LedgerError(ADJUDICATION_INVALID, f"decision {decision!r}")
    if not reviewer.strip() or not rationale.strip():
        raise LedgerError(ADJUDICATION_INVALID, "reviewer and rationale are required")
    if decision == OVERRIDE and cause not in CAUSES:
        raise LedgerError(ADJUDICATION_INVALID, f"override needs a known cause, got {cause!r}")
    if decision == ACCEPT_MACHINE and cause is not None:
        raise LedgerError(ADJUDICATION_INVALID, "accepting the machine cause takes no override")

    existing = read_journal(run_dir)
    body: dict[str, Any] = {
        "seq": len(existing),
        "task_id": task_id,
        "decision": decision,
        "cause": cause,
        "reviewer": reviewer,
        "rationale": rationale,
        "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "prev": existing[-1].entry_digest if existing else GENESIS,
    }
    entry = Adjudication(**body, entry_digest=digest(body))

    path = journal_path(run_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(canonical_json(entry.to_json()) + "\n")
    return entry.to_json()


def effective_cause(run_dir: Path, task_id: str, machine: Attribution) -> dict[str, Any]:
    """The machine attribution, overridden by the latest human decision for this task."""
    decisions = [entry for entry in read_journal(run_dir) if entry.task_id == task_id]
    if not decisions:
        return {"cause": machine.cause, "source": "MACHINE", "adjudication": None}
    latest = decisions[-1]
    return {
        "cause": latest.cause if latest.decision == OVERRIDE else machine.cause,
        "source": "HUMAN",
        "adjudication": latest.to_json(),
    }
