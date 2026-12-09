from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from agentledger.canonical import canonical_bytes
from agentledger.errors import RECEIPT_MISMATCH, LedgerError
from agentledger.manifest import receipt_path
from agentledger.runner import execute_run
from agentledger.verify import verify_run
from benchmark.base import base_runs
from benchmark.robustness import diff_localisation, replay_fidelity, tamper_detection


def test_replay_reproduces_every_run_byte_for_byte(tmp_path: Path) -> None:
    runs = base_runs(tmp_path)
    report = replay_fidelity(tmp_path, runs)
    assert report["faithful"] == report["runs"]
    assert report["rate"] == 1.0


def test_every_tamper_attempt_is_rejected(tmp_path: Path) -> None:
    runs = base_runs(tmp_path)
    report = tamper_detection(tmp_path, runs, attempts=64, seed=3, with_receipt=True)
    assert report["undetected"] == []
    assert report["rate"] == 1.0


def test_every_tamper_strategy_is_exercised(tmp_path: Path) -> None:
    runs = base_runs(tmp_path)
    report = tamper_detection(tmp_path, runs, attempts=64, seed=3, with_receipt=True)
    assert len(report["per_strategy"]) == 8


def test_diff_points_at_the_mutated_step(tmp_path: Path) -> None:
    runs = base_runs(tmp_path)
    report = diff_localisation(tmp_path, runs)
    assert report["mismatches"] == []
    assert report["rate"] == 1.0
    assert report["reasons"] == {report["expected_reason"]: report["cases"]}


def test_the_detached_receipt_is_what_protects_the_verdict(
    tmp_path: Path, workspace: Path, make_config: Callable[..., dict[str, Any]]
) -> None:
    """Rewriting the verdict is caught only because the receipt sits outside the run."""
    run_dir = tmp_path / "run"
    execute_run(make_config(), run_dir, base_dir=tmp_path)

    manifest = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    assert manifest["verdict"]["status"] == "PASS"
    manifest["verdict"]["status"] = "FAIL"
    (run_dir / "run.json").write_bytes(canonical_bytes(manifest) + b"\n")

    with pytest.raises(LedgerError) as excinfo:
        verify_run(run_dir)
    assert excinfo.value.code == RECEIPT_MISMATCH

    receipt_path(run_dir).unlink()
    assert verify_run(run_dir)["status"] == "VERIFIED"
