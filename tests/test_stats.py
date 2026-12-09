from __future__ import annotations

import pytest

from agentledger.stats import (
    bootstrap_ci,
    compare_paired,
    mcnemar_exact,
    paired_outcomes,
    pass_at_k,
    pass_pow_k,
)


def test_pass_at_k_matches_the_unbiased_estimator() -> None:
    assert pass_at_k(10, 0, 1) == 0.0
    assert pass_at_k(10, 10, 1) == 1.0
    assert pass_at_k(10, 5, 1) == 0.5
    # 1 - C(9,5)/C(10,5) = 1 - 126/252
    assert pass_at_k(10, 1, 5) == pytest.approx(0.5)
    assert pass_at_k(10, 2, 2) == pytest.approx(1 - 28 / 45)


def test_pass_at_k_rejects_impossible_arguments() -> None:
    with pytest.raises(ValueError):
        pass_at_k(3, 1, 4)
    with pytest.raises(ValueError):
        pass_at_k(3, 4, 1)
    with pytest.raises(ValueError):
        pass_at_k(3, 1, 0)


def test_pass_at_k_is_never_optimistic_about_a_single_correct_sample() -> None:
    assert pass_at_k(5, 1, 5) == 1.0
    assert pass_at_k(5, 1, 1) == pytest.approx(0.2)


def test_pass_pow_k_requires_every_sample_to_be_correct() -> None:
    assert pass_pow_k([[True, True], [True, False]]) == 0.5
    assert pass_pow_k([[True, True], [True, True]]) == 1.0
    assert pass_pow_k([]) == 0.0


def test_bootstrap_ci_of_a_constant_sample_is_a_point() -> None:
    low, high = bootstrap_ci([0.5] * 20)
    assert low == pytest.approx(0.5)
    assert high == pytest.approx(0.5)


def test_bootstrap_ci_brackets_the_mean_and_is_reproducible() -> None:
    values = [1.0, 0.0, 1.0, 1.0, 0.0, 1.0, 1.0, 0.0]
    mean = sum(values) / len(values)
    low, high = bootstrap_ci(values)
    assert low <= mean <= high
    assert bootstrap_ci(values) == (low, high)


def test_bootstrap_ci_rejects_bad_input() -> None:
    with pytest.raises(ValueError):
        bootstrap_ci([])
    with pytest.raises(ValueError):
        bootstrap_ci([1.0], confidence=1.5)
    with pytest.raises(ValueError):
        bootstrap_ci([1.0], iterations=0)


def test_mcnemar_exact_on_no_discordant_pairs_is_not_significant() -> None:
    assert mcnemar_exact(0, 0) == 1.0


def test_mcnemar_exact_is_symmetric_and_bounded() -> None:
    assert mcnemar_exact(3, 7) == mcnemar_exact(7, 3)
    assert mcnemar_exact(5, 0) == pytest.approx(2 / 32)
    assert mcnemar_exact(20, 0) < 0.001


def test_mcnemar_exact_rejects_negative_counts() -> None:
    with pytest.raises(ValueError):
        mcnemar_exact(-1, 2)


def test_paired_outcomes_counts_the_contingency_table() -> None:
    counts = paired_outcomes([True, True, False, False], [True, False, True, False])
    assert counts == {"both": 1, "left_only": 1, "right_only": 1, "neither": 1}


def test_paired_outcomes_requires_equal_lengths() -> None:
    with pytest.raises(ValueError):
        paired_outcomes([True], [True, False])


def test_compare_paired_of_identical_systems_shows_no_difference() -> None:
    outcomes = [True, True, False, True]
    result = compare_paired(outcomes, outcomes)
    assert result["delta"] == 0.0
    assert result["mcnemar_p"] == 1.0
    assert result["counts"]["left_only"] == 0


def test_compare_paired_reports_a_significant_gap() -> None:
    left = [True] * 12 + [False] * 4
    right = [False] * 12 + [False] * 4
    result = compare_paired(left, right)
    assert result["delta"] == pytest.approx(0.75)
    assert result["mcnemar_p"] < 0.01
