from __future__ import annotations

from pathlib import Path

from benchmark.mutation_eval import evaluate


def test_every_injected_fault_is_named_correctly(tmp_path: Path) -> None:
    report = evaluate(tmp_path, cases=60, seed=7)
    assert report["mismatches"] == []
    assert report["accuracy"] == 1.0


def test_every_mutated_run_is_re_sealed_and_verifies(tmp_path: Path) -> None:
    report = evaluate(tmp_path, cases=40, seed=7)
    assert report["unverified_runs"] == []


def test_the_plan_covers_clean_single_and_compound_cases(tmp_path: Path) -> None:
    report = evaluate(tmp_path, cases=60, seed=7)
    widths = {int(key) for key in report["per_fault_count"]}
    assert widths == {0, 1, 2, 3}


def test_the_result_is_reproducible_for_a_given_seed(tmp_path: Path) -> None:
    first = evaluate(tmp_path / "a", cases=40, seed=11)
    second = evaluate(tmp_path / "b", cases=40, seed=11)
    assert first["per_expected_cause"] == second["per_expected_cause"]
    assert first["accuracy"] == second["accuracy"]
