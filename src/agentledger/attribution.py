"""Failure attribution: when a task fails, which layer is responsible.

The taxonomy is deliberately small and each cause must be backed by tape entries. A cause
that cannot cite evidence is reported as ``UNKNOWN`` for human adjudication rather than
guessed at.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .oracle import NOT_MEASURED, PASS
from .tape import CONTROL, MODEL_CALL, TOOL_CALL, TapeEntry

NONE = "NONE"
RETRIEVAL_MISS = "RETRIEVAL_MISS"
TOOL_ERROR = "TOOL_ERROR"
MODEL_ERROR = "MODEL_ERROR"
PROMPT_DEFECT = "PROMPT_DEFECT"
BUDGET_EXCEEDED = "BUDGET_EXCEEDED"
GATE_REFUSED = "GATE_REFUSED"
SOURCE_DEFECT = "SOURCE_DEFECT"
UNKNOWN = "UNKNOWN"

CAUSES = (
    NONE,
    RETRIEVAL_MISS,
    TOOL_ERROR,
    MODEL_ERROR,
    PROMPT_DEFECT,
    BUDGET_EXCEEDED,
    GATE_REFUSED,
    SOURCE_DEFECT,
    UNKNOWN,
)

HIGH = "HIGH"
MEDIUM = "MEDIUM"
LOW = "LOW"


@dataclass(frozen=True)
class Attribution:
    cause: str
    confidence: str
    evidence: tuple[int, ...]
    rationale: str

    def to_json(self) -> dict[str, Any]:
        return {
            "cause": self.cause,
            "confidence": self.confidence,
            "evidence": list(self.evidence),
            "rationale": self.rationale,
        }


def _seqs(entries: list[TapeEntry], predicate: Any) -> tuple[int, ...]:
    return tuple(entry.seq for entry in entries if predicate(entry))


def attribute(
    outcome: dict[str, Any], verdict: dict[str, Any], entries: list[TapeEntry]
) -> Attribution:
    status = verdict.get("status")
    if status == PASS:
        return Attribution(NONE, HIGH, (), "task passed against its oracle")
    if status == NOT_MEASURED:
        return Attribution(UNKNOWN, LOW, (), "no oracle declared; verdict not measured")

    blocked = _seqs(entries, lambda e: e.kind == CONTROL and e.name == "budget")
    if outcome.get("status") == "BUDGET_EXCEEDED" or blocked:
        return Attribution(BUDGET_EXCEEDED, HIGH, blocked, "a budget cap stopped the run")

    refused = _seqs(entries, lambda e: e.kind == CONTROL and e.name == "gate")
    if refused:
        return Attribution(GATE_REFUSED, HIGH, refused, "policy refused a model or tool call")

    errored = _seqs(
        entries,
        lambda e: e.kind == TOOL_CALL and isinstance(e.output.get("error"), str),
    )
    if errored:
        return Attribution(TOOL_ERROR, HIGH, errored, "a tool call returned an error")

    if outcome.get("status") == "STEP_LIMIT":
        last = _seqs(entries, lambda e: e.kind == MODEL_CALL)[-1:]
        return Attribution(
            PROMPT_DEFECT,
            MEDIUM,
            last,
            "step limit reached before a final answer, so unread evidence proves nothing",
        )

    searches = _seqs(entries, lambda e: e.kind == TOOL_CALL and e.name == "search")

    if verdict.get("missing_evidence"):
        return Attribution(
            RETRIEVAL_MISS,
            MEDIUM,
            searches,
            "required evidence was never read: " + ", ".join(verdict["missing_evidence"]),
        )

    read_ok = _seqs(
        entries,
        lambda e: (
            e.kind == TOOL_CALL and e.name == "read" and not isinstance(e.output.get("error"), str)
        ),
    )
    if searches and not read_ok:
        return Attribution(
            RETRIEVAL_MISS,
            MEDIUM,
            searches,
            "retrieval ran but no document was successfully read, "
            "so the model had no evidence to answer from",
        )

    if verdict.get("answer_match") is False:
        reads = _seqs(entries, lambda e: e.kind == TOOL_CALL and e.name == "read")
        final = _seqs(entries, lambda e: e.kind == MODEL_CALL)[-1:]
        return Attribution(
            MODEL_ERROR,
            MEDIUM,
            reads + final,
            "required evidence was read but the answer does not match the oracle",
        )

    return Attribution(UNKNOWN, LOW, (), "no rule matched; needs human adjudication")
