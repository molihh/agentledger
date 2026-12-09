"""Recognised evaluation statistics.

A bare percentage over a small task set is not evidence. These are the standard
estimators used to report agent quality with uncertainty attached: the unbiased
``pass@k`` estimator, ``pass^k`` consistency, percentile bootstrap confidence
intervals, and McNemar's exact test for two systems scored on the same items.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence

DEFAULT_SEED = 20261209
DEFAULT_ITERATIONS = 10000


def pass_at_k(samples: int, correct: int, k: int) -> float:
    """Unbiased probability that at least one of ``k`` draws from ``samples`` is correct.

    This is the estimator from Chen et al. (2021), used by HumanEval and the code
    generation literature. It corrects the optimistic bias of "any of k samples passed".
    """
    if k < 1 or k > samples:
        raise ValueError(f"k must be in 1..{samples}, got {k}")
    if not 0 <= correct <= samples:
        raise ValueError("correct must be in 0..samples")
    if correct == 0:
        return 0.0
    if samples - correct < k:
        return 1.0
    return 1.0 - math.comb(samples - correct, k) / math.comb(samples, k)


def pass_pow_k(groups: Sequence[Sequence[bool]]) -> float:
    """Consistency: the fraction of tasks correct in *every* one of their samples.

    ``pass@k`` rewards a system for eventually landing on the right answer;
    ``pass^k`` asks how often it lands there every time. For reliability work the
    second number is the one that matters.
    """
    if not groups:
        return 0.0
    return sum(1 for group in groups if group and all(group)) / len(groups)


def bootstrap_ci(
    values: Sequence[float],
    confidence: float = 0.95,
    iterations: int = DEFAULT_ITERATIONS,
    seed: int = DEFAULT_SEED,
) -> tuple[float, float]:
    """Percentile bootstrap interval for the mean of ``values``."""
    if not values:
        raise ValueError("bootstrap needs at least one value")
    if not 0.0 < confidence < 1.0:
        raise ValueError("confidence must be strictly between 0 and 1")
    if iterations < 1:
        raise ValueError("iterations must be positive")

    rng = random.Random(seed)
    size = len(values)
    means = sorted(sum(rng.choices(values, k=size)) / size for _ in range(iterations))
    alpha = (1.0 - confidence) / 2.0
    low = means[int(alpha * iterations)]
    high = means[min(iterations - 1, int((1.0 - alpha) * iterations))]
    return low, high


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar p-value from discordant pair counts.

    ``b`` is the number of items the first system got right and the second wrong, ``c``
    the reverse. A small p-value means the gap is unlikely to be chance. Concordant
    pairs carry no information about the difference and are not passed in.
    """
    if b < 0 or c < 0:
        raise ValueError("discordant counts cannot be negative")
    total = b + c
    if total == 0:
        return 1.0
    tail = sum(math.comb(total, index) for index in range(min(b, c) + 1))
    pvalue: float = min(1.0, 2.0 * tail / 2**total)
    return pvalue


def paired_outcomes(left: Sequence[bool], right: Sequence[bool]) -> dict[str, int]:
    """The 2x2 contingency counts for two systems scored on the same items."""
    if len(left) != len(right):
        raise ValueError("a paired comparison needs equal-length outcomes")
    counts = {"both": 0, "left_only": 0, "right_only": 0, "neither": 0}
    for a, b in zip(left, right, strict=True):
        if a and b:
            counts["both"] += 1
        elif a:
            counts["left_only"] += 1
        elif b:
            counts["right_only"] += 1
        else:
            counts["neither"] += 1
    return counts


def compare_paired(
    left: Sequence[bool], right: Sequence[bool], seed: int = DEFAULT_SEED
) -> dict[str, object]:
    """Compare two systems on the same items: McNemar plus a bootstrap on the gap."""
    counts = paired_outcomes(left, right)
    differences = [float(a) - float(b) for a, b in zip(left, right, strict=True)]
    low, high = bootstrap_ci(differences, seed=seed)
    return {
        "counts": counts,
        "left_accuracy": sum(left) / len(left) if left else 0.0,
        "right_accuracy": sum(right) / len(right) if right else 0.0,
        "delta": sum(differences) / len(differences) if differences else 0.0,
        "delta_ci": [low, high],
        "mcnemar_p": mcnemar_exact(counts["left_only"], counts["right_only"]),
    }
