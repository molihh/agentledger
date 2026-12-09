"""Fault injection into a recorded run, with a mechanical ground-truth label.

The hand-written benchmark scenarios were written by the same people who wrote the
attribution rules, so agreement between them proves little. Here the ground truth comes
from the injection itself: a fault is written into an otherwise valid recorded run, the
run is re-sealed so that it verifies, and the attribution engine is asked to name it.
Nothing about the expected answer is derived from the engine.

The precedence order below is written independently of ``attribution.attribute`` on
purpose. When several faults are injected at once, the expected cause is the
highest-ranked one that survived, so the two implementations have to agree.
"""

from __future__ import annotations

import copy
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .agent import BUDGET_EXCEEDED_STATUS, GATE_REFUSED_STATUS, STEP_LIMIT
from .attribution import (
    BUDGET_EXCEEDED,
    GATE_REFUSED,
    MODEL_ERROR,
    NONE,
    PROMPT_DEFECT,
    RETRIEVAL_MISS,
    TOOL_ERROR,
    UNKNOWN,
)
from .manifest import load_manifest, write_inputs
from .runner import assemble_run
from .store import BlobStore
from .tape import CONTROL, MODEL_CALL, TOOL_CALL, TapeReader, TapeWriter

INJECTED_PATH = "__injected_missing__.md"
INJECTED_ANSWER = "__injected_wrong_answer__"
INJECTED_TOOL_ANSWER = "__injected_answer_after_tool_failure__"
INJECTED_TOOL_ERROR = "INJECTED_TOOL_FAILURE"

NO_ORACLE = "no_oracle"

FAULTS = (
    NO_ORACLE,
    "tool_error",
    "retrieval_miss",
    "model_error",
    "prompt_defect",
    "budget",
    "gate",
)

#: Highest precedence first. Deliberately restated rather than imported, so that a
#: disagreement between this order and the engine shows up as a mismatch.
PRECEDENCE = (
    NO_ORACLE,
    "budget",
    "gate",
    "tool_error",
    "prompt_defect",
    "retrieval_miss",
    "model_error",
)

FAULT_CAUSE = {
    NO_ORACLE: UNKNOWN,
    "tool_error": TOOL_ERROR,
    "retrieval_miss": RETRIEVAL_MISS,
    "model_error": MODEL_ERROR,
    "prompt_defect": PROMPT_DEFECT,
    "budget": BUDGET_EXCEEDED,
    "gate": GATE_REFUSED,
}


@dataclass
class Target:
    """The mutable parts of a recorded run."""

    steps: list[dict[str, Any]]
    outcome: dict[str, Any]
    inputs: dict[str, Any]

    @classmethod
    def load(cls, run_dir: Path) -> Target:
        run_dir = Path(run_dir)
        manifest = load_manifest(run_dir)
        entries = TapeReader(run_dir / "tape.jsonl").verify()
        return cls(
            steps=[
                {
                    "kind": entry.kind,
                    "name": entry.name,
                    "input": copy.deepcopy(entry.input),
                    "output": copy.deepcopy(entry.output),
                }
                for entry in entries
            ],
            outcome=copy.deepcopy(manifest.outcome),
            inputs=copy.deepcopy(manifest.inputs),
        )


def _read_indices(steps: list[dict[str, Any]]) -> list[int]:
    return [i for i, s in enumerate(steps) if s["kind"] == TOOL_CALL and s["name"] == "read"]


def _tool_indices(steps: list[dict[str, Any]]) -> list[int]:
    return [i for i, s in enumerate(steps) if s["kind"] == TOOL_CALL]


def _final_indices(steps: list[dict[str, Any]]) -> list[int]:
    return [
        i
        for i, s in enumerate(steps)
        if s["kind"] == MODEL_CALL and s["output"].get("type") == "final"
    ]


def _truncate_before_final(steps: list[dict[str, Any]]) -> None:
    finals = _final_indices(steps)
    if finals:
        del steps[finals[0] :]


def _set_answer(target: Target, answer: str) -> None:
    """Change the answer in both the outcome and the final model call, so the run stays
    internally consistent."""
    target.outcome["answer"] = answer
    finals = _final_indices(target.steps)
    if finals:
        index = finals[-1]
        target.steps[index]["output"] = {**target.steps[index]["output"], "answer": answer}


def _inject_no_oracle(target: Target, rng: random.Random) -> None:
    target.inputs["oracle"] = None


def _inject_tool_error(target: Target, rng: random.Random) -> None:
    candidates = _tool_indices(target.steps)
    if not candidates:
        return
    index = rng.choice(candidates)
    target.steps[index]["output"] = {
        "error": INJECTED_TOOL_ERROR,
        "detail": target.steps[index]["name"],
    }
    # A tool that failed cannot have contributed the answer, so the run must fail too.
    # Without this the run still passes and ``NONE`` would be the correct label.
    _set_answer(target, INJECTED_TOOL_ANSWER)


def _inject_retrieval_miss(target: Target, rng: random.Random) -> None:
    candidates = _read_indices(target.steps)
    if not candidates:
        return
    index = rng.choice(candidates)
    step = target.steps[index]
    step["input"] = {
        **step["input"],
        "args": {**step["input"].get("args", {}), "path": INJECTED_PATH},
    }


def _inject_model_error(target: Target, rng: random.Random) -> None:
    finals = _final_indices(target.steps)
    if not finals:
        return
    _set_answer(target, INJECTED_ANSWER)


def _inject_prompt_defect(target: Target, rng: random.Random) -> None:
    models = [i for i, s in enumerate(target.steps) if s["kind"] == MODEL_CALL]
    if not models:
        return
    first = target.steps[models[0]]
    if first["output"].get("type") == "final":
        return
    del target.steps[models[0] + 1 :]
    target.outcome.update({"status": STEP_LIMIT, "answer": "", "steps": 1})


def _inject_budget(target: Target, rng: random.Random) -> None:
    _truncate_before_final(target.steps)
    target.steps.append(
        {
            "kind": CONTROL,
            "name": "budget",
            "input": {"target": "model"},
            "output": {
                "decision": "REFUSED",
                "code": BUDGET_EXCEEDED,
                "detail": "injected",
            },
        }
    )
    target.outcome.update(
        {"status": BUDGET_EXCEEDED_STATUS, "answer": "", "steps": len(target.steps)}
    )


def _inject_gate(target: Target, rng: random.Random) -> None:
    _truncate_before_final(target.steps)
    target.steps.append(
        {
            "kind": CONTROL,
            "name": "gate",
            "input": {"target": "tool", "name": "read"},
            "output": {
                "decision": "REFUSED",
                "code": GATE_REFUSED,
                "detail": "injected",
            },
        }
    )
    target.outcome.update({"status": GATE_REFUSED_STATUS, "answer": "", "steps": len(target.steps)})


_INJECTORS = {
    NO_ORACLE: _inject_no_oracle,
    "tool_error": _inject_tool_error,
    "retrieval_miss": _inject_retrieval_miss,
    "model_error": _inject_model_error,
    "prompt_defect": _inject_prompt_defect,
    "budget": _inject_budget,
    "gate": _inject_gate,
}


def _present(fault: str, target: Target) -> bool:
    """Whether an injected fault is still observable after later mutations ran."""
    if fault == NO_ORACLE:
        return target.inputs.get("oracle") is None
    if fault == "tool_error":
        return any(
            isinstance(step["output"].get("error"), str)
            for step in target.steps
            if step["kind"] == TOOL_CALL
        )
    if fault == "retrieval_miss":
        return any(
            step["input"].get("args", {}).get("path") == INJECTED_PATH
            for step in target.steps
            if step["kind"] == TOOL_CALL and step["name"] == "read"
        )
    if fault == "model_error":
        return target.outcome.get("answer") == INJECTED_ANSWER
    if fault == "prompt_defect":
        return target.outcome.get("status") == STEP_LIMIT
    if fault == "budget":
        return any(s["kind"] == CONTROL and s["name"] == "budget" for s in target.steps)
    if fault == "gate":
        return any(s["kind"] == CONTROL and s["name"] == "gate" for s in target.steps)
    raise ValueError(f"unknown fault {fault!r}")


def apply(faults: list[str], target: Target, rng: random.Random) -> list[str]:
    """Inject ``faults`` and return the ones that survived, highest precedence first."""
    for fault in faults:
        _INJECTORS[fault](target, rng)
    surviving = [fault for fault in PRECEDENCE if fault in faults and _present(fault, target)]
    return surviving


def expected_cause(surviving: list[str]) -> str:
    return FAULT_CAUSE[surviving[0]] if surviving else NONE


def reseal(out_dir: Path, target: Target, usage: dict[str, int]) -> dict[str, Any]:
    """Write a fresh, self-consistent run directory from a mutated target."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    write_inputs(out_dir, target.inputs)

    tape = TapeWriter(out_dir / "tape.jsonl")
    for step in target.steps:
        tape.append(step["kind"], step["name"], step["input"], step["output"])

    artifacts: dict[str, str] = {}
    if target.outcome.get("answer"):
        blobs = BlobStore(out_dir / "artifacts")
        artifacts["answer"] = blobs.put(str(target.outcome["answer"]).encode("utf-8"))

    manifest = assemble_run(out_dir, target.inputs, target.outcome, artifacts, usage)
    return {
        "verdict": manifest.verdict["status"],
        "predicted": manifest.attribution["cause"],
        "manifest_digest": manifest.manifest_digest(),
    }


def mutate_run(
    source: Path,
    out_dir: Path,
    faults: list[str],
    rng: random.Random,
) -> dict[str, Any]:
    """Copy ``source`` into ``out_dir`` with ``faults`` injected, and report the label."""
    source = Path(source)
    target = Target.load(source)
    usage = load_manifest(source).usage
    surviving = apply(faults, target, rng)
    result = reseal(out_dir, target, usage)
    return {
        "faults": sorted(faults),
        "surviving": surviving,
        "expected": expected_cause(surviving),
        **result,
    }
