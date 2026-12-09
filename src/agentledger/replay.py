"""Tape-driven replay.

Replay re-executes the agent loop with every recorded model and tool output injected in
order. Because the tool schemas, policy and budget are frozen into ``inputs.json``, a
replay needs no workspace, no credentials and no network -- which is what makes agent
regression tests runnable in CI.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .agent import Agent, AgentSpec
from .budget import BudgetLedger
from .canonical import digest
from .errors import (
    REPLAY_EXHAUSTED,
    REPLAY_INCOMPLETE,
    REPLAY_INPUT_DIVERGED,
    REPLAY_KIND_MISMATCH,
    RUN_EXISTS,
    LedgerError,
)
from .gates import Policy
from .manifest import load_manifest, write_inputs
from .runner import assemble_run
from .store import BlobStore
from .tape import MODEL_CALL, TOOL_CALL, TapeEntry, TapeReader, TapeWriter
from .tools import ToolRegistry


class TapePlayer:
    """Hands out recorded outputs, refusing any request that is not the recorded one."""

    def __init__(self, entries: list[TapeEntry]) -> None:
        self._entries = entries
        self._index = 0

    @property
    def remaining(self) -> int:
        return len(self._entries) - self._index

    def next(self, kind: str, name: str, payload: dict[str, Any]) -> dict[str, Any]:
        if self._index >= len(self._entries):
            raise LedgerError(REPLAY_EXHAUSTED, f"seq {self._index} {kind}/{name}")
        entry = self._entries[self._index]
        if entry.kind != kind or entry.name != name:
            raise LedgerError(
                REPLAY_KIND_MISMATCH,
                f"seq {self._index}: recorded {entry.kind}/{entry.name}, got {kind}/{name}",
            )
        if entry.input_digest != digest(payload):
            raise LedgerError(REPLAY_INPUT_DIVERGED, f"seq {self._index} {kind}/{name}")
        self._index += 1
        return entry.output


class _ReplayModel:
    def __init__(self, player: TapePlayer, name: str) -> None:
        self._player = player
        self._name = name

    def complete(self, request: dict[str, Any]) -> dict[str, Any]:
        return self._player.next(MODEL_CALL, self._name, request)


class _ReplayTool:
    def __init__(self, player: TapePlayer, spec: dict[str, Any]) -> None:
        self._player = player
        self._spec = spec
        self.name = spec["name"]

    def schema(self) -> dict[str, Any]:
        return self._spec

    def call(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._player.next(TOOL_CALL, self.name, {"name": self.name, "args": args})


def replay_run(run_dir: Path, out_dir: Path) -> dict[str, Any]:
    run_dir = Path(run_dir)
    out_dir = Path(out_dir)
    if out_dir.exists():
        raise LedgerError(RUN_EXISTS, str(out_dir))

    original = load_manifest(run_dir)
    entries = TapeReader(run_dir / "tape.jsonl").verify()
    inputs = original.inputs
    spec = AgentSpec.from_json(inputs["agent"])

    player = TapePlayer(entries)
    registry = ToolRegistry()
    for tool_spec in inputs["tools"]:
        registry.register(_ReplayTool(player, tool_spec))

    out_dir.mkdir(parents=True)
    write_inputs(out_dir, inputs)

    tape = TapeWriter(out_dir / "tape.jsonl")
    agent = Agent(
        spec,
        _ReplayModel(player, spec.model),
        registry,
        tape,
        Policy.from_json(inputs.get("policy")),
        BudgetLedger.from_json(inputs.get("budget")),
    )
    outcome = agent.run(inputs["task"])
    if player.remaining:
        raise LedgerError(REPLAY_INCOMPLETE, f"{player.remaining} recorded entries unused")

    artifacts: dict[str, str] = {}
    if outcome.get("answer"):
        blobs = BlobStore(out_dir / "artifacts")
        artifacts["answer"] = blobs.put(outcome["answer"].encode("utf-8"))

    manifest = assemble_run(out_dir, inputs, outcome, artifacts, agent.budget.usage_json())

    return {
        "status": "IDENTICAL"
        if manifest.manifest_digest() == original.manifest_digest()
        else "DIVERGED",
        "original_manifest_digest": original.manifest_digest(),
        "replay_manifest_digest": manifest.manifest_digest(),
        "tape_bytes_identical": (run_dir / "tape.jsonl").read_bytes()
        == (out_dir / "tape.jsonl").read_bytes(),
        "run_dir": out_dir.as_posix(),
    }
