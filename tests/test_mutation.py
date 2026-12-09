from __future__ import annotations

import itertools
import random
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from agentledger.attribution import CAUSES
from agentledger.mutation import FAULTS, PRECEDENCE, Target, mutate_run
from agentledger.runner import execute_run
from agentledger.verify import verify_run


@pytest.fixture
def clean_run(tmp_path: Path, workspace: Path, make_config: Callable[..., dict[str, Any]]) -> Path:
    run_dir = tmp_path / "clean"
    execute_run(make_config(), run_dir, base_dir=tmp_path)
    return run_dir


def test_a_clean_run_is_labelled_none(clean_run: Path, tmp_path: Path) -> None:
    result = mutate_run(clean_run, tmp_path / "out", [], random.Random(0))
    assert result["expected"] == "NONE"
    assert result["predicted"] == "NONE"


@pytest.mark.parametrize("fault", FAULTS)
def test_every_single_fault_is_named_correctly(fault: str, clean_run: Path, tmp_path: Path) -> None:
    result = mutate_run(clean_run, tmp_path / fault, [fault], random.Random(0))
    assert result["expected"] == result["predicted"]
    assert result["surviving"] == [fault]


@pytest.mark.parametrize("pair", list(itertools.combinations(FAULTS, 2)))
def test_compound_faults_resolve_to_the_documented_precedence(
    pair: tuple[str, ...], clean_run: Path, tmp_path: Path
) -> None:
    name = "-".join(pair)
    result = mutate_run(clean_run, tmp_path / name, list(pair), random.Random(0))
    assert result["expected"] == result["predicted"], result


def test_the_expected_cause_always_exists_in_the_taxonomy(clean_run: Path, tmp_path: Path) -> None:
    for faults in itertools.chain.from_iterable(
        itertools.combinations(FAULTS, size) for size in (1, 2, 3)
    ):
        result = mutate_run(clean_run, tmp_path / "-".join(faults), list(faults), random.Random(1))
        assert result["expected"] in CAUSES


def test_a_mutated_run_is_re_sealed_and_still_verifies(clean_run: Path, tmp_path: Path) -> None:
    out_dir = tmp_path / "resealed"
    mutate_run(clean_run, out_dir, ["tool_error", "gate"], random.Random(0))
    assert verify_run(out_dir)["status"] == "VERIFIED"


def test_a_fault_destroyed_by_a_later_mutation_is_not_counted(
    clean_run: Path, tmp_path: Path
) -> None:
    # prompt_defect truncates the tape to the first model call, which removes any
    # tool entry, so a tool_error injected alongside it cannot survive.
    result = mutate_run(
        clean_run, tmp_path / "combined", ["tool_error", "prompt_defect"], random.Random(0)
    )
    assert "tool_error" not in result["surviving"]
    assert result["surviving"] == ["prompt_defect"]
    assert result["predicted"] == "PROMPT_DEFECT"


def test_precedence_is_a_total_order_over_the_faults() -> None:
    assert set(PRECEDENCE) == set(FAULTS)
    assert len(PRECEDENCE) == len(FAULTS)


def test_target_load_does_not_alias_the_recorded_run(clean_run: Path) -> None:
    target = Target.load(clean_run)
    original = target.steps[0]["output"]
    target.steps[0]["output"] = {"mutated": True}
    assert Target.load(clean_run).steps[0]["output"] == original
