"""Structural diff between two runs.

The point is not to show that two runs differ but to say where and why: the first tape
entry whose digest disagrees, classified as a changed step, a changed input, or a changed
output for an identical input (which is nondeterminism).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .manifest import load_manifest
from .tape import TapeEntry, TapeReader

STEP_CHANGED = "STEP_CHANGED"
INPUT_CHANGED = "INPUT_CHANGED"
OUTPUT_CHANGED = "OUTPUT_CHANGED"
LENGTH_CHANGED = "LENGTH_CHANGED"


def _side(entry: TapeEntry) -> dict[str, Any]:
    return {
        "kind": entry.kind,
        "name": entry.name,
        "input_digest": entry.input_digest,
        "output_digest": entry.output_digest,
    }


def _first_divergence(left: list[TapeEntry], right: list[TapeEntry]) -> dict[str, Any] | None:
    for index in range(max(len(left), len(right))):
        if index >= len(left) or index >= len(right):
            return {
                "seq": index,
                "reason": LENGTH_CHANGED,
                "left": _side(left[index]) if index < len(left) else None,
                "right": _side(right[index]) if index < len(right) else None,
            }
        a, b = left[index], right[index]
        if a.entry_digest == b.entry_digest:
            continue
        if a.kind != b.kind or a.name != b.name:
            reason = STEP_CHANGED
        elif a.input_digest != b.input_digest:
            reason = INPUT_CHANGED
        else:
            reason = OUTPUT_CHANGED
        return {"seq": index, "reason": reason, "left": _side(a), "right": _side(b)}
    return None


def diff_runs(left: Path, right: Path) -> dict[str, Any]:
    left, right = Path(left), Path(right)
    left_manifest = load_manifest(left)
    right_manifest = load_manifest(right)
    left_entries = TapeReader(left / "tape.jsonl").verify()
    right_entries = TapeReader(right / "tape.jsonl").verify()

    inputs_changed = [
        key
        for key in sorted(set(left_manifest.inputs) | set(right_manifest.inputs))
        if left_manifest.inputs.get(key) != right_manifest.inputs.get(key)
    ]
    divergence = _first_divergence(left_entries, right_entries)
    outcome_changed = left_manifest.outcome != right_manifest.outcome
    verdict_changed = left_manifest.verdict != right_manifest.verdict
    attribution_changed = left_manifest.attribution != right_manifest.attribution

    return {
        "identical": divergence is None
        and not inputs_changed
        and not outcome_changed
        and left_manifest.manifest_digest() == right_manifest.manifest_digest(),
        "inputs_changed": inputs_changed,
        "first_divergence": divergence,
        "outcome_changed": outcome_changed,
        "verdict_changed": verdict_changed,
        "attribution_changed": attribution_changed,
        "left": {
            "verdict": left_manifest.verdict["status"],
            "attribution": left_manifest.attribution["cause"],
            "manifest_digest": left_manifest.manifest_digest(),
        },
        "right": {
            "verdict": right_manifest.verdict["status"],
            "attribution": right_manifest.attribution["cause"],
            "manifest_digest": right_manifest.manifest_digest(),
        },
    }
