"""The tape: an append-only, hash-chained record of every model and tool call.

Each entry commits to its own content and to the digest of the entry before it, so
removing, reordering or editing any entry breaks the chain at a detectable point.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .canonical import canonical_json, digest
from .errors import (
    TAPE_CHAIN_BROKEN,
    TAPE_ENTRY_MALFORMED,
    TAPE_ENTRY_TAMPERED,
    TAPE_SEQ_MISMATCH,
    LedgerError,
)

GENESIS = "0" * 64

MODEL_CALL = "model_call"
TOOL_CALL = "tool_call"
CONTROL = "control"


@dataclass(frozen=True)
class TapeEntry:
    seq: int
    kind: str
    name: str
    input: dict[str, Any]
    input_digest: str
    output: dict[str, Any]
    output_digest: str
    prev: str
    entry_digest: str

    @classmethod
    def create(
        cls,
        *,
        seq: int,
        kind: str,
        name: str,
        input: dict[str, Any],
        output: dict[str, Any],
        prev: str,
    ) -> TapeEntry:
        body: dict[str, Any] = {
            "seq": seq,
            "kind": kind,
            "name": name,
            "input": input,
            "input_digest": digest(input),
            "output": output,
            "output_digest": digest(output),
            "prev": prev,
        }
        return cls(**body, entry_digest=digest(body))

    def body(self) -> dict[str, Any]:
        """The entry without its own digest; this is what ``entry_digest`` covers."""
        return {
            "seq": self.seq,
            "kind": self.kind,
            "name": self.name,
            "input": self.input,
            "input_digest": self.input_digest,
            "output": self.output,
            "output_digest": self.output_digest,
            "prev": self.prev,
        }

    def to_json(self) -> dict[str, Any]:
        return {**self.body(), "entry_digest": self.entry_digest}

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> TapeEntry:
        try:
            return cls(
                seq=data["seq"],
                kind=data["kind"],
                name=data["name"],
                input=data["input"],
                input_digest=data["input_digest"],
                output=data["output"],
                output_digest=data["output_digest"],
                prev=data["prev"],
                entry_digest=data["entry_digest"],
            )
        except KeyError as exc:
            raise LedgerError(TAPE_ENTRY_MALFORMED, str(exc)) from exc


class TapeWriter:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._head = GENESIS
        self._seq = 0

    @property
    def head(self) -> str:
        return self._head

    @property
    def length(self) -> int:
        return self._seq

    def append(
        self, kind: str, name: str, input: dict[str, Any], output: dict[str, Any]
    ) -> TapeEntry:
        entry = TapeEntry.create(
            seq=self._seq, kind=kind, name=name, input=input, output=output, prev=self._head
        )
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(canonical_json(entry.to_json()) + "\n")
        self._head = entry.entry_digest
        self._seq += 1
        return entry


class TapeReader:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    def entries(self) -> list[TapeEntry]:
        if not self.path.is_file():
            return []
        text = self.path.read_text(encoding="utf-8")
        return [TapeEntry.from_json(json.loads(line)) for line in text.splitlines() if line.strip()]

    def verify(self) -> list[TapeEntry]:
        """Return the entries, or raise at the first point where the chain is invalid."""
        entries = self.entries()
        prev = GENESIS
        for index, entry in enumerate(entries):
            if entry.seq != index:
                raise LedgerError(TAPE_SEQ_MISMATCH, f"expected {index}, found {entry.seq}")
            if entry.prev != prev:
                raise LedgerError(TAPE_CHAIN_BROKEN, f"seq {index}")
            if entry.entry_digest != digest(entry.body()):
                raise LedgerError(TAPE_ENTRY_TAMPERED, f"seq {index}")
            if entry.input_digest != digest(entry.input):
                raise LedgerError(TAPE_ENTRY_TAMPERED, f"seq {index} input")
            if entry.output_digest != digest(entry.output):
                raise LedgerError(TAPE_ENTRY_TAMPERED, f"seq {index} output")
            prev = entry.entry_digest
        return entries
