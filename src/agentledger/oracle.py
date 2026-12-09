"""The oracle: frozen ground truth for one task, and the verdict derived from it.

An oracle is declared by the task author and frozen into the run inputs. Without one a
run is still recorded and replayable, but its verdict is ``NOT_MEASURED`` -- AgentLedger
never turns an unmeasured run into a pass.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .errors import ORACLE_INVALID, LedgerError
from .tape import TOOL_CALL, TapeEntry

PASS = "PASS"
FAIL = "FAIL"
NOT_MEASURED = "NOT_MEASURED"


@dataclass(frozen=True)
class Oracle:
    task_id: str
    expected_answer: str
    required_evidence: tuple[str, ...] = ()

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> Oracle:
        try:
            return cls(
                task_id=str(data["task_id"]),
                expected_answer=str(data.get("expected_answer", "")),
                required_evidence=tuple(data.get("required_evidence", ())),
            )
        except (KeyError, TypeError) as exc:
            raise LedgerError(ORACLE_INVALID, str(exc)) from exc

    def to_json(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "expected_answer": self.expected_answer,
            "required_evidence": list(self.required_evidence),
        }


def _normalise(text: str) -> str:
    return " ".join(text.lower().split())


def evaluate(
    oracle: Oracle | None, outcome: dict[str, Any], entries: list[TapeEntry]
) -> dict[str, Any]:
    if oracle is None:
        return {"status": NOT_MEASURED, "answer_match": None, "missing_evidence": []}

    answer = str(outcome.get("answer", ""))
    expected = _normalise(oracle.expected_answer)
    answer_match = _normalise(answer).find(expected) >= 0 if expected else True

    read_paths = {
        str(entry.input.get("args", {}).get("path", ""))
        for entry in entries
        if entry.kind == TOOL_CALL
        and entry.name == "read"
        and not isinstance(entry.output.get("error"), str)
    }
    missing = [path for path in oracle.required_evidence if path not in read_paths]

    return {
        "status": PASS if answer_match and not missing else FAIL,
        "answer_match": answer_match,
        "missing_evidence": missing,
    }
