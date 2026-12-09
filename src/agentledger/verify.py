"""Verification of a run directory against its own trust root."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .canonical import digest, sha256_hex
from .errors import (
    ARTIFACT_TAMPERED,
    INPUTS_DIGEST_MISMATCH,
    RECEIPT_MISMATCH,
    TAPE_HEAD_MISMATCH,
    TAPE_LENGTH_MISMATCH,
    LedgerError,
)
from .manifest import load_manifest, read_json, receipt_path
from .store import BlobStore
from .tape import GENESIS, TapeReader


def verify_run(run_dir: Path, receipt: Path | None = None) -> dict[str, Any]:
    """Recompute every commitment in the run and raise on the first inconsistency."""
    run_dir = Path(run_dir)
    manifest = load_manifest(run_dir)

    entries = TapeReader(run_dir / "tape.jsonl").verify()
    if len(entries) != manifest.tape_length:
        raise LedgerError(TAPE_LENGTH_MISMATCH, f"{len(entries)} != {manifest.tape_length}")
    head = entries[-1].entry_digest if entries else GENESIS
    if head != manifest.tape_head:
        raise LedgerError(TAPE_HEAD_MISMATCH, head)

    inputs = read_json(run_dir / "inputs.json")
    if digest(inputs) != manifest.inputs_digest or inputs != manifest.inputs:
        raise LedgerError(INPUTS_DIGEST_MISMATCH, manifest.inputs_digest)

    blobs = BlobStore(run_dir / "artifacts")
    for name, sha in sorted(manifest.artifacts.items()):
        if sha256_hex(blobs.get(sha)) != sha:
            raise LedgerError(ARTIFACT_TAMPERED, name)

    path = Path(receipt) if receipt is not None else receipt_path(run_dir)
    has_receipt = path.is_file()
    if has_receipt:
        record = read_json(path)
        if record.get("manifest_digest") != manifest.manifest_digest():
            raise LedgerError(RECEIPT_MISMATCH, str(path))

    return {
        "status": "VERIFIED",
        "run_id": manifest.run_id,
        "manifest_digest": manifest.manifest_digest(),
        "tape_length": len(entries),
        "artifacts": len(manifest.artifacts),
        "receipt": has_receipt,
    }
