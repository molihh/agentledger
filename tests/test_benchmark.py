from __future__ import annotations

from pathlib import Path

from benchmark.evaluate import evaluate


def test_attribution_beats_every_baseline(tmp_path: Path) -> None:
    report = evaluate(tmp_path / "bench")

    assert report["scenarios"] == 24
    assert report["mismatches"] == []
    assert report["accuracy"]["predicted"] == 1.0
    assert report["accuracy"]["predicted"] > report["accuracy"]["last_step"]
    assert report["accuracy"]["predicted"] > report["accuracy"]["majority"]
    assert report["accuracy"]["predicted"] > report["accuracy"]["random"]


def test_every_cause_is_covered(tmp_path: Path) -> None:
    report = evaluate(tmp_path / "bench")

    assert set(report["per_cause"]) == {
        "BUDGET_EXCEEDED",
        "GATE_REFUSED",
        "MODEL_ERROR",
        "NONE",
        "PROMPT_DEFECT",
        "RETRIEVAL_MISS",
        "TOOL_ERROR",
        "UNKNOWN",
    }
