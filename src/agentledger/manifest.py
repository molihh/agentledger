"""The run manifest: the single root of trust for a run directory.

``run.json`` commits to the frozen inputs, the head of the tape, every artifact, the
outcome, the verdict and the attribution. Nothing in it is wall-clock derived, so two
runs over the same inputs produce byte-identical manifests.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .canonical import canonical_bytes, digest
from .errors import MANIFEST_MALFORMED, LedgerError

RUN_SCHEMA = "agentledger/run-manifest/1"
RECEIPT_SCHEMA = "agentledger/run-receipt/1"


@dataclass(frozen=True)
class RunManifest:
    schema: str
    run_id: str
    inputs: dict[str, Any]
    inputs_digest: str
    tape_head: str
    tape_length: int
    artifacts: dict[str, str]
    outcome: dict[str, Any]
    usage: dict[str, int]
    verdict: dict[str, Any]
    attribution: dict[str, Any]

    def to_json(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "run_id": self.run_id,
            "inputs": self.inputs,
            "inputs_digest": self.inputs_digest,
            "tape_head": self.tape_head,
            "tape_length": self.tape_length,
            "artifacts": dict(sorted(self.artifacts.items())),
            "outcome": self.outcome,
            "usage": self.usage,
            "verdict": self.verdict,
            "attribution": self.attribution,
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> RunManifest:
        try:
            return cls(
                schema=data["schema"],
                run_id=data["run_id"],
                inputs=data["inputs"],
                inputs_digest=data["inputs_digest"],
                tape_head=data["tape_head"],
                tape_length=data["tape_length"],
                artifacts=data["artifacts"],
                outcome=data["outcome"],
                usage=data["usage"],
                verdict=data["verdict"],
                attribution=data["attribution"],
            )
        except KeyError as exc:
            raise LedgerError(MANIFEST_MALFORMED, str(exc)) from exc

    def manifest_digest(self) -> str:
        return digest(self.to_json())


def receipt_path(run_dir: Path) -> Path:
    run_dir = Path(run_dir)
    return run_dir.parent / f"{run_dir.name}.receipt.json"


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical_bytes(value) + b"\n")


def read_json(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_inputs(run_dir: Path, inputs: dict[str, Any]) -> str:
    write_json(Path(run_dir) / "inputs.json", inputs)
    return digest(inputs)


def write_manifest(run_dir: Path, manifest: RunManifest) -> None:
    write_json(Path(run_dir) / "run.json", manifest.to_json())


def load_manifest(run_dir: Path) -> RunManifest:
    return RunManifest.from_json(read_json(Path(run_dir) / "run.json"))


def write_receipt(run_dir: Path, manifest: RunManifest) -> Path:
    """Write the detached trust root next to the run, not inside it."""
    path = receipt_path(run_dir)
    write_json(
        path,
        {
            "schema": RECEIPT_SCHEMA,
            "manifest_digest": manifest.manifest_digest(),
            "tape_head": manifest.tape_head,
        },
    )
    return path
