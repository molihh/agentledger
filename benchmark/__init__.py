"""Failure-attribution benchmark.

Every scenario is constructed so that its root cause is known by construction, then the
attribution engine has to recover it from the recorded tape alone. Baselines are included
so the number means something: a majority-class predictor and a last-tape-step heuristic
are what a team would reach for without this framework.

Run it with::

    PYTHONPATH=src python -m benchmark.evaluate --work /tmp/agentledger-bench
"""

from __future__ import annotations

from .scenarios import SCENARIOS, Scenario, materialise

__all__ = ["SCENARIOS", "Scenario", "materialise"]
